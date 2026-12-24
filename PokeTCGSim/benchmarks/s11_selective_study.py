"""Frozen A/B/C J1 evaluation, bounded Windows Job and SQLite resume."""
import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from contextlib import closing
import ctypes
from dataclasses import asdict
from hashlib import sha256
from itertools import combinations_with_replacement
import json
import multiprocessing as mp
from pathlib import Path
import sqlite3
import time

from poketcgsim.agents.ablation.policy import load as load_aux
from poketcgsim.agents.selective.config import SelectiveConfig, register, load as load_selective
from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.training.resources import Job
from poketcgsim.simulation.batch import BatchConfig, BatchStore, identity, run_lock
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot, content_hash
from s11_extended_ga import Meter
from s11_selective_metrics import SelectiveMeter

ROOT=Path(__file__).resolve().parents[1]
BENCH=ROOT/'benchmarks'
LOCAL=ROOT/'data/batch_runs/s11-j1b-selective-v2'
PLAN=BENCH/'s11-j1b-plan.json'
DECKS=('water','slowking','lucario','rayquaza','dragapult')
PAIRS=tuple(combinations_with_replacement(DECKS,2))
_prepared=None


def read(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def snapshot(): return load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')


def prepare(evaluator=None):
    if PLAN.exists():
        plan=read(PLAN)
        for name,digest in plan['sources'].items():
            if sha256((ROOT/name).read_bytes()).hexdigest()!=digest:raise ValueError('Study source changed: '+name)
        for role in ('X','Y','S','Z'):
            if asdict(load_selective(plan['versions'][role]))!=plan['configs'][role]:raise ValueError('Profile changed')
        if snapshot().content_hash!=plan['snapshot_hash']:raise ValueError('Recipe changed')
        return plan
    configs={k:SelectiveConfig(mode=mode) for k,mode in [('X','strict'),('Y','tactical'),('S','shadow_tactical'),('Z','disabled')]}
    sources=[*sorted((ROOT/'src/poketcgsim/agents/selective').glob('*.py')),
        *sorted((ROOT/'src/poketcgsim/agents/planner').glob('*.py')),
        Path(__file__),BENCH/'s11_selective_metrics.py',BENCH/'s11_multiplier_metrics.py',BENCH/'s11_ablation_metrics.py',
        ROOT/'src/poketcgsim/agents/versions.py',ROOT/'src/poketcgsim/simulation/headless.py',ROOT/'src/poketcgsim/simulation/batch.py']
    plan={'schema':'s11-j1b-study-1','versions':{'A':'s6-heuristic-2','B':'s11i-2a1e18957f71dfaf',**{k:register(c) for k,c in configs.items()}},
        'configs':{k:asdict(c) for k,c in configs.items()},'auxiliary_settings':load_aux('s11i-2a1e18957f71dfaf'),
        'pairs':PAIRS,'sources':{p.relative_to(ROOT).as_posix():sha256(p.read_bytes()).hexdigest() for p in sources},
        'snapshot_hash':snapshot().content_hash,'shadow':{'start':1344300,'count':2},'pilot':{'start':1444100,'count':2},
        'comparison':{'start':1545000,'maximum_count':8,'performance_only_scope_options':[8,4,2]},
        'planned_maximum_games':3120,'resource':{'seconds':3600,'workers_max':4,'memory_mib':4096,'priority':'Below Normal','pilot_workers':2,'temperature_c':None},
        'selection':'fixed D1/D2; no win-rate tuning or reselection; scope determined by pilot throughput only',
        'formal_adoption':False,'j2_started':False,'J1_retained_ID':'s11j-cf6cd838ac571baa',
        'prior_J1_results_sha256':sha256((BENCH/'S11_TACTICAL_PLANNER_RESULTS.json').read_bytes()).hexdigest()}
    reserved=[(1344300,1344302),(1444100,1444102),(1545000,1545008)]
    audited=0
    for p in (ROOT/'data').rglob('*.sqlite3'):
        if LOCAL in p.parents:continue
        with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            try:
                row=db.execute("select value from meta where key='identity'").fetchone();raw=json.loads(row[0])['config'] if row else None
            except (sqlite3.Error,KeyError):continue
        if raw and 'seed' in raw:
            a=raw['seed'];b=a+(raw['total']+2*len(raw['pairs'])-1)//(2*len(raw['pairs']))
            if any(max(a,x)<min(b,y) for x,y in reserved):raise ValueError('Used seed overlap: '+str(p))
            audited+=1
    plan['prior_db_seed_audit']=audited;write_json(PLAN,plan);return read(PLAN)


def initialize(snap):
    global _prepared
    _prepared=PreparedDecks(snap,DECKS)


def play(task):
    index,decks,versions,seed,first=task
    meters=[SelectiveMeter(side,decks[side],seed+1000003) for side in (0,1)]
    def inspect(*args):
        for meter in meters: meter.inspect(*args)
    report=run_headless(_prepared,decks,versions,seed,first,on_decision=inspect,timeout_seconds=120)
    return {'id':index,**report,'measurements':[m.result(report) for m in meters]}


def coordinator(task,workers,gate,stop,ack):
    gate.wait()
    try:
        plan=prepare(); snap=snapshot(); folder=LOCAL/task; folder.mkdir(parents=True,exist_ok=True)
        split=plan[task] if task in ('shadow','pilot') else read(LOCAL/'comparison-scope.json')
        if task=='comparison' and split['plan_identity']!=content_hash(plan): raise ValueError('Final scope identity differs')
        state_path=LOCAL/'study-state.json'
        state=read(state_path) if state_path.exists() else {'identity':content_hash(plan),'phases':{},'status':'ready'}
        if state['identity']!=content_hash(plan): raise ValueError('Study checkpoint identity differs')
        if state['phases'].get(task,{}).get('status')=='finished': ack.value=1; return
        with ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=initialize,initargs=(snap,)) as pool:
            for duel in (('SA',) if task=='shadow' else ('BA','XA','YA','XB','YB')):
                for placement in (0,1):
                    roles=tuple(duel) if placement==0 else tuple(reversed(duel))
                    versions=tuple(plan['versions'][r] for r in roles)
                    cfg=BatchConfig(len(PAIRS)*2*split['count'],PAIRS,versions,split['start'],timeout_seconds=120)
                    path=folder/f'{duel}-p{placement}.ptcgbatch.sqlite3'
                    write_json(LOCAL/'progress.json',{'phase':task,'duel':duel,'placement':placement,'count':split['count']})
                    with run_lock(path):
                        store=BatchStore(path,identity(snap,cfg),cfg)
                        try:
                            if store.get('j1b_plan') not in (None,content_hash(plan)): raise ValueError('Metric/study source differs')
                            store.set('j1b_plan',content_hash(plan)); store.db.commit()
                            done={r[0] for r in store.db.execute('select id from results')}
                            remaining=iter(i for i in range(cfg.total) if i not in done); pending={}
                            def feed():
                                if stop.is_set(): return
                                for _ in range(max(0,workers*2-len(pending))):
                                    index=next(remaining,None)
                                    if index is None: break
                                    _,decks,seed,first=cfg.job(index)
                                    pending[pool.submit(play,(index,decks,versions,seed,first))]=index
                            feed()
                            while pending and not stop.is_set():
                                ready,_=wait(pending,timeout=.2,return_when=FIRST_COMPLETED)
                                reports=[]
                                for future in ready:
                                    pending.pop(future); reports.append(future.result())
                                if reports: store.record(reports,store.get('elapsed') or 0)
                                feed()
                            if stop.is_set(): ack.value=2; return
                            if store.db.execute('select count(*) from results').fetchone()[0]!=cfg.total: raise ValueError('Incomplete result mask')
                            reports=[json.loads(r[0]) for r in store.db.execute('select report from results')]
                            if any(not r['completed'] for r in reports):
                                store.set('status','anomaly'); store.db.commit(); raise ValueError('Incomplete game: preserve result, halt evaluation')
                            store.set('status','finished'); store.db.commit()
                        finally: store.close()
        state['phases'][task]={'status':'finished','start':split['start'],'count':split['count']}
        state['status']='finished' if task=='comparison' else 'pilot_complete'
        write_json(state_path,state); ack.value=1
    except BaseException as exc:
        import traceback
        write_json(LOCAL/'last-error.json',{'type':type(exc).__name__,'error':str(exc),'traceback':traceback.format_exc()})
        ack.value=-1


