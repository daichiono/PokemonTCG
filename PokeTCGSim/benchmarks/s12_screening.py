"""Frozen S12 screening only; retained Batch/Headless/Windows Job infrastructure.

No training, search-budget tuning, recipe changes, or independent final evaluation.
Completed batches are report-only. Local SQLite and operations checkpoints remain private.
"""
import argparse
import ctypes
import json
import multiprocessing as mp
import sqlite3
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from contextlib import closing
from dataclasses import asdict
from hashlib import sha256
from itertools import combinations_with_replacement
from pathlib import Path

from s12_quality_audit import CANDIDATES
from s11_extended_ga import Meter
from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.training.resources import Job
from poketcgsim.agents.versions import is_supported
from poketcgsim.replay.history import CARD_EFFECT_REVISION
from poketcgsim.rules.engine import REVISION
from poketcgsim.simulation.batch import BatchConfig, BatchStore, identity, run_lock
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot, content_hash

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / 'benchmarks'
LOCAL = ROOT / 'data/batch_runs/s12-screening'
PLAN = BENCH / 's12-screening-plan.json'
DECKS = ('water', 'slowking', 'lucario', 'rayquaza', 'dragapult')
PAIRS = tuple(combinations_with_replacement(DECKS, 2))
OPPONENTS = ('Baseline', 'A', 'C', 'F')
PILOT_SEED = 3044000
SCREEN_SEED = 3144000
INHERITED = 1200
FUNCTIONAL = 400
MATCH_CAP = 1200


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def snapshot():
    return load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')


def aliases():
    # All 48 logical candidate/opponent/placement cells refer to 32 distinct
    # ordered version pairs. Reuse only identical actual conditions, not outcomes.
    cells = {}
    for candidate in CANDIDATES:
        for opponent in OPPONENTS:
            for side in (0, 1):
                roles = (candidate, opponent) if side == 0 else (opponent, candidate)
                key = '__'.join(roles)
                versions = tuple(CANDIDATES[r] for r in roles)
                cells.setdefault(key, {'roles': roles, 'versions': versions, 'views': []})['views'].append(
                    {'candidate': candidate, 'opponent': opponent, 'side': side})
    assert len(cells) == 32 and sum(len(c['views']) for c in cells.values()) == 48
    return cells


def prepare():
    if PLAN.exists():
        plan = read(PLAN)
        assert plan['snapshot_hash'] == snapshot().content_hash
        assert plan['card_effect_revision'] == CARD_EFFECT_REVISION
        assert plan['audit_hash'] == content_hash(read(BENCH / 'S12_TACTICAL_AUDIT.json'))
        for name, digest in plan['sources'].items():
            assert sha256((ROOT / name).read_bytes()).hexdigest() == digest, 'Frozen source changed: ' + name
        assert plan['versions'] == CANDIDATES
        return plan
    audit = read(BENCH / 'S12_TACTICAL_AUDIT.json')
    assert audit['rule_revision'] == REVISION and audit['card_effect_revision'] == CARD_EFFECT_REVISION
    assert all(r['all_actions_legal'] and r['hidden_boundary']['recorded_budget_action_equal'] for r in audit['results'])
    assert all(is_supported(version) for version in CANDIDATES.values())
    checked = 0
    for path in (ROOT / 'data').rglob('*.sqlite3'):
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            try:
                row = db.execute("select value from meta where key='identity'").fetchone()
                config = json.loads(row[0]).get('config', {}) if row else {}
            except (sqlite3.Error, ValueError):
                continue
        if not {'seed', 'total', 'pairs'} <= config.keys():
            continue
        start = config['seed']
        end = start + (config['total'] + 2 * len(config['pairs']) - 1) // (2 * len(config['pairs']))
        for lower, upper in ((PILOT_SEED, PILOT_SEED + 1), (SCREEN_SEED, SCREEN_SEED + 4), (1014000, 1015000)):
            if max(start, lower) < min(end, upper):
                raise ValueError('Reserved seed already used: ' + str(path.relative_to(ROOT)))
        checked += 1
    paths = [*sorted((ROOT / 'src').rglob('*.py')), Path(__file__), BENCH / 's12_tactical_audit.py']
    plan = {'schema': 's12-screening-plan-1', 'versions': CANDIDATES, 'opponents': OPPONENTS,
            'pairs': PAIRS, 'snapshot_hash': snapshot().content_hash,
            'rule_revision': REVISION, 'card_effect_revision': CARD_EFFECT_REVISION,
            'audit_hash': content_hash(audit), 'audited_old_DBs': checked,
            'sources': {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in paths},
            'pilot_seed': PILOT_SEED, 'screen_seed': SCREEN_SEED, 'reserved_screen_seeds_max': 4,
            'independent_reserved_unconsumed': [1014000, 1014999],
            'conditions': {'step_limit': 1000, 'timeout_seconds': 90, 'strategy': 'deck',
                           'same_version_pair_reuse': 'one actual game, separately labelled perspectives'},
            'resources': {'inherited_seconds': INHERITED, 'functional_reserved_seconds': FUNCTIONAL,
                          'new_matches_cap_seconds': MATCH_CAP, 'overall_seconds': 7200,
                          'workers_max': 4, 'pilot_workers': 2, 'job_memory_mib': 4096,
                          'priority': 'Below Normal', 'continuous_limit_seconds': 3000, 'temperature_c': None},
            'selection': 'screening only; no Champion promotion, no tuning, no independent evaluation',
            'aliases': aliases()}
    write_json(PLAN, plan)
    return read(PLAN)


