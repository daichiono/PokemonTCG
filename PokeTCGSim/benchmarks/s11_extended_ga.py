"""S11-F operations only: unchanged GA, bounded Laptop sessions and held-out trio.

Run --pilot (300 s), then --run. --resume is required for later work sessions.
Raw checkpoints/telemetry stay local. Never resume training after final freeze.
"""
import argparse
from contextlib import closing
import ctypes
from ctypes import wintypes as w
from dataclasses import asdict, replace
from datetime import datetime, timezone
import json
import multiprocessing as mp
from pathlib import Path
from queue import Empty
import sqlite3
import time

from poketcgsim.agents.evolution.config import EvolutionConfig, from_dict
from poketcgsim.agents.evolution.operators import register_profile, initial_pool, parameters
from poketcgsim.agents.evolution.pipeline import (
    STATE, read_state, make_identity, verify, run_pipeline)
from poketcgsim.agents.training.resources import Job
from poketcgsim.agents.training.pipeline import evaluate, accepted, report
from poketcgsim.agents.optimize import (
    SeedRange, write_json, compare_results, group_summary, OptimizationPaused)
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot, content_hash
from poketcgsim.simulation.batch import run_lock

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT/'benchmarks'
LOCAL = ROOT/'data/training_runs/s11-f-extended-ga'
PLAN = BENCH/'s11-f-extended-ga-plan.json'
PARENT = 's9-b59d16abf512b771'


def utc():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def snapshot():
    return load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')


def archive():
    # Only training/validation fields are accessed for eligibility; no final scores.
    prior = read(BENCH/'s11-e-comparison-v2-C.json')
    assert prior['parent'] == PARENT
    evidence = {}
    for g in prior['generations']:
        for version, training in g['training'].items():
            rate = training['summary']['overall']['win_rate']
            if rate >= .52:
                evidence.setdefault(version, []).append({'generation': g['index'], 'train_rate': rate})
        if g['decision']['accepted_for_training']:
            evidence.setdefault(g['proposal'], []).append({'validation_accepted': True})
    for version in evidence:
        assert register_profile(prior['individuals'][version]['parameters']) == version
    return prior, evidence


