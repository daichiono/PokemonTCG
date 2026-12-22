"""S11-I1 staged ablation, bounded Windows execution, no GA or formula changes."""
import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from contextlib import closing
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
from itertools import combinations_with_replacement, product
import json
import multiprocessing as mp
from pathlib import Path
import sqlite3
import time

from poketcgsim.agents.ablation.policy import CODES, GROUPS, settings, register
from poketcgsim.agents.training.resources import Job
from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.tactical.policy import version_for
from poketcgsim.simulation.batch import BatchConfig, BatchStore, identity, run_lock
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot, content_hash
from s11_ablation_metrics import TacticalMeter
from s11_extended_ga import Meter

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT/'benchmarks'
LOCAL = ROOT/'data/training_runs/s11-i1-ablation'
PLAN = BENCH/'s11-i1-ablation-plan.json'
DECKS = ('water', 'slowking', 'lucario', 'rayquaza', 'dragapult')
PAIRS = tuple(combinations_with_replacement(DECKS, 2))
BASE = 's9-8ba8620b63aa239f'
OPPONENTS = ('s6-heuristic-1', 's6-heuristic-2', BASE)
FOCUS = ('post_energy', 'route_preservation', 'real_followup', 'copy_route')
SPLITS = {'screen': (814000, 2), 'compare': (824000, 4), 'confirm': (834000, 8), 'formal': (844000, 4)}
_prepared = None


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def snapshot():
    return load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')


def configs():
    result = {}
    def add(label, common=0, overrides=None):
        d = settings(BASE, common, overrides)
        weights = d['multipliers']
        match = next((k for k, v in result.items() if v['settings']['multipliers'] == weights), None)
        if match:
            result[match]['labels'].append(label)
        else:
            result[label] = {'labels': [label], 'settings': d, 'version': register(d)}
    for a, b, c in product((0, 100), repeat=3):
        label = 'groups-'+''.join(name for name, value in zip('ABC', (a, b, c)) if value) if a or b or c else 'zero'
        if a == b == c == 100:
            label = 'full'
        add(label, overrides={k: val for group, val in zip('ABC', (a, b, c)) for k in GROUPS[group]})
    for code in CODES:
        add('only-'+code, overrides={code: 100})
        add('without-'+code, 100, {code: 0})
    for value in (0, 25, 50, 75, 100, 150):
        add('global-'+str(value), value)
    return result


def prepare():
    c = configs()
    source_paths = [Path(__file__), Path(__file__).with_name('s11_ablation_metrics.py'),
                    Path(__file__).with_name('s11_ablation_analysis.py')]
    source = {p.name: sha256(p.read_bytes()).hexdigest() for p in source_paths}
    plan = {'schema': 's11-i1-study-1', 'configs': c, 'splits': SPLITS,
        'future_reservations': {'i2_train': [914000, 915000], 'i2_validation': [924000, 925000], 's12_final': [1014000, 1015000]},
        'pairs': PAIRS, 'opponents': OPPONENTS, 'base': BASE, 'sources': source,
        'snapshot_hash': snapshot().content_hash, 'h_versions': [version_for(b) for b in ('s6-heuristic-2', BASE)],
        'selection': {'focus': 'top 2 of 4 FOCUS by max absolute screening only/remove win delta, tie code name; test full-context 25/50/75/150',
            'compare': 'maximum 6 complete noncontrol configs; worst deck delta >= -10pt then overall delta, worst deck delta, lexicographic name; no significance claim',
            'confirm': 'maximum 2 complete noncontrol candidates, same ranking on compare; freeze before confirmation',
            'formal': 'same two frozen multipliers on formal base plus zero/full, independent 4 seeds; no reselection'},
        'planned_games': {'screen_basic': len(c)*120, 'screen_focus_max': 8*120,
            'compare_max': 8*720, 'confirm_max': 4*1440, 'formal_max': 4*720,
            'maximum_total': len(c)*120+960+5760+5760+2880},
        'resource': {'seconds': 5400, 'workers_max': 4, 'memory_mib': 4096, 'priority': 'Below Normal',
            'pilot_workers': 2, 'cooling_after_active_seconds': 3000, 'cooling_seconds': 600,
            'temperature': 'unavailable; CPU usage does not guarantee thermal safety'},
        'stats': 'paired seed-block bootstrap 2000; descriptive, unadjusted multiple comparisons; small n caution',
        'formal_adoption': False, 'ga_training': False}
    if PLAN.exists():
        prior = read(PLAN); prior.pop('prior_db_seed_audit', None)
        if content_hash(prior) != content_hash(plan):
            raise ValueError('Frozen plan differs')
    if not PLAN.exists():
        # Audit real DB seed metadata, not guesses from file names.
        reserved = [(a, b) for a, b in [*( (v[0], v[0]+v[1]) for v in SPLITS.values()),
                                      *plan['future_reservations'].values()]]
        audited = 0
        for p in (ROOT/'data').rglob('*.sqlite3'):
            if LOCAL in p.parents:
                continue
            with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro', uri=True)) as db:
                try:
                    row = db.execute("select value from meta where key='identity'").fetchone()
                    raw = json.loads(row[0])['config'] if row else None
                except (sqlite3.Error, KeyError):
                    continue
            if raw and 'seed' in raw:
                a = raw['seed']; b = a+(raw['total']+2*len(raw['pairs'])-1)//(2*len(raw['pairs']))
                if any(max(a, x) < min(b, y) for x, y in reserved):
                    raise ValueError(f'Used seed overlaps new reservation: {p}')
                audited += 1
        plan['prior_db_seed_audit'] = audited
        write_json(PLAN, plan)
    return read(PLAN)


