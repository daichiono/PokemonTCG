"""Frozen J4 study: bounded Windows Job, incremental SQLite and fixed seeds."""
import argparse,ctypes,json,multiprocessing as mp,time,sqlite3
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from contextlib import closing
from dataclasses import asdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from collections import Counter
from poketcgsim.agents.integrated.config import IntegratedConfig,register,load
from poketcgsim.agents.training.resources import Job
from poketcgsim.agents.optimize import write_json
from poketcgsim.simulation.batch import BatchConfig,BatchStore,identity,run_lock
from poketcgsim.simulation.headless import PreparedDecks,run_headless
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS,load_snapshot,content_hash
from s11_extended_ga import Meter

ROOT=Path(__file__).resolve().parents[1];BENCH=ROOT/'benchmarks';LOCAL=ROOT/'data/batch_runs/s11-j4-integrated'
PLAN=BENCH/'s11-j4-plan.json';DECKS=('water','slowking','lucario','rayquaza','dragapult');PAIRS=tuple(combinations(DECKS,2))
INHERITED=3159.11;VALIDATION=350;NEW_CAP=80
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def snapshot():return load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')

def prepare():
    if PLAN.exists():
        plan=read(PLAN)
        for name,digest in plan['sources'].items():
            if sha256((ROOT/name).read_bytes()).hexdigest()!=digest:raise ValueError('Frozen source changed: '+name)
        if snapshot().content_hash!=plan['snapshot_hash']:raise ValueError('Frozen snapshot changed')
        for role in ('I','S'):
            if asdict(load(plan['versions'][role]))!=plan['configs'][role]:raise ValueError('Frozen profile changed')
        return plan
    configs={'I':IntegratedConfig(),'S':IntegratedConfig(shadow=True)}
    sources=[*sorted((ROOT/'src/poketcgsim/agents/integrated').glob('*.py')),Path(__file__),
        ROOT/'src/poketcgsim/agents/versions.py',ROOT/'src/poketcgsim/simulation/headless.py',ROOT/'src/poketcgsim/simulation/batch.py']
    audited=0
    for path in (ROOT/'data').rglob('*.sqlite3'):
        if LOCAL in path.parents:continue
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            try:
                row=db.execute("SELECT value FROM meta WHERE key='identity'").fetchone();cfg=json.loads(row[0])['config'] if row else None
            except (sqlite3.Error,KeyError):continue
        if cfg:
            start=cfg['seed'];end=start+(cfg['total']+2*len(cfg['pairs'])-1)//(2*len(cfg['pairs']))
            if any(max(start,a)<min(end,b) for a,b in ((2544200,2544210),(2644000,2644001),(2744000,2744002))):raise ValueError('Seed overlap: '+str(path))
            audited+=1
    plan={'schema':'s11-j4-study-1','versions':{'A':'s6-heuristic-2','P':'s11jc-5e38542aa9f6edd0',**{k:register(c) for k,c in configs.items()}},
        'configs':{k:asdict(c) for k,c in configs.items()},'snapshot_hash':snapshot().content_hash,
        'sources':{p.relative_to(ROOT).as_posix():sha256(p.read_bytes()).hexdigest() for p in sources},
        'pairs':PAIRS,'seed_audited_DBs':audited,'pilot_seed':2644000,'independent_start':2744000,'maximum_independent_seeds':2,
        'resource':{'inherited_seconds':INHERITED,'validation_reserved_seconds':VALIDATION,'new_matches_cap_seconds':NEW_CAP,
            'overall_seconds':3600,'workers_max':4,'pilot_workers':2,'job_memory_mib':4096,'priority':'Below Normal','temperature_c':None},
        'selection':'no tuning; 1 or 2 independent seeds fixed from pilot timing only; no guaranteed wins','formal_adoption':False}
    write_json(PLAN,plan);return read(PLAN)

def initialize(snap):
    global _prepared
    _prepared=PreparedDecks(snap,DECKS)