def prepare(finalize_workers=None):
    prior, evidence = archive()
    decision_path = LOCAL/'worker-decision.json'
    if finalize_workers is not None:
        assert not (LOCAL/'main'/STATE).exists(), 'Main experiment already started'
        pilot_ledger = read(LOCAL/'pilot/operations.json')
        assert pilot_ledger['compute_seconds'] >= 300, 'Complete five-minute pilot first'
        samples = [json.loads(line) for line in (LOCAL/'pilot/telemetry.jsonl').read_text().splitlines()]
        assert samples and max(x['cpu_total_percent'] for x in samples) < 50
        assert min(x['system_available_mib'] for x in samples) > 2048
        write_json(decision_path, {'workers':finalize_workers,'utc':utc(),
            'reason':'five-minute 2-worker pilot below 50% CPU and >2GiB available RAM; temperature unavailable'})
    workers = (read(decision_path)['workers'] if decision_path.exists() else
               read(PLAN)['config']['workers'] if PLAN.exists() else 2)
    base = from_dict(prior['identity']['config'])
    config = replace(base, mode='C', population_size=6, candidates=8, generations=10,
        elites=2, crossover_rate=75, crossover_kind='mixed', patience=10,
        initial_parent=PARENT, initial_population=tuple(sorted(v for v in evidence if v != PARENT)),
        train=SeedRange(612000, 2), validation=SeedRange(622000, 4), final=SeedRange(632000, 24),
        optimizer_seed=611025, workers=workers, max_seconds=10800, max_memory_mib=4096)
    pilot = replace(config, train=SeedRange(512000, 2), validation=SeedRange(522000, 4),
                    final=SeedRange(532000, 24), optimizer_seed=511026, workers=2)
    # Check complete ranges, including unused reservations, in all prior checkpoints.
    reservations = []
    for path in (ROOT/'data/training_runs').rglob('*state.json'):
        try:
            c = read(path)['identity']['config']
            for name in ('train', 'validation', 'final'):
                s = c[name]
                reservations.append((s['start'], s['start']+s['count']*(1 if name == 'final' else c['generations']), str(path)))
        except (KeyError, TypeError):
            continue
    for c in (config, pilot):
        c.validate()
        for name in ('train', 'validation', 'final'):
            s = getattr(c, name)
            end = s.start+s.count*(1 if name == 'final' else c.generations)
            for a, b, path in reservations:
                if LOCAL not in Path(path).parents and max(a, s.start) < min(b, end):
                    raise ValueError(f'Used seed overlap: {path}')
    initial, _ = initial_pool(config)
    plan = {'schema': 's11-f-operations-1', 'config': asdict(config), 'pilot_config': asdict(pilot),
        'initial_population': initial, 'archive_eligibility': evidence,
        'archive_selection': 'S11-E C training >=52% or passed unchanged validation; farthest-distance initial_pool; no final scores',
        'inputs': {v: prior['individuals'][v]['parameters'] for v in (PARENT, *config.initial_population)},
        'identity': make_identity(snapshot(), config),
        'planned_games': {'train': 67200, 'validation': 19200, 'final_trio': 17280, 'total': 103680},
        'previous_rate_games_per_second': 12480/prior['elapsed_seconds'],
        'previous_rate_estimate_seconds': 103680/(12480/prior['elapsed_seconds']),
        'operation_limit_seconds': 10800, 'initial_operation_start': '2026-12-21T15:23:30+00:00',
        'initial_operation_deadline': '2026-12-21T18:23:30+00:00',
        'temperature': {'available': False, 'reason': 'MSAcpi_ThermalZoneTemperature access denied; no CPU sensor available'},
        'cpu': 'Intel Core i7-13620H, 10 physical / 16 logical',
        'priority': 'BELOW_NORMAL_PRIORITY_CLASS for entire Job tree',
        'cooling': '10 min after >=50 min active compute, only at generation/evaluation boundaries',
        'fixed_opponents': 'same four classes as S11-E: baseline, formal, same tiny Hybrid, starting parent (b59 instead of b533)',
        'final_selection': 'validated working parent, frozen after all 10 generations; no final on incomplete training',
        'resume': 'same immutable config, remaining cumulative budget; fresh operation session only with explicit future authorization',
        'formal_adoption': False}
    if PLAN.exists():
        if finalize_workers is not None:
            write_json(PLAN, plan)  # Pilot-only operational decision, before main identity exists.
        else:
            assert content_hash(read(PLAN)) == content_hash(plan), 'Plan mismatch'
    else:
        write_json(PLAN, plan)
    return plan


class Meter:
    def __init__(self):
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.last = self.times()

    def times(self):
        a, b, c = w.FILETIME(), w.FILETIME(), w.FILETIME()
        if not self.api.GetSystemTimes(ctypes.byref(a), ctypes.byref(b), ctypes.byref(c)):
            raise ctypes.WinError(ctypes.get_last_error())
        return tuple((x.dwHighDateTime << 32) | x.dwLowDateTime for x in (a, b, c))

    def sample(self, job):
        current = self.times()
        delta = [x-y for x, y in zip(current, self.last)]
        self.last = current
        total = delta[1]+delta[2]
        cpu = 100*(1-delta[0]/total) if total else 0
        class Memory(ctypes.Structure):
            _fields_ = [('length', w.DWORD), ('load', w.DWORD)]+[(k, ctypes.c_ulonglong) for k in
                ('physical', 'available', 'page', 'available_page', 'virtual', 'available_virtual', 'extended')]
        mem = Memory(); mem.length = ctypes.sizeof(mem)
        if not self.api.GlobalMemoryStatusEx(ctypes.byref(mem)):
            raise ctypes.WinError(ctypes.get_last_error())
        class JobMemory(ctypes.Structure):
            _fields_ = [(k, ctypes.c_ulonglong) for k in ('job', 'peak')]
        jm = JobMemory()
        job.api.QueryInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.c_void_p)
        # JobObjectMemoryUsageInformation reports the entire tree's commit usage.
        ok = job.api.QueryInformationJobObject(job.handle, 28, ctypes.byref(jm), ctypes.sizeof(jm), None)
        return {'utc': utc(), 'cpu_total_percent': cpu, 'system_memory_percent': mem.load,
                'system_available_mib': mem.available/1024**2,
                'job_commit_mib': jm.job/1024**2 if ok else None,
                'job_peak_commit_mib': jm.peak/1024**2 if ok else None,
                'cpu_temperature_c': None}