def initialize(snap):
    global _prepared
    _prepared = PreparedDecks(snap, DECKS)


def play(task):
    index, decks, seed, first, versions = task
    timings = [[], []]
    nonforced = [[], []]
    counts = [Counter(), Counter()]
    first_damage = [None, None]
    first_evolution = [None, None]
    mulligans = None
    max_nodes = 0

    def inspect(before, decision, observation, after, events):
        nonlocal mulligans, max_nodes
        side = observation['player']
        mulligans = list(before.mulligans)
        elapsed = observation['_headless_decision_ms']
        timings[side].append(elapsed)
        if len(observation['actions']) > 1:
            nonforced[side].append(elapsed)
        kind = decision.selected.action.kind
        counts[side]['decisions'] += 1
        counts[side]['kind_' + kind] += 1
        if kind in ('evolve', 'rare_candy') and first_evolution[side] is None:
            first_evolution[side] = before.turn
        if kind in ('attack', 'copy_attack') and first_damage[side] is None:
            if any(e.kind in ('damage', 'damage_counters') and e.value > 0 for e in events[1:]):
                first_damage[side] = before.turn
        report = getattr(decision, 'selective', None)
        if report is not None:
            for name in ('triggered', 'nodes', 'overridden'):
                counts[side][name] += report[name]
            counts[side]['time_stop'] += report['reason'] == 'time_safety'
            max_nodes = max(max_nodes, report['nodes'])

    result = run_headless(_prepared, decks, versions, seed, first, on_decision=inspect, timeout_seconds=90)
    return {'id': index, **result, 'decision_ms': timings, 'nonforced_ms': nonforced,
            'diagnostics': [dict(c) for c in counts], 'first_direct_attack_damage': first_damage,
            'first_evolution': first_evolution, 'mulligans': mulligans, 'max_nodes': max_nodes}


def batches(stage, plan):
    if stage == 'pilot':
        cells = {name: {'versions': versions} for name, versions in (
            ('F__A', (CANDIDATES['F'], CANDIDATES['A'])), ('A__F', (CANDIDATES['A'], CANDIDATES['F'])))}
        count, seed = 1, PILOT_SEED
    else:
        scope = read(LOCAL / 'screening-scope.json')
        assert scope['plan_hash'] == content_hash(plan)
        cells, count, seed = plan['aliases'], scope['seeds'], SCREEN_SEED
    for name, cell in cells.items():
        yield name, BatchConfig(30 * count, PAIRS, tuple(cell['versions']), seed, timeout_seconds=90)