def play(task):
    index,decks,seed,first,versions=task;counts=Counter();reasons=Counter();efficiency=Counter();timings=[[],[]];max_nodes=0;integration=Counter();integration_reasons=Counter();proposal_modes=Counter()
    def inspect(before,decision,obs,after,events):
        nonlocal max_nodes
        side=obs['player'];timings[side].append(obs['_headless_decision_ms'])
        if hasattr(decision,'selective'):
            r=decision.selective;counts['decisions']+=1
            for key in ('triggered','nodes','approved','overridden','alternative_found','uncertain_routes'):counts[key]+=r[key]
            max_nodes=max(max_nodes,r['nodes']);reasons[r['reason']]+=1
        if hasattr(decision,'efficiency'):
            efficiency.update({k:v for k,v in decision.efficiency.items() if k!='baseline_seconds'})
        if hasattr(decision,'integration'):
            r=decision.integration
            for k in ('triggered','approved','overridden','new_nodes','proposal_nodes','paired_conditions'):integration[k]+=r[k]
            integration['decisions']+=1;integration_reasons[r['reason']]+=1
            if r['proposal']:proposal_modes[r['proposal']['mode']]+=1
            max_nodes=max(max_nodes,r['parent_nodes']+r['new_nodes'])
    result=run_headless(_prepared,decks,versions,seed,first,on_decision=inspect,timeout_seconds=90)
    return {'id':index,**result,'selective_counts':dict(counts),'selective_reasons':dict(reasons),'efficiency_counts':dict(efficiency),'decision_ms':timings,'max_nodes':max_nodes,'integration_counts':dict(integration),'integration_reasons':dict(integration_reasons),'proposal_modes':dict(proposal_modes)}

def batches(stage,plan):
    if stage=='pilot':
        for role in ('I','S'):
            cfg=BatchConfig(2,(('lucario','rayquaza'),),(plan['versions'][role],plan['versions']['A']),plan['pilot_seed'])
            yield role,cfg
    else:
        scope=read(LOCAL/'independent-scope.json')
        if scope['plan_hash']!=content_hash(plan):raise ValueError('Independent scope changed')
        for role in ('P','I'):
            for side in (0,1):
                versions=(plan['versions'][role],plan['versions']['A']) if side==0 else (plan['versions']['A'],plan['versions'][role])
                yield role+str(side),BatchConfig(20*scope['seeds'],PAIRS,versions,plan['independent_start'])

def coordinator(stage,workers,gate,stop,ack):
    gate.wait()
    try:
        plan=prepare();snap=snapshot();folder=LOCAL/stage;folder.mkdir(parents=True,exist_ok=True)
        with ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=initialize,initargs=(snap,)) as pool:
            for name,cfg in batches(stage,plan):
                if stop.is_set():break
                path=folder/(name+'.sqlite3')
                with run_lock(path):
                    store=BatchStore(path,identity(snap,cfg),cfg)
                    try:
                        done={r[0] for r in store.db.execute('SELECT id FROM results')};todo=iter(i for i in range(cfg.total) if i not in done);pending={};started=time.monotonic()
                        while not stop.is_set():
                            while len(pending)<workers:
                                index=next(todo,None)
                                if index is None:break
                                pending[pool.submit(play,(*cfg.job(index),cfg.versions))]=index
                            if not pending:break
                            ready,_=wait(pending,timeout=.25,return_when=FIRST_COMPLETED)
                            for future in ready:
                                index=pending.pop(future);report=future.result();store.record([report],time.monotonic()-started)
                                if not report['completed']:raise ValueError('Incomplete or abnormal game; preserve and stop')
                                if report['max_nodes']>384:raise ValueError('Combined node budget exceeded')
                                write_json(LOCAL/'progress.json',{'stage':stage,'batch':name,'completed':store.db.execute('SELECT count(*) FROM results').fetchone()[0],'total':cfg.total})
                        complete=store.db.execute('SELECT count(*) FROM results').fetchone()[0]==cfg.total
                        store.set('status','finished' if complete else 'paused');store.db.commit()
                    finally:store.close()
        ack.value=1 if not stop.is_set() else 2
    except BaseException as exc:
        import traceback
        write_json(LOCAL/'last-error.json',{'error':str(exc),'traceback':traceback.format_exc()});ack.value=-1