def worker(task, directory, config, gate, stop, events, target):
    gate.wait()
    directory = Path(directory)
    try:
        def progress(value):
            # Child-side boundary check is synchronous, before automatic final.
            if task == 'train' and sum('decision' in g for g in value.get('generations', [])) >= target:
                stop.set()
        if task == 'train':
            result = run_pipeline(snapshot(), directory, config, stop_requested=stop.is_set, progress=progress)
        else:
            state = read_state(directory)
            verify(state, make_identity(snapshot(), config))
            frozen = read(directory/'s11-f-final-freeze.json')
            assert sum('decision' in g for g in state['generations']) == config.generations
            assert state['parent'] == frozen['working_parent']
            label = target
            version = frozen['versions'][label]
            result = evaluate(snapshot(), version, config.final, config.pairs, state['fixed_opponents'],
                              directory, label, config, stop.is_set, progress)
            write_json(directory/f'{label}.json', result)
        # The full result is already durable on disk. Never pipe large reports:
        # a killed Queue feeder can leave a partial frame that blocks get().
        events.put(('result', {'status':result.get('status', 'finished'), 'task':task, 'target':target}))
    except OptimizationPaused:
        events.put(('paused', True))
    except BaseException as exc:
        events.put(('error', f'{type(exc).__name__}: {exc}'))


def games(directory, finished_cache=None):
    cache = {} if finished_cache is None else finished_cache
    count = 0
    for path in Path(directory).glob('*.ptcgbatch.sqlite3'):
        if path in cache:
            count += cache[path]
            continue
        with closing(sqlite3.connect(f'file:{path.as_posix()}?mode=ro', uri=True, timeout=2)) as db:
            size = db.execute('SELECT COUNT(*) FROM results').fetchone()[0]
            status = db.execute("SELECT value FROM meta WHERE key='status'").fetchone()
        if status and json.loads(status[0]) == 'finished':
            cache[path] = size  # S8 finished batches are immutable; active batches are always reread.
        count += size
    return count