def initialize(snap):
    global _prepared
    _prepared = PreparedDecks(snap, DECKS)


def play(task):
    index, decks, versions, seed, first, side = task
    meter = TacticalMeter(side, decks[side], seed+1000003)
    report = run_headless(_prepared, decks, versions, seed, first, on_decision=meter.inspect)
    return {'id': index, **report, 'tactical': meter.result(report)}


def evaluate(pool, snap, label, config, split, opponents, stop):
    start, count = SPLITS[split]
    folder = LOCAL/split
    folder.mkdir(parents=True, exist_ok=True)
    for opponent_index, opponent in enumerate(opponents):
        for side in (0, 1):
            if stop.is_set():
                return False
            versions = (config['version'], opponent) if side == 0 else (opponent, config['version'])
            cfg = BatchConfig(len(PAIRS)*2*count, PAIRS, versions, start)
            path = folder/f'{label}-o{opponent_index}-s{side}.ptcgbatch.sqlite3'
            with run_lock(path):
                store = BatchStore(path, identity(snap, cfg), cfg)
                try:
                    if store.get('metrics_source') not in (None, read(PLAN)['sources']):
                        raise ValueError('Metric source changed')
                    store.set('metrics_source', read(PLAN)['sources']); store.db.commit()
                    done = {r[0] for r in store.db.execute('select id from results')}
                    remaining = iter(i for i in range(cfg.total) if i not in done)
                    pending = {}
                    def feed():
                        if stop.is_set():
                            return
                        for _ in range(max(0, pool._max_workers*2-len(pending))):
                            index = next(remaining, None)
                            if index is None:
                                break
                            _, decks, seed, first = cfg.job(index)
                            pending[pool.submit(play, (index, decks, versions, seed, first, side))] = index
                    feed()
                    while pending and not stop.is_set():
                        ready, _ = wait(pending, timeout=.2, return_when=FIRST_COMPLETED)
                        reports = []
                        for future in ready:
                            pending.pop(future)
                            reports.append(future.result())
                        if reports:
                            store.record(reports, store.get('elapsed') or 0)
                        feed()
                    if stop.is_set():
                        store.set('status', 'paused'); store.db.commit()
                        return False
                    store.set('status', 'finished'); store.db.commit()
                finally:
                    store.close()
    return True