def supervise(stage,workers):
    LOCAL.mkdir(parents=True,exist_ok=True);plan=prepare();ledger_path=LOCAL/'operations.json'
    ledger=read(ledger_path) if ledger_path.exists() else {'seconds':0,'active':False,'sessions':[]}
    if ledger['active']:ledger['seconds']+=10
    remaining=min(NEW_CAP-ledger['seconds'],3600-INHERITED-VALIDATION-ledger['seconds'])
    if remaining<30:raise ValueError('Budget exhausted')
    if stage=='pilot' and workers!=2:raise ValueError('Pilot uses exactly 2 workers')
    ctx=mp.get_context('spawn');gate,stop,ack=ctx.Event(),ctx.Event(),ctx.Value('i',0);job=Job(4096)
    job.info.Basic.Flags|=0x20;job.info.Basic.Priority=0x4000
    if not job.api.SetInformationJobObject(job.handle,9,ctypes.byref(job.info),ctypes.sizeof(job.info)):raise ctypes.WinError(ctypes.get_last_error())
    process=ctx.Process(target=coordinator,args=(stage,workers,gate,stop,ack));meter=Meter();start=time.monotonic();prior=ledger['seconds'];sampled=0;reason=None
    ledger['active']=True;write_json(ledger_path,ledger)
    try:
        process.start();job.assign(process);gate.set()
        while process.is_alive():
            elapsed=time.monotonic()-start
            if elapsed-sampled>=10:
                sample=meter.sample(job);sample.update(stage=stage,elapsed=elapsed)
                with (LOCAL/'telemetry.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(sample)+'\n')
                print(json.dumps({'elapsed':round(elapsed),'cpu':sample['cpu_total_percent'],'job_peak_mib':sample['job_peak_commit_mib'],**(read(LOCAL/'progress.json') if (LOCAL/'progress.json').exists() else {})}),flush=True)
                ledger['seconds']=prior+elapsed;write_json(ledger_path,ledger);sampled=elapsed
                if sample['system_available_mib']<1024:reason='low_memory';break
            if elapsed>=remaining-10:reason='budget';break
            if (LOCAL/'STOP').exists():reason='manual_stop';break
            time.sleep(.1)
        if reason:stop.set();process.join(timeout=2)
        if process.is_alive():job.terminate()
        process.join(timeout=2)
    finally:
        job.close()
        if process.pid:process.join(timeout=2)
        ledger.update(seconds=prior+time.monotonic()-start,active=False)
        ledger['sessions'].append({'stage':stage,'workers':workers,'seconds':time.monotonic()-start,'ack':ack.value,'stop':reason});write_json(ledger_path,ledger)
    if ack.value==-1:raise ValueError(read(LOCAL/'last-error.json'))
    if ack.value!=1:raise ValueError('Paused; results and pending IDs preserved')
    print('FINISHED',stage,round(ledger['seconds'],2),flush=True)

def freeze_scope():
    plan=prepare();path=LOCAL/'independent-scope.json'
    if path.exists():return read(path)
    if (LOCAL/'comparison').exists():raise ValueError('Independent evaluation already started')
    reports=[]
    for dbpath in (LOCAL/'pilot').glob('*.sqlite3'):
        with closing(sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro',uri=True)) as db:reports.extend(json.loads(r[0]) for r in db.execute('SELECT report FROM results'))
    if len(reports)!=4 or not all(r['completed'] for r in reports):raise ValueError('Pilot incomplete')
    # Deliberately inspect only wall times, never winners or scores.
    seconds=read(LOCAL/'operations.json')['seconds'];available=NEW_CAP-seconds-15
    predicted_per_seed=max(r['seconds'] for r in reports)*80/4
    seeds=2 if predicted_per_seed*2<available*.65 else 1
    if predicted_per_seed>available*.8:raise ValueError('Pilot too slow for one fixed independent seed')
    scope={'plan_hash':content_hash(plan),'seeds':seeds,'start':2744000,'timing_only_prediction_per_seed':predicted_per_seed,'frozen_before_independent':True}
    write_json(path,scope);print(json.dumps(scope));return scope

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--prepare',action='store_true');parser.add_argument('--freeze-scope',action='store_true');parser.add_argument('--run',choices=('pilot','comparison'));parser.add_argument('--workers',type=int,default=4);args=parser.parse_args()
    if not 1<=args.workers<=4:parser.error('workers 1..4')
    if args.prepare:print(json.dumps(prepare(),ensure_ascii=False,indent=2))
    if args.freeze_scope:freeze_scope()
    if args.run:supervise(args.run,args.workers)
if __name__=='__main__':main()