def supervise(task, directory, config, seconds, target):
    directory.mkdir(parents=True, exist_ok=True)
    prior = read_state(directory)['elapsed_seconds'] if (directory/STATE).exists() else 0
    ledger_path = directory/'operations.json'
    ledger = read(ledger_path) if ledger_path.exists() else {'sessions': [], 'compute_seconds': 0}
    remaining = config.max_seconds-ledger['compute_seconds']
    if remaining <= 0:
        raise ValueError('Cumulative experiment budget exhausted')
    seconds = min(seconds, remaining-30)  # Keep resumable headroom; never exhaust safety budget.
    if seconds <= 0:
        return {'status': 'paused', 'reason': 'budget_headroom'}
    ctx = mp.get_context('spawn')
    gate, stop, events = ctx.Event(), ctx.Event(), ctx.Queue()
    job = Job(config.max_memory_mib)
    job.info.Basic.Flags |= 0x20
    job.info.Basic.Priority = 0x4000
    if not job.api.SetInformationJobObject(job.handle, 9, ctypes.byref(job.info), ctypes.sizeof(job.info)):
        job.close(); raise ctypes.WinError(ctypes.get_last_error())
    process = ctx.Process(target=worker, args=(task, directory, config, gate, stop, events, target))
    meter = Meter()
    finished_counts = {}
    started, sampled, requested = time.monotonic(), 0, None
    record = {'start': utc(), 'task': task, 'target': target, 'workers': config.workers,
              'limit_seconds': seconds, 'start_games': games(directory, finished_counts)}
    result, error, reason = None, None, None
    high_load_samples = 0
    try:
        process.start(); job.assign(process); gate.set()
        while process.is_alive():
            elapsed = time.monotonic()-started
            try:
                kind, value = events.get(timeout=.1)
                if kind == 'result': result = value
                elif kind == 'error': error = value
            except Empty:
                pass
            if elapsed-sampled >= 10:
                sample = meter.sample(job)
                sample.update({'task': task, 'target': target, 'elapsed': elapsed, 'games': games(directory, finished_counts)})
                with (directory/'telemetry.jsonl').open('a', encoding='utf-8') as file:
                    file.write(json.dumps(sample)+'\n')
                print(json.dumps(sample), flush=True)
                sampled = elapsed
                high_load_samples = high_load_samples+1 if sample['cpu_total_percent'] >= 85 else 0
                if (high_load_samples >= 6 or sample['system_available_mib'] < 1024) and requested is None:
                    reason = 'sustained_high_cpu_or_low_available_memory'
                    stop.set(); requested = elapsed
            if ((directory/'STOP').exists() or elapsed >= seconds) and requested is None:
                reason = 'manual_pause' if (directory/'STOP').exists() else 'session_budget_pause'
                stop.set(); requested = elapsed
            if requested is not None and elapsed-requested >= 2:
                job.terminate(); break
        process.join(timeout=2)
        if reason is None:
            while True:
                try:
                    kind, value = events.get_nowait()
                    if kind == 'result': result = value
                    elif kind == 'error': error = value
                except Empty:
                    break
    except KeyboardInterrupt:
        reason = 'keyboard_pause'; stop.set()
    finally:
        job.close()
        if process.pid is not None:
            process.join(timeout=2)
            if process.is_alive(): process.terminate(); process.join()
        events.close()
        elapsed = time.monotonic()-started
        record.update({'end': utc(), 'seconds': elapsed, 'end_games': games(directory, finished_counts),
                       'reason': reason, 'error': error, 'result_received': result is not None})
        ledger['sessions'].append(record); ledger['compute_seconds'] += elapsed
        write_json(ledger_path, ledger)
        if task == 'train' and (directory/STATE).exists():
            with run_lock(directory/'evolution'):
                state = read_state(directory)
                state['elapsed_seconds'] = prior+elapsed
                if reason or result is None:
                    state['status'] = 'paused' if reason else 'error'
                    state['stop_reason'] = reason or 'memory_limit_or_worker_failure'
                write_json(directory/STATE, state)
                write_json(directory/'evolution-result.json', report(state))
    if error:
        raise ValueError(error)
    if result is None and reason is None:
        raise ValueError('Worker failure or memory limit; saved data preserved')
    return record


def cooling(directory, seconds, deadline):
    start = time.monotonic()
    with (directory/'cooling.jsonl').open('a', encoding='utf-8') as file:
        file.write(json.dumps({'start': utc(), 'planned_seconds': seconds})+'\n')
    print('COOLING', seconds, flush=True)
    while time.monotonic()-start < seconds:
        if time.time() >= deadline or (directory/'STOP').exists(): break
        time.sleep(1)
    with (directory/'cooling.jsonl').open('a', encoding='utf-8') as file:
        file.write(json.dumps({'end': utc(), 'actual_seconds': time.monotonic()-start})+'\n')


