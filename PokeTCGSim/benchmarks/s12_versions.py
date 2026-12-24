"""S12 frozen registered-version comparison, no policy or recipe optimization.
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

from s12_quality_audit import CANDIDATES as ALL_CANDIDATES
CANDIDATES = {k: ALL_CANDIDATES[k] for k in ("C", "F")}
from s11_extended_ga import Meter
from s12_atomic import write_json
from poketcgsim.agents.training.resources import Job
from poketcgsim.agents.versions import is_supported
from poketcgsim.replay.history import CARD_EFFECT_REVISION
from poketcgsim.rules.engine import REVISION
from poketcgsim.simulation.batch import BatchConfig, BatchStore, identity, run_lock
from s12_version_headless import PreparedDecks, run_headless
from s12_version_inputs import snapshot, VERSIONS, OPPONENT_DECKS
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot, content_hash

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / 'benchmarks'
LOCAL = ROOT / 'data/batch_runs/s12-versions'
PLAN = BENCH / 's12-version-plan.json'
DECKS = ('water', 'slowking', 'lucario', 'rayquaza', 'dragapult')
PAIRS = tuple(combinations_with_replacement(DECKS, 2))
OPPONENTS = ('A', 'B', 'C', 'F')
PILOT_SEED = 3544000
SCREEN_SEED = 1014100
INHERITED = 3564.689
FUNCTIONAL = 600
MATCH_CAP = 2800


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def aliases():
    cells = {}
    for focal in VERSIONS:
        for candidate in CANDIDATES:
            for opponent in CANDIDATES:
                for opponent_deck in OPPONENT_DECKS:
                    for side in (0,1):
                        roles=(candidate,opponent) if side==0 else (opponent,candidate)
                        pair=(focal,opponent_deck) if side==0 else (opponent_deck,focal)
                        key='__'.join(roles)
                        cell=cells.setdefault(key,{'roles':roles,'versions':tuple(CANDIDATES[r] for r in roles),'pairs':[],'views':[]})
                        if pair not in cell['pairs']:
                            cell['pairs'].append(pair)
                        cell['views'].append({'focal_version':focal,'candidate':candidate,'opponent':opponent,'opponent_deck':opponent_deck,'side':side,'pair':pair})
    assert len(cells)==4 and all(len(c['pairs'])==36 for c in cells.values())
    assert sum(len(c['views']) for c in cells.values())==160
    return cells


def prepare():
    if PLAN.exists():
        plan=read(PLAN)
        assert plan['snapshot_hash']==snapshot().content_hash
        assert plan['card_effect_revision']==CARD_EFFECT_REVISION and REVISION=='5'
        for name,digest in plan['sources'].items():
            assert sha256((ROOT.parent/name).read_bytes()).hexdigest()==digest,name
        assert plan['versions']==CANDIDATES
        return plan
    assert REVISION=='5' and all(is_supported(v) for v in CANDIDATES.values())
    old=read(BENCH/'s12-final-plan.json')
    for name,digest in old['sources'].items():
        if name.startswith('src/poketcgsim/agents/'):
            assert sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    checked=0
    for path in (ROOT/'data').rglob('*.sqlite3'):
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            try:
                row=db.execute("select value from meta where key='identity'").fetchone()
                config=json.loads(row[0]).get('config',{}) if row else {}
            except (sqlite3.Error,ValueError):
                continue
        if not {'seed','total','pairs'}<=config.keys():continue
        start=config['seed'];end=start+(config['total']+2*len(config['pairs'])-1)//(2*len(config['pairs']))
        for lo,hi in ((PILOT_SEED,PILOT_SEED+1),(SCREEN_SEED,SCREEN_SEED+24)):
            if max(start,lo)<min(end,hi):raise ValueError('Reserved seed already used: '+str(path.relative_to(ROOT)))
        checked+=1
    paths=[*sorted((ROOT/'src').rglob('*.py')),Path(__file__),BENCH/'s12_version_headless.py',BENCH/'s12_version_inputs.py',BENCH/'s12_atomic.py',BENCH/'s12-version-recipes.json',ROOT.parent/'Shared/seed/dashboard.json',*sorted((ROOT.parent/'Shared/rules/official-decks').glob('*.json'))]
    plan={'schema':'s12-version-plan-1','versions':CANDIDATES,'opponents':tuple(CANDIDATES),
          'focal_versions':VERSIONS,'opponent_recipes':OPPONENT_DECKS,
          'snapshot_hash':snapshot().content_hash,'rule_revision':REVISION,'card_effect_revision':CARD_EFFECT_REVISION,
          'aliases':aliases(),'sources':{p.relative_to(ROOT.parent).as_posix():sha256(p.read_bytes()).hexdigest() for p in paths},
          'audited_old_DBs':checked,'pilot_seed':PILOT_SEED,'independent_seed_start':SCREEN_SEED,'independent_seed_blocks':24,
          'conditions':{'step_limit':1000,'timeout_seconds':90,'strategy':'deck','same_opponents_between_versions':True,'same_version_mirror_opponent':'old fixed version, never silently changed to the new version'},
          'resource':{'inherited_seconds':INHERITED,'functional_reserved_seconds':FUNCTIONAL,'match_cap_seconds':MATCH_CAP,'overall_seconds':7200,'max_workers':4,'pilot_workers':2,'memory_mib':4096,'priority':'Below Normal','temperature_c':None},
          'analysis':{'primary':'per family and own AI, new minus old paired score-rate difference over same two opponent AIs, five fixed recipes, seed/side/first','CI':'24 paired seed-block bootstrap, 2000 resamples, RNG 91217','AI_interaction':'F version delta minus C version delta, same seed blocks','multiplicity':'two families x two AIs; per family C/F and matchup/tactical secondary exploratory; no automatic recipe adoption'},
          'selection':'registered recipes only; no AI/formula/weight/recipe edits; no new optimization; keep previous conditional C recommendation'}
    write_json(PLAN,plan);return read(PLAN)


def initialize(snap):
    global _prepared
    _prepared = PreparedDecks(snap, tuple(dict.fromkeys((*VERSIONS,*OPPONENT_DECKS))))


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
        if kind in ('gilly','gilly_search'):
            counts[side]['gilly_generic_base_only'] += all(f.code=='base' for f in decision.selected.factors)
        if kind=='gilly_search' and after.phase=='main':
            selected=next((e.cards for e in events if e.kind=='reveal'),())
            counts[side]['gilly_retrieved'] += len(selected)
            counts[side]['gilly_finished_empty'] += not selected
        if kind=='attach_tool' and before.definition(decision.selected.action.card).id=='official:46820':
            counts[side]['belt_attached'] += 1
            counts[side]['belt_attached_active'] += decision.selected.action.target==before.players[side].active.stack[0]
        if kind in ('attack','copy_attack') and before.players[side].active.tool and before.definition(before.players[side].active.tool).id=='official:46820':
            counts[side]['attacks_with_belt'] += 1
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


def batches(stage,plan):
    if stage=='pilot':
        count,seed=1,PILOT_SEED
    else:
        scope=read(LOCAL/'version-scope.json');assert scope['plan_hash']==content_hash(plan)
        count,seed=scope['seeds'],SCREEN_SEED
    for name,cell in plan['aliases'].items():
        pairs=tuple(tuple(p) for p in cell['pairs'])
        yield name,BatchConfig(2*len(pairs)*count,pairs,tuple(cell['versions']),seed,timeout_seconds=90)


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
    if stage=='pilot' and workers!=2:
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
    plan=prepare();destination=LOCAL/'version-scope.json'
    if destination.exists():return read(destination)
    if (LOCAL/'compare').exists():raise ValueError('Comparison started before freeze')
    count=0
    for name,config in batches('pilot',plan):
        path=LOCAL/'pilot'/(name+'.sqlite3')
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
            rows=[json.loads(r[0]) for r in db.execute('select report from results')]
            assert len(rows)==config.total and all(r['completed'] and r['error'] is None for r in rows)
            count+=len(rows)
    assert count==288
    ledger=read(LOCAL/'operations.json');assert ledger['active'] is False
    pilot_seconds=sum(s['seconds'] for s in ledger['sessions'] if s['stage']=='pilot')
    predicted=pilot_seconds*(2/4)*24*1.6
    available=min(MATCH_CAP-ledger['seconds'],7200-INHERITED-FUNCTIONAL-ledger['seconds'])
    assert predicted<available-120,(predicted,available)
    scope={'schema':'s12-version-scope-1','plan_hash':content_hash(plan),'frozen_before_comparison':True,'seeds':24,'seed_start':SCREEN_SEED,
           'physical_games':288*24,'logical_focal_candidate_views':320*24,'pilot_games':288,'pilot_workers':2,'compare_workers':4,
           'pilot_seconds':pilot_seconds,'predicted_comparison_seconds_safety_1_6':predicted,'remaining_match_seconds_before_comparison':available,
           'size_selected_without_comparison_outcomes':True}
    write_json(destination,scope);write_json(BENCH/'s12-version-scope.json',scope);print(json.dumps(scope),flush=True);return scope


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--freeze-scope', action='store_true')
    parser.add_argument('--run', choices=('pilot','compare'))
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if not 1 <= args.workers <= 4:
        parser.error('workers 1..4')
    if args.prepare:
        plan = prepare()
        print(json.dumps({'plan_hash': content_hash(plan), 'seed_audited_DBs': plan['audited_old_DBs'],
                          'pilot_games':288,'comparison_games':6912,'AI_configurations':4}))
    if args.freeze_scope:
        freeze_scope()
    if args.run:
        supervise(args.run, args.workers)


if __name__ == '__main__':
    main()