def supervise(task, workers):
    LOCAL.mkdir(parents=True, exist_ok=True)
    ledger_path = LOCAL/'operations.json'
    ledger = read(ledger_path) if ledger_path.exists() else {'seconds': 0, 'sessions': []}
    if ledger.get('active'):
        ledger['seconds'] += 10  # Conservatively account for unflushed crash tail.
    remaining = 3600-ledger['seconds']
    if remaining < 60:
        raise ValueError('60-minute cumulative compute budget exhausted')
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
    parser=argparse.ArgumentParser()
    parser.add_argument('--evaluator')
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--shadow',action='store_true')
    parser.add_argument('--pilot',action='store_true')
    parser.add_argument('--run',action='store_true')
    args=parser.parse_args(); plan=prepare(args.evaluator)
    LOCAL.mkdir(parents=True,exist_ok=True)
    if args.prepare: print(json.dumps({'versions':plan['versions'],'maximum_games':3120}),flush=True)
    with run_lock(LOCAL/'session'):
        if args.shadow: supervise('shadow',2)
        if args.pilot: supervise('pilot',2)
        if args.run:
            authorization=read(LOCAL/'restart-authorization.json') if (LOCAL/'restart-authorization.json').exists() else {}
            if authorization.get('authorized') is not True:raise ValueError('Independent restart requires explicit user approval')
            ledger=read(LOCAL/'operations.json')
            pilot=next(s for s in ledger['sessions'] if s['task']=='pilot' and s['ack']==1 and not s.get('revision'))
            scope_path=LOCAL/'comparison-scope.json'
            if not scope_path.exists():
                pilot_seconds=sum(s['seconds'] for s in ledger['sessions'] if s['task']=='pilot' and not s.get('revision'))
                rate=600/pilot_seconds; remaining=3600-ledger['seconds']-120
                count=next((n for n in (8,4,2) if 300*n/(rate*1.5)<remaining),None)
                if count is None: raise ValueError('No balanced scope fits remaining 60-minute budget')
                scope={'start':1545000,'count':count,'plan_identity':content_hash(plan),
                    'basis':'pilot throughput only, conservative 1.5x from 2 to 4 workers; no win-rate inspection',
                    'estimated_seconds':300*count/(rate*1.5)}
                write_json(scope_path,scope)
            reason=supervise('comparison',4)
            if reason=='cooling_boundary':
                print('COOLING 600 seconds, no compute workers',flush=True)
                for _ in range(600):
                    if (LOCAL/'STOP').exists(): return
                    time.sleep(1)
                supervise('comparison',4)


if __name__=='__main__':
    mp.freeze_support(); main()