def aggregate(directory, config):
    state = read_state(directory)
    result = report(state)
    # Explicit before/after mutation changes, derived from immutable genotypes.
    def flat(document):
        return {f'{block}.{name}':value for block, weights in
            [('common', document['common']), *sorted(document['decks'].items())] for name,value in weights.items()}
    for individual in result['individuals'].values():
        if individual.get('generation', -1) >= 0:
            base = individual.get('crossover_base') or individual['parents'][0]
            before, after = flat(parameters(base)), flat(individual['parameters'])
            individual['mutation_changes'] = {k:{'before':before.get(k),'after':after.get(k)}
                for k in sorted(before.keys()|after.keys()) if before.get(k) != after.get(k)}
    for g in result['generations']:
        for finding in g.get('analysis', []): finding.pop('path', None)
        if 'decision' in g:
            control = state['evaluations'][f"g{g['index']}-validation-control"]
            value = state['evaluations'][f"g{g['index']}-validation-proposal"]
            g['by_deck'] = {d: group_summary([r for r in value['records'] if r['decks'][r['side']] == d]) for d in config.decks}
            g['validation_delta'] = compare_results(value, control)
            training = state['evaluations'][g['training'][g['proposal']]['label']]
            g['training_by_deck'] = {d: group_summary([r for r in training['records'] if r['decks'][r['side']] == d]) for d in config.decks}
    result['total_games'] = games(directory)
    result['operations'] = read(directory/'operations.json')
    cumulative = 0
    for session in result['operations']['sessions']:
        cumulative += session['seconds']
        if session['task'] == 'train' and session['result_received']:
            target = session['target']
            if target <= len(result['generations']) and 'decision' in result['generations'][target-1]:
                g = result['generations'][target-1]
                g['cumulative_compute_seconds'] = cumulative
                g['cumulative_games'] = session['end_games']
                g['session_games_per_second'] = (session['end_games']-session['start_games'])/session['seconds']
    result['completed_generations'] = sum('decision' in g for g in state['generations'])
    result['study_status'] = 'final_paused' if (directory/'s11-f-final-freeze.json').exists() else 'training_paused'
    result['evaluations'] = {k: v['summary'] for k,v in state['evaluations'].items()}
    final = {}
    for label in ('heldout-formal', 'heldout-start', 'heldout-working'):
        if (directory/f'{label}.json').exists(): final[label] = read(directory/f'{label}.json')
    if len(final) == 3:
        assert result['completed_generations'] == config.generations
        assert result['total_games'] == 103680
        result['study_status'] = 'finished'
        result['final'] = {k: {'version':v['version'], 'summary':v['summary'],
            'by_deck': {d: group_summary([r for r in v['records'] if r['decks'][r['side']] == d]) for d in config.decks}}
            for k,v in final.items()}
        result['final_comparisons'] = {name: compare_results(final[a], final[b]) for name,a,b in
            [('working_vs_formal','heldout-working','heldout-formal'), ('working_vs_start','heldout-working','heldout-start'),
             ('start_vs_formal','heldout-start','heldout-formal')]}
        result['final_unchanged_gate'] = accepted(final['heldout-working'], final['heldout-formal'])
    telemetry = [json.loads(line) for line in (directory/'telemetry.jsonl').read_text().splitlines()] if (directory/'telemetry.jsonl').exists() else []
    result['load'] = {'samples': len(telemetry), 'cpu_temperature_available': False}
    for key in ('cpu_total_percent','system_memory_percent','system_available_mib','job_commit_mib','job_peak_commit_mib'):
        values = [x[key] for x in telemetry if x.get(key) is not None]
        result['load'][key] = {'min':min(values),'max':max(values),'mean':sum(values)/len(values)} if values else None
    result['formal_adoption'] = False
    write_json(BENCH/'s11-f-extended-ga-results.json', result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--pilot', action='store_true')
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--summarize', action='store_true')
    parser.add_argument('--resume', action='store_true', help='Only after explicit authorization of another <=3h session')
    parser.add_argument('--workers-after-pilot', type=int, choices=(2,4))
    args = parser.parse_args()
    plan = prepare(args.workers_after_pilot)
    LOCAL.mkdir(parents=True, exist_ok=True)
    if args.prepare:
        print(json.dumps({k:plan[k] for k in ('planned_games','initial_population','previous_rate_estimate_seconds')},indent=2)); return
    if args.pilot:
        with run_lock(LOCAL/'pilot-operations'):
            print(supervise('train', LOCAL/'pilot', from_dict(plan['pilot_config']), 300, 10), flush=True)
        return
    config = from_dict(plan['config'])
    directory = LOCAL/'main'
    if args.summarize:
        print(json.dumps({'status':aggregate(directory, config)['study_status']}, indent=2)); return
    if not args.run: return
    deadline = time.time()+10800 if args.resume else datetime.fromisoformat(plan['initial_operation_deadline']).timestamp()
    # 10 min reserved for reporting/tests/Git; leave independent final unconsumed if training incomplete.
    compute_deadline = deadline-600
    last_cooling = time.monotonic()
    if (directory/'cooling.jsonl').exists():
        ends = [json.loads(line)['end'] for line in (directory/'cooling.jsonl').read_text().splitlines()
                if 'end' in json.loads(line)]
        if ends:
            last_cooling -= max(0, time.time()-datetime.fromisoformat(ends[-1]).timestamp())
    with run_lock(LOCAL/'main-operations'):
        if (directory/'s11-f-final-freeze.json').exists():
            print('Training already frozen; only resume held-out evaluation', flush=True)
        else:
            while time.time() < compute_deadline:
                completed = sum('decision' in g for g in read_state(directory)['generations']) if (directory/STATE).exists() else 0
                if completed >= config.generations: break
                if time.monotonic()-last_cooling >= 3000:
                    cooling(directory, 600, compute_deadline); last_cooling = time.monotonic()
                supervise('train', directory, config, compute_deadline-time.time(), completed+1)
                state = read_state(directory)
                aggregate(directory, config)
                after = sum('decision' in g for g in state['generations'])
                print('GENERATION_BOUNDARY', after, 'parent',state['parent'],flush=True)
                if after == completed or (directory/'STOP').exists(): return
            state = read_state(directory)
            if sum('decision' in g for g in state['generations']) != config.generations:
                aggregate(directory, config); return
            # Reserve final time using pilot measured rate, with 35% margin + startup.
            pilot = read(LOCAL/'pilot/operations.json')['sessions'][-1]
            rate = (pilot['end_games']-pilot['start_games'])/pilot['seconds']
            reserve = 17280/max(rate, .01)*1.35+120
            if compute_deadline-time.time() < reserve:
                print('FINAL_NOT_STARTED insufficient final reserve', reserve, flush=True)
                aggregate(directory, config); return
            freeze = {'utc':utc(), 'working_parent':state['parent'], 'versions':{
                'heldout-formal':'s6-heuristic-2','heldout-start':PARENT,'heldout-working':state['parent']},
                'training_complete':True, 'no_more_training':True}
            write_json(directory/'s11-f-final-freeze.json', freeze)
        for label in ('heldout-formal','heldout-start','heldout-working'):
            if (directory/f'{label}.json').exists(): continue
            if (directory/'STOP').exists():
                aggregate(directory, config); return
            if time.monotonic()-last_cooling >= 3000:
                cooling(directory, 600, compute_deadline); last_cooling=time.monotonic()
            if time.time() >= compute_deadline: break
            supervise('final',directory,config,compute_deadline-time.time(),label)
            aggregate(directory,config)
            if not (directory/f'{label}.json').exists(): return
        result = aggregate(directory, config)
        print('STUDY',result['study_status'],result['total_games'],flush=True)


if __name__ == '__main__':
    main()