def coordinator(stage, workers, gate, stop, ack):
    gate.wait()
    try:
        plan = prepare(); snap = snapshot(); folder = LOCAL / stage
        folder.mkdir(parents=True, exist_ok=True)
        with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context('spawn'),
                                 initializer=initialize, initargs=(snap,)) as pool:
            for name, config in batches(stage, plan):
                if stop.is_set():
                    break
                path = folder / (name + '.sqlite3')
                with run_lock(path):
                    store = BatchStore(path, identity(snap, config), config)
                    try:
                        done = {r[0] for r in store.db.execute('select id from results')}
                        todo = iter(i for i in range(config.total) if i not in done)
                        pending = {}; start = time.monotonic(); prior = store.get('elapsed') or 0
                        store.set('status', 'running'); store.db.commit()
                        while not stop.is_set():
                            while len(pending) < workers:
                                index = next(todo, None)
                                if index is None:
                                    break
                                pending[pool.submit(play, (*config.job(index), config.versions))] = index
                            if not pending:
                                break
                            ready, _ = wait(pending, timeout=.25, return_when=FIRST_COMPLETED)
                            for future in ready:
                                pending.pop(future)
                                report = future.result()
                                store.record([report], prior + time.monotonic() - start)
                                if not report['completed'] or report['error'] is not None:
                                    raise ValueError('Incomplete game; preserve result and stop')
                                assert report['max_nodes'] <= 256
                                write_json(LOCAL / 'progress.json', {'stage': stage, 'batch': name,
                                           'completed': store.db.execute('select count(*) from results').fetchone()[0], 'total': config.total})
                        complete = store.db.execute('select count(*) from results').fetchone()[0] == config.total
                        store.set('status', 'finished' if complete else 'paused'); store.db.commit()
                    finally:
                        store.close()
        ack.value = 1 if not stop.is_set() else 2
    except BaseException as exc:
        import traceback
        write_json(LOCAL / 'last-error.json', {'error': str(exc), 'traceback': traceback.format_exc()})
        ack.value = -1