def coordinator(task, workers, gate, stop, ack):
    gate.wait()
    try:
        from s11_ablation_analysis import load_records, summarize, rank_candidates
        plan = read(PLAN)
        snap = snapshot()
        state_path = LOCAL/'study-state.json'
        state = read(state_path) if state_path.exists() else {'evaluations': {}, 'settings': plan['configs'], 'selections': {}}
        def run(label, split, cfg, opponents):
            key = split+'/'+label
            if key in state['evaluations']:
                return
            if not evaluate(pool, snap, label, cfg, split, opponents, stop):
                raise InterruptedError('paused')
            records = load_records(LOCAL/split, label, opponents)
            state['evaluations'][key] = summarize(records)
            if label in ('zero', 'full') and state['evaluations'][key]['incomplete']:
                raise ValueError('Control incomplete: preserve anomaly, do not advance confirmation')
            write_json(state_path, state)
            write_json(LOCAL/'progress.json', {'stage': split, 'label': label, 'completed_evaluations': len(state['evaluations'])})
        with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context('spawn'), initializer=initialize, initargs=(snap,)) as pool:
            for label in ('zero', 'full'):
                run(label, 'screen', state['settings'][label], (BASE,))
            if task == 'pilot':
                ack.value = 1
                return
            for label, cfg in list(state['settings'].items()):
                run(label, 'screen', cfg, (BASE,))
            if 'focus' not in state['selections']:
                control = state['evaluations']['screen/zero']['win_rate']
                impact = {code: max(abs(state['evaluations']['screen/'+label]['win_rate']-control)
                    for label in ('only-'+code, 'without-'+code)) for code in FOCUS}
                chosen = sorted(FOCUS, key=lambda code: (-impact[code], code))[:2]
                state['selections']['focus'] = {'codes': chosen, 'impact': impact, 'based_on': 'screen only'}
                for code in chosen:
                    for percent in (25, 50, 75, 150):
                        label = f'focus-{code}-{percent}'
                        d = settings(BASE, 100, {code: percent})
                        state['settings'][label] = {'labels': [label], 'settings': d, 'version': register(d)}
                write_json(state_path, state)
            for label, cfg in state['settings'].items():
                run(label, 'screen', cfg, (BASE,))
            if 'compare' not in state['selections']:
                state['selections']['compare'] = rank_candidates(state, 'screen', 6)
                write_json(state_path, state)
            for label in ['zero', 'full', *state['selections']['compare']['selected']]:
                run(label, 'compare', state['settings'][label], OPPONENTS)
            if 'confirm' not in state['selections']:
                state['selections']['confirm'] = rank_candidates(state, 'compare', 2)
                write_json(state_path, state)  # Frozen before any confirm seed.
            finalists = ['zero', 'full', *state['selections']['confirm']['selected']]
            for label in finalists:
                run(label, 'confirm', state['settings'][label], OPPONENTS)
            for label in finalists:
                d = settings('s6-heuristic-2', 0, state['settings'][label]['settings']['multipliers'])
                cfg = {'settings': d, 'version': register(d), 'labels': [label]}
                state.setdefault('formal_settings', {})[label] = cfg
                write_json(state_path, state)
                run(label, 'formal', cfg, OPPONENTS)
        state['status'] = 'finished'
        write_json(state_path, state)
        ack.value = 1
    except BaseException as exc:
        write_json(LOCAL/'last-error.json', {'type': type(exc).__name__, 'error': str(exc)})
        ack.value = -1


