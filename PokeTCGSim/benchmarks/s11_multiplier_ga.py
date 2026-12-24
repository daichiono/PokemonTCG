"""S11-I2 nine-multiplier GA; immutable H/S9 and bounded Windows execution."""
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
from s11_multiplier_metrics import CauseMeter
from poketcgsim.agents.multiplier_ga.operators import BOUNDS, SEED, child, genes
from poketcgsim.agents.multiplier_ga.pipeline import run as run_pipeline
from poketcgsim.agents.optimize import OptimizationPaused
from poketcgsim.agents.ablation.policy import load
from s11_ablation_analysis import load_records, summarize
from s11_extended_ga import Meter

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT/'benchmarks'
LOCAL = ROOT/'data/training_runs/s11-i2-multiplier-ga'
PLAN = BENCH/'s11-i2-ga-plan.json'
DECKS = ('water', 'slowking', 'lucario', 'rayquaza', 'dragapult')
PAIRS = tuple(combinations_with_replacement(DECKS, 2))
BASE = 's9-8ba8620b63aa239f'
OPPONENTS = ('s6-heuristic-1', 's6-heuristic-2', BASE)
SPLITS = {**{f'g{g}-train': (914000+g*4, 4) for g in range(3)},
          **{f'g{g}-validation': (924000+g*8, 8) for g in range(3)}, 'final': (934000, 24)}
_prepared = None


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def snapshot():
    return load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')


def prepare():
    pool=read(BENCH/'s11-i2-initial-population.json')
    labels=['focus-real_followup-25','zero','full','global-50','only-copy_route']
    initial=[]; individuals={}
    for label in labels:
        d=pool['profiles'][label]
        version=register(d['settings'])
        assert version==d['version']
        initial.append(version)
        individuals[version]={'version':version,'origin':'I1 screen/compare archive','label':label,'genes':genes(version)}
    extra=child([initial[0]],-1,0,set(initial),force_mutation=True)
    initial.append(extra['version']); individuals[extra['version']]=extra
    paths=[Path(__file__),Path(__file__).with_name('s11_multiplier_metrics.py'),
        Path(__file__).with_name('s11_ablation_analysis.py'),Path(__file__).with_name('s11_ablation_metrics.py'),
        ROOT/'src/poketcgsim/agents/training/pipeline.py',
        *sorted((ROOT/'src/poketcgsim/agents/multiplier_ga').glob('*.py'))]
    plan={'schema':'s11-i2-multiplier-ga-1','initial_population':initial,'initial_individuals':individuals,
        'start':initial[0],'controls':{'zero':initial[1],'full':initial[2]},
        'generations':3,'offspring':6,'population_size':6,'elites':2,
        'optimizer_seed':SEED,'bounds':BOUNDS,'grid':25,'crossover_rate':75,
        'crossover':'mixed uniform / H A-B-C blocks alternating; tournament size 2; mutation 1-3 genes +/-25/50',
        'selection':'training ranks; elite 2 plus validated anchor; normalized distance >=0.05 else farthest fallback',
        'validation':'unchanged training.pipeline.accepted; complete, positive, seed CI lower >0, no >10pt deck/opponent regression',
        'sources':{str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for p in paths},
        'splits':SPLITS,'pairs':PAIRS,'opponents':OPPONENTS,'snapshot_hash':snapshot().content_hash,
        'h_versions':[version_for(b) for b in ('s6-heuristic-2',BASE)],
        'fixed_base':load(initial[0])['base'],
        'planned_games':{'training':25920,'validation_max':8640,'independent_max':17280,'maximum_total':51840},
        'final_roles':['zero','full','start','trained'], 'deduplication':'same version and split only; immutable aliases',
        'resource':{'seconds':5400,'workers_max':4,'pilot_workers':2,'memory_mib':4096,'priority':'Below Normal',
            'cooling_after_active_seconds':3000,'cooling_seconds':600,'temperature':'unavailable'},
        's12_reservation':[1014000,1015000],'formal_adoption':False,'i3_started':False}
    if PLAN.exists():
        prior=read(PLAN); prior.pop('prior_db_seed_audit',None)
        if content_hash(prior)!=content_hash(plan): raise ValueError('Frozen I2 plan/source changed')
        return read(PLAN)
    reserved=[(a,a+n) for a,n in SPLITS.values()]+[(1014000,1015000)]
    audited=0
    for p in (ROOT/'data').rglob('*.sqlite3'):
        if LOCAL in p.parents: continue
        with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            try:
                row=db.execute("select value from meta where key='identity'").fetchone()
                raw=json.loads(row[0])['config'] if row else None
            except (sqlite3.Error,KeyError): continue
        if raw and 'seed' in raw:
            a=raw['seed']; b=a+(raw['total']+2*len(raw['pairs'])-1)//(2*len(raw['pairs']))
            if any(max(a,x)<min(b,y) for x,y in reserved): raise ValueError(f'Used seed overlap: {p}')
            audited+=1
    plan['prior_db_seed_audit']=audited
    write_json(PLAN,plan)
    return read(PLAN)


def initialize(snap):
    global _prepared
    _prepared = PreparedDecks(snap, DECKS)


def play(task):
    index, decks, versions, seed, first, side = task
    meter = CauseMeter(side, decks[side], seed+1000003)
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


def coordinator(task,workers,gate,stop,ack):
    gate.wait()
    try:
        plan=prepare(); snap=snapshot()
        def collect(key):
            phase,label=key.split('/')
            return load_records(LOCAL/phase,label,OPPONENTS)
        with ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=initialize,initargs=(snap,)) as pool:
            def measure(phase,label,version):
                write_json(LOCAL/'progress.json',{'phase':phase,'label':label,'version':version})
                if not evaluate(pool,snap,label,{'version':version},phase,OPPONENTS,stop):
                    raise OptimizationPaused()
                summary=summarize(collect(phase+'/'+label))
                if summary['incomplete']: raise ValueError('Incomplete/error evaluation; no selection')
                return summary
            state=run_pipeline(plan,LOCAL,measure,collect,stop.is_set,pilot=task=='pilot')
        ack.value=1 if state['status'] in ('pilot_complete','finished') else 2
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
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--pilot',action='store_true')
    parser.add_argument('--run',action='store_true')
    args=parser.parse_args()
    plan=prepare()
    if args.prepare: print(json.dumps(plan['planned_games']),flush=True)
    LOCAL.mkdir(parents=True,exist_ok=True)
    with run_lock(LOCAL/'session'):
        if args.pilot: supervise('pilot',2)
        if args.run:
            ledger=read(LOCAL/'operations.json')
            pilot=next(s for s in ledger['sessions'] if s['task']=='pilot' and s['ack']==1)
            rate=720/pilot['seconds']
            estimate=(plan['planned_games']['maximum_total']-720)/max(rate*1.5,.01)
            if estimate>5400-ledger['seconds']-120:
                raise ValueError(f'Estimated {estimate:.0f}s exceeds remaining budget; do not extend or inspect heldout')
            write_json(LOCAL/'worker-decision.json',{'workers':4,'pilot_games_per_second':rate,
                'estimated_seconds':estimate,'basis':'2-worker throughput, conservative 1.5x at 4; no win-rate selection'})
            reason=supervise('run',4)
            if reason=='cooling_boundary':
                print('COOLING 600 seconds, no compute workers',flush=True)
                for _ in range(600):
                    if (LOCAL/'STOP').exists(): return
                    time.sleep(1)
                supervise('run',4)


if __name__=='__main__':
    mp.freeze_support()
    main()