def supervise(stage, workers):
    plan = prepare(); LOCAL.mkdir(parents=True, exist_ok=True)
    if stage == 'pilot' and workers != 2:
        raise ValueError('Pilot uses 2 workers')
    configs = list(batches(stage, plan))
    complete = True
    for name, config in configs:
        path = LOCAL / stage / (name + '.sqlite3')
        if not path.exists():
            complete = False; break
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            complete &= db.execute('select count(*) from results').fetchone()[0] == config.total
    if complete:
        raise ValueError('Already finished; use report, never rerun completed matches')
    ledger_path = LOCAL / 'operations.json'
    ledger = read(ledger_path) if ledger_path.exists() else {'seconds': 0, 'active': False, 'sessions': []}
    if ledger['active']:
        ledger['seconds'] += 10
    remaining = min(MATCH_CAP - ledger['seconds'], 7200 - INHERITED - FUNCTIONAL - ledger['seconds'], 3000)
    if remaining < 30:
        raise ValueError('Resource budget exhausted')
    ctx = mp.get_context('spawn')
    gate, stop, ack = ctx.Event(), ctx.Event(), ctx.Value('i', 0)
    job = Job(4096)
    job.info.Basic.Flags |= 0x20; job.info.Basic.Priority = 0x4000
    if not job.api.SetInformationJobObject(job.handle, 9, ctypes.byref(job.info), ctypes.sizeof(job.info)):
        raise ctypes.WinError(ctypes.get_last_error())
    process = ctx.Process(target=coordinator, args=(stage, workers, gate, stop, ack))
    meter = Meter(); start = time.monotonic(); prior = ledger['seconds']; sampled = 0; reason = None
    ledger['active'] = True; write_json(ledger_path, ledger)
    try:
        process.start(); job.assign(process); gate.set()
        while process.is_alive():
            elapsed = time.monotonic() - start
            if elapsed - sampled >= 10:
                sample = meter.sample(job); sample.update(stage=stage, elapsed=elapsed)
                with (LOCAL / 'telemetry.jsonl').open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(sample) + '\n')
                print(json.dumps({'elapsed': round(elapsed), 'cpu': sample['cpu_total_percent'],
                                  'job_peak_mib': sample['job_peak_commit_mib'],
                                  **(read(LOCAL / 'progress.json') if (LOCAL / 'progress.json').exists() else {})}), flush=True)
                ledger['seconds'] = prior + elapsed; write_json(ledger_path, ledger); sampled = elapsed
                if sample['system_available_mib'] < 1024:
                    reason = 'low_memory'; break
            if elapsed >= remaining - 10:
                reason = 'budget'; break
            if (LOCAL / 'STOP').exists():
                reason = 'manual_stop'; break
            time.sleep(.1)
        if reason:
            stop.set(); process.join(timeout=2)
        if process.is_alive():
            job.terminate()
        process.join(timeout=2)
    finally:
        job.close()
        if process.pid:
            process.join(timeout=2)
        elapsed = time.monotonic() - start
        ledger.update(seconds=prior + elapsed, active=False)
        ledger['sessions'].append({'stage': stage, 'workers': workers, 'seconds': elapsed, 'ack': ack.value, 'stop': reason})
        write_json(ledger_path, ledger)
    if ack.value == -1:
        raise ValueError(read(LOCAL / 'last-error.json'))
    if ack.value != 1:
        raise ValueError('Paused; completed IDs preserved')
    print('FINISHED', stage, round(ledger['seconds'], 3), flush=True)


def freeze_scope():
    plan = prepare(); destination = LOCAL / 'screening-scope.json'
    if destination.exists():
        return read(destination)
    if (LOCAL / 'screening').exists():
        raise ValueError('Screening started before scope freeze')
    rows = []
    for path in (LOCAL / 'pilot').glob('*.sqlite3'):
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            rows.extend(json.loads(row[0]) for row in db.execute('select report from results'))
    assert len(rows) == 60 and all(row['completed'] for row in rows)
    # Timing only: never read wins to set screening size.
    seconds = read(LOCAL / 'operations.json')['seconds']
    predicted_per_seed = seconds * (960 / 60) * (2 / 4) * 1.5
    available = MATCH_CAP - seconds - 30
    seeds = 4 if predicted_per_seed * 4 < available * .8 else 2
    if predicted_per_seed * seeds >= available * .8:
        raise ValueError('Pilot too slow; revise before screening, no extra budget')
    scope = {'schema': 's12-screening-scope-1', 'plan_hash': content_hash(plan),
             'frozen_before_screening': True, 'seed_start': SCREEN_SEED, 'seeds': seeds,
             'physical_games': 960 * seeds, 'logical_candidate_views': 1440 * seeds,
             'timing_only_prediction_seconds_per_seed_at_4_workers': predicted_per_seed,
             'new_final_evaluation_games': 0}
    write_json(destination, scope); write_json(BENCH / 's12-screening-scope.json', scope)
    print(json.dumps(scope), flush=True)
    return scope


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--freeze-scope', action='store_true')
    parser.add_argument('--run', choices=('pilot', 'screening'))
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if not 1 <= args.workers <= 4:
        parser.error('workers 1..4')
    if args.prepare:
        plan = prepare()
        print(json.dumps({'plan_hash': content_hash(plan), 'seed_audited_DBs': plan['audited_old_DBs'],
                          'pilot_games': 60, 'max_screening_games': 3840, 'unique_pairs': 32}))
    if args.freeze_scope:
        freeze_scope()
    if args.run:
        supervise(args.run, args.workers)


if __name__ == '__main__':
    main()