def supervise(task, workers):
    LOCAL.mkdir(parents=True, exist_ok=True)
    ledger_path = LOCAL/'operations.json'
    ledger = read(ledger_path) if ledger_path.exists() else {'seconds': 0, 'sessions': []}
    if ledger.get('active'):
        ledger['seconds'] += 10  # Conservatively account for unflushed crash tail.
    remaining = 5400-ledger['seconds']
    if remaining < 60:
        raise ValueError('90-minute cumulative compute budget exhausted')
    ctx = mp.get_context('spawn')
    gate, stop, ack = ctx.Event(), ctx.Event(), ctx.Value('i', 0)
    job = Job(4096)
    job.info.Basic.Flags |= 0x20
    job.info.Basic.Priority = 0x4000
    if not job.api.SetInformationJobObject(job.handle, 9, ctypes.byref(job.info), ctypes.sizeof(job.info)):
        job.close(); raise ctypes.WinError(ctypes.get_last_error())
    process = ctx.Process(target=coordinator, args=(task, workers, gate, stop, ack))
    meter = Meter()
    start = time.monotonic(); sampled = 0; high = 0; reason = None
    prior = ledger['seconds']; ledger['active'] = True
    write_json(ledger_path, ledger)
    try:
        process.start(); job.assign(process); gate.set()
        while process.is_alive():
            elapsed = time.monotonic()-start
            if elapsed-sampled >= 10:
                sample = meter.sample(job); sample.update(task=task, elapsed=elapsed)
                with (LOCAL/'telemetry.jsonl').open('a', encoding='utf-8') as f:
                    f.write(json.dumps(sample)+'\n')
                progress = read(LOCAL/'progress.json') if (LOCAL/'progress.json').exists() else {}
                print(json.dumps({'elapsed': round(elapsed), 'cpu': round(sample['cpu_total_percent'], 1),
                    'job_peak_mib': sample['job_peak_commit_mib'], **progress}), flush=True)
                ledger.update(seconds=prior+elapsed); write_json(ledger_path, ledger)
                sampled = elapsed
                high = high+1 if sample['cpu_total_percent'] >= 85 else 0
                if high >= 6 or sample['system_available_mib'] < 1024:
                    reason = 'high_cpu_or_low_memory'; break
            if (LOCAL/'STOP').exists():
                reason = 'manual_stop'; break
            if elapsed >= remaining-15:
                reason = 'budget'; break
            if elapsed >= 3000-(prior % 3000):
                reason = 'cooling_boundary'; break
            time.sleep(.1)
        if reason:
            stop.set(); process.join(timeout=2)
            if process.is_alive(): job.terminate()
        process.join(timeout=2)
    finally:
        job.close()
        if process.pid is not None:
            process.join(timeout=2)
            if process.is_alive():
                process.terminate(); process.join(timeout=2)
        ledger.update(seconds=prior+time.monotonic()-start, active=False)
        ledger['sessions'].append({'task': task, 'workers': workers, 'seconds': time.monotonic()-start,
                                   'ack': ack.value, 'reason': reason})
        write_json(ledger_path, ledger)
    if ack.value == -1 and not reason:
        raise ValueError(read(LOCAL/'last-error.json'))
    if ack.value != 1 and not reason:
        raise ValueError('Coordinator failed; saved SQLite results preserved')
    print('SESSION', ledger['sessions'][-1], flush=True)
    return reason


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--pilot', action='store_true')
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--report', action='store_true')
    args = parser.parse_args()
    if args.prepare:
        p = prepare(); print(json.dumps(p['planned_games']), flush=True)
    if args.pilot:
        supervise('pilot', 2)
    if args.run:
        ledger = read(LOCAL/'operations.json')
        pilot = next(s for s in ledger['sessions'] if s['task'] == 'pilot' and s['ack'] == 1)
        # Decide only from throughput/telemetry, never control win rates.
        rate = 240/pilot['seconds']
        estimate = read(PLAN)['planned_games']['maximum_total']/max(rate*1.5, .01)
        if estimate > 5400-ledger['seconds']-120:
            raise ValueError(f'Estimated {estimate:.0f}s exceeds remaining budget; freeze a smaller scope first')
        write_json(LOCAL/'worker-decision.json', {'workers': 4, 'pilot_games_per_second': rate,
            'estimated_seconds': estimate, 'basis': '2-worker throughput; conservative 1.5x at 4 workers; not win rates'})
        reason = supervise('run', 4)
        if reason == 'cooling_boundary':
            print('COOLING 600 seconds, no compute workers', flush=True)
            for _ in range(600):
                if (LOCAL/'STOP').exists(): return
                time.sleep(1)
            supervise('run', 4)
    if args.report:
        from s11_ablation_analysis import report
        report()


if __name__ == '__main__':
    mp.freeze_support()
    main()
