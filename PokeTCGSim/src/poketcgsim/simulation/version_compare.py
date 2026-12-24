"""S13-A version comparison. Existing AI, Headless, rules and Batch stay intact."""
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from contextlib import closing
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from hashlib import sha256
import ctypes
import json
import multiprocessing as mp
from pathlib import Path
import sqlite3
import time

from poketcgsim.agents.versions import CURRENT, is_supported
from poketcgsim.agents.training.resources import Job
from poketcgsim.simulation.batch import BatchConfig, identity, run_lock
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.storage.recipe_catalog import RecipeCatalog, require
from poketcgsim.storage.official_decks import load_reference
from poketcgsim.storage.snapshot import content_hash
from poketcgsim.storage.checkpoint import write_json
from poketcgsim.simulation.comparison_tactics import TacticalObserver, ObservedPair, public_tactics

SCHEMA='s13-version-comparison-1'
ROOT=Path(__file__).resolve().parents[4]


@dataclass(frozen=True)
class ComparisonConfig:
    before: str
    after: str
    ais: tuple[str,...]
    opponents: tuple[tuple[str,str],...]
    seed: int=42
    seed_count: int=2
    workers: int=2
    first: str='both'
    placements: str='both'
    step_limit: int=1000
    timeout_seconds: float=90.
    max_seconds: float=600.
    memory_mib: int=4096
    strategy: str='deck'

    def validate(self,catalog):
        require(self.before!=self.after,'異なる2つの保存版を選択してください')
        before,after=catalog.version(self.before),catalog.version(self.after)
        require(before.deck_id==after.deck_id,'同じデッキに属する2版を選択してください')
        require(1<=len(self.ais)<=4 and len(set(self.ais))==len(self.ais),'比較AIが重複または未指定です')
        require(1<=len(self.opponents)<=20 and len(set(self.opponents))==len(self.opponents),'相手条件が重複または未指定です')
        require(all(len(o)==2 for o in self.opponents),'相手条件が不正です')
        require(all(is_supported(v) for v in (*self.ais,*(o[1] for o in self.opponents))),'指定AIの設定または元ソースが一致しません')
        for key in (self.before,self.after,*(o[0] for o in self.opponents)):
            support=catalog.support(key)
            require(support['supported'],f"{key}: {support['reason']}")
        require(type(self.seed_count) is int and 1<=self.seed_count<=10000,'seed数は1〜10000です')
        require(type(self.seed) is int and abs(self.seed)+self.seed_count<2**53,'seedが不正です')
        require(type(self.workers) is int and 1<=self.workers<=4,'workerは1〜4です')
        require(self.first in ('both','first','second') and self.placements in ('both','p1','p2'),'先後またはAI配置が不正です')
        require(type(self.step_limit) is int and 1<=self.step_limit<=1000,'step上限は1〜1000です')
        require(type(self.timeout_seconds) in (int,float) and 0<self.timeout_seconds<=3600,'1戦の時間上限が不正です')
        require(type(self.max_seconds) in (int,float) and 5<=self.max_seconds<=7200,'比較全体の時間上限は5〜7200秒です')
        require(type(self.memory_mib) is int and 128<=self.memory_mib<=4096,'メモリ上限は128〜4096MiBです')
        require(self.strategy in ('deck','common','random'),'戦術が不正です')
        logical=2*len(self.ais)*len(self.opponents)*self.seed_count*(2 if self.first=='both' else 1)*(2 if self.placements=='both' else 1)
        require(logical<=200000,'条件数が200000視点を超えます。seed数や相手を減らしてください')
        return self


def config_from(raw):
    try:return ComparisonConfig(**{**raw,'ais':tuple(raw['ais']),'opponents':tuple(tuple(o) for o in raw['opponents'])})
    except (KeyError,TypeError) as exc:raise ValueError('比較設定が不正です') from exc


def make_jobs(config,catalog):
    jobs={}
    sides=(0,1) if config.placements=='both' else (0,) if config.placements=='p1' else (1,)
    for seed in range(config.seed,config.seed+config.seed_count):
        for focal in (config.before,config.after):
            for ai in config.ais:
                for opponent,opponent_ai in config.opponents:
                    for side in sides:
                        firsts=(0,1) if config.first=='both' else (side,) if config.first=='first' else (1-side,)
                        recipes=(focal,opponent) if side==0 else (opponent,focal)
                        ais=(ai,opponent_ai) if side==0 else (opponent_ai,ai)
                        for first in firsts:
                            key=(recipes,ais,seed,first)
                            job=jobs.setdefault(key,{'id':len(jobs),'recipes':recipes,'ais':ais,'seed':seed,'first':first,
                                'families':tuple(catalog.family(v) for v in recipes),'views':[]})
                            job['views'].append({'focal':focal,'ai':ai,'opponent_recipe':opponent,'opponent_ai':opponent_ai,'side':side})
    return list(jobs.values())


def fingerprints(catalog,config,jobs):
    sources={};profiles={};engine=None
    for pair in sorted({tuple(j['ais']) for j in jobs}):
        cfg=BatchConfig(2,((config.before,config.after),),pair,config.seed)
        doc=identity(catalog.snapshot(),cfg)
        sources.update(doc['sources']);profiles.update(doc.get('candidate_profiles',{}))
        engine={k:doc[k] for k in ('engine_version','card_effect_revision')}
    package=Path(__file__).parents[1]
    files=[Path(__file__),*(package/name for name in ('storage/recipe_catalog.py','storage/checkpoint.py','agents/training/resources.py',
           'storage/snapshot.py','storage/official_decks.py','simulation/official_match.py','simulation/batch.py','simulation/comparison_tactics.py'))]
    files += [p for folder in ('rules','effects','domain') for p in sorted((package/folder).rglob('*.py'))]
    return {'AI_sources':sources,'AI_profiles':profiles,**engine,
            'executor_sources':{str(p.relative_to(ROOT)).replace('\\','/'):sha256(p.read_bytes()).hexdigest() for p in files},
            'references':{v:content_hash(load_reference(catalog.version(v))) for v in catalog.versions}}


def make_manifest(catalog,config):
    config.validate(catalog)
    selected=catalog.selected((config.before,config.after,*(o[0] for o in config.opponents)))
    jobs=make_jobs(config,selected)
    frozen={'schema':SCHEMA,'config':asdict(config),'catalog':selected.document(),'jobs':jobs,
            'fingerprints':fingerprints(selected,config,jobs),
            'resources':{'priority':'Below Normal','worker_limit':4,'continuous_seconds':3000,'cooldown_seconds':600,'crash_uncertainty_seconds':10},
            'notices':['Simulation結果は実カード対戦と別集計です。',
                       '対応seedでも手札・山札順・判断経路の一致は保証されません。',
                       '既存AIの新カード専用評価は追加せず、構築採否はユーザーが判断します。',
                       '差・区間・戦術指標は「保存結果を分析」で確認できます。Dashboard統合はS13-Cの対象です。']}
    # JSON-normalize tuples before storing or comparing the frozen envelope.
    frozen=json.loads(json.dumps(frozen,ensure_ascii=False,allow_nan=False))
    return {'schema':SCHEMA,'frozen':frozen,'content_hash':content_hash(frozen)}


def connect(path,write=False):
    require(Path(path).is_file(),'比較ファイルがありません')
    db=sqlite3.connect(Path(path).resolve().as_uri()+('?mode=rw' if write else '?mode=ro'),uri=True,timeout=1)
    try:
        row=db.execute("SELECT value FROM comparison_meta WHERE key='manifest'").fetchone()
        require(row is not None,'S13比較ファイルではありません')
        manifest=json.loads(row[0])
        require(manifest.get('schema')==SCHEMA and manifest.get('content_hash')==content_hash(manifest.get('frozen')),'比較manifestの版/指紋が一致しません')
        return db,manifest
    except (sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        db.close();raise ValueError('S13比較ファイルの形式/指紋が不正です') from exc


def get(db,key,default=None):
    row=db.execute('SELECT value FROM comparison_meta WHERE key=?',(key,)).fetchone()
    return json.loads(row[0]) if row else default


def put(db,key,value):
    db.execute('INSERT INTO comparison_meta VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,json.dumps(value,ensure_ascii=False,allow_nan=False)))


def create_comparison(path,catalog,config):
    manifest=make_manifest(catalog,config);path=Path(path)
    require(not path.exists(),'既存ファイルは上書きしません。別の保存先を指定してください')
    path.parent.mkdir(parents=True,exist_ok=True)
    # Exclusive creation keeps an existing Batch/SQLite file untouched.
    with path.open('xb'):pass
    with closing(sqlite3.connect(path)) as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE comparison_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        db.execute('CREATE TABLE comparison_results(record_order INTEGER PRIMARY KEY AUTOINCREMENT,id INTEGER NOT NULL UNIQUE,report TEXT NOT NULL)')
        put(db,'manifest',manifest);put(db,'status','ready');put(db,'elapsed',0.)
        put(db,'created_at',datetime.now(timezone.utc).isoformat());db.commit()
    return comparison_status(path)


def validate_current(manifest):
    frozen=manifest['frozen'];catalog=RecipeCatalog.from_document(frozen['catalog']);config=config_from(frozen['config'])
    current=make_manifest(catalog,config)
    require(current==manifest,'保存条件・公式参照・AI・実行ソースが一致しません。旧結果は読取のみ可能です')
    return catalog,config


class StatusTracker:
    """Incremental progress; never reparses all results on every heartbeat."""
    def __init__(self,manifest):
        self.manifest=manifest;self.jobs=manifest['frozen']['jobs'];self.sequence=0;self.seen=set()
        self.completed=0;self.draws=0;self.reasons={k:0 for k in ('error','timeout','step_limit')};self.groups={}
        for index,job in enumerate(self.jobs):
            require(job['id']==index,'凍結対戦IDが不正です')
            for view in job['views']:
                k=view['focal']+' / '+view['ai']
                g=self.groups.setdefault(k,{'recipe':view['focal'],'ai':view['ai'],'planned':0,'pending':0,'wins':0,'losses':0,'draws':0,'incomplete':0})
                g['planned']+=1;g['pending']+=1

    def update(self,db):
        for seq,index,raw in db.execute('SELECT record_order,id,report FROM comparison_results WHERE record_order>? ORDER BY record_order',(self.sequence,)):
            require(type(index) is int and 0<=index<len(self.jobs) and index not in self.seen,'保存対戦IDが不正です')
            r=json.loads(raw);job=self.jobs[index];validate_report(job,r)
            self.seen.add(index);self.sequence=seq
            if r['completed']:
                self.completed+=1;self.draws+=r['winner'] is None
            else:self.reasons[r['reason']]+=1
            for view in job['views']:
                g=self.groups[view['focal']+' / '+view['ai']];g['pending']-=1
                if not r['completed']:g['incomplete']+=1
                elif r['winner'] is None:g['draws']+=1
                elif r['winner']==view['side']:g['wins']+=1
                else:g['losses']+=1

    def summary(self,db):
        from copy import deepcopy
        return {'schema':SCHEMA,'manifest':self.manifest,'status':get(db,'status'),'physical_planned':len(self.jobs),
                'physical_recorded':len(self.seen),'physical_pending':len(self.jobs)-len(self.seen),'physical_completed':self.completed,
                'physical_draws':self.draws,'incomplete_reasons':dict(self.reasons),
                'logical_views':sum(g['planned'] for g in self.groups.values()),'groups':deepcopy(self.groups),
                'elapsed_seconds':get(db,'elapsed',0.),'stop_reason':get(db,'stop_reason'),'warning':get(db,'warning'),
                'active':get(db,'active',False),'cooldown_until':get(db,'cooldown_until')}


def comparison_status(path):
    db,manifest=connect(path)
    with closing(db):
        db.execute('BEGIN');tracker=StatusTracker(manifest);tracker.update(db)
        return tracker.summary(db)


def validate_report(job,r):
    require(r.get('id')==job['id'] and r.get('recipe_versions')==list(job['recipes']) and r.get('decks')==list(job['families'])
            and r.get('versions')==list(job['ais']) and r.get('seed')==job['seed'] and r.get('first')==job['first']
            and r.get('ai_seed')==job['seed']+1000003,'保存結果と凍結対戦条件が一致しません')
    require(type(r.get('completed')) is bool and (r.get('winner') is None or type(r.get('winner')) is int and r['winner'] in (0,1)),'勝敗形式が不正です')
    require((r['completed'] and r.get('error') is None) or (not r['completed'] and r['winner'] is None and r.get('reason') in ('error','timeout','step_limit')),'未完了を勝敗へ変換できません')


class RecipePair:
    def __init__(self,prepared,job):self.prepared,self.job=prepared,job
    def start(self,decks,seed,first):
        require(tuple(decks)==tuple(self.job['families']),'版とAI系統の対応が不正です')
        return self.prepared.start(tuple(self.job['recipes']),seed,first)


def initialize(document,config):
    global _prepared,_config
    catalog=RecipeCatalog.from_document(document);_prepared=PreparedDecks(catalog.snapshot(),tuple(catalog.versions));_config=config


def execute(job):
    observer=TacticalObserver()
    try:
        report=run_headless(ObservedPair(RecipePair(_prepared,job),observer),tuple(job['families']),tuple(job['ais']),job['seed'],job['first'],
                            strategy=_config['strategy'],step_limit=_config['step_limit'],timeout_seconds=_config['timeout_seconds'],on_decision=observer)
    except Exception as exc:
        report={'decks':job['families'],'versions':job['ais'],'seed':job['seed'],'ai_seed':job['seed']+1000003,'first':job['first'],
                'completed':False,'winner':None,'reason':'error','error':str(exc),'state_hash':None,'steps':0,'turns':0}
    return json.loads(json.dumps({'id':job['id'],**report,'recipe_versions':job['recipes'],'tactical':observer.data}))


def coordinator(path,gate,stop,limit,ack):
    gate.wait();db=None
    try:
        db,manifest=connect(path,True);frozen=manifest['frozen'];jobs=frozen['jobs'];cfg=frozen['config']
        done={i for i, in db.execute('SELECT id FROM comparison_results')}
        todo=iter(j for j in jobs if j['id'] not in done);submitted=0;reason=None
        with ProcessPoolExecutor(max_workers=cfg['workers'],mp_context=mp.get_context('spawn'),initializer=initialize,
                                 initargs=(frozen['catalog'],cfg)) as pool:
            pending={}
            while True:
                while not stop.is_set() and len(pending)<cfg['workers'] and (limit is None or submitted<limit):
                    job=next(todo,None)
                    if job is None:break
                    pending[pool.submit(execute,job)]=job;submitted+=1
                if not pending:break
                ready,_=wait(pending,timeout=.1,return_when=FIRST_COMPLETED)
                for future in ready:
                    job=pending.pop(future);report=future.result();validate_report(job,report)
                    with db:db.execute('INSERT INTO comparison_results(id,report) VALUES (?,?)',(job['id'],json.dumps(report,ensure_ascii=False,allow_nan=False)))
                    try:write_json(str(path)+'.progress.json',{'recorded':db.execute('SELECT count(*) FROM comparison_results').fetchone()[0],'planned':len(jobs),'manifest_hash':manifest['content_hash']})
                    except OSError as exc:
                        with db:put(db,'warning','進捗表示を更新できません。SQLite保存済み結果は保持されています。');put(db,'stop_reason','progress_io')
                        stop.set();reason='progress_io'
                    if report['reason']=='error':stop.set();reason='game_error'
        with db:
            if reason:put(db,'stop_reason',reason)
        ack.value=1
    except BaseException as exc:
        if db is not None:
            with db:put(db,'warning',str(exc));put(db,'stop_reason','worker_error')
        ack.value=-1
    finally:
        if db is not None:db.close()


def run_comparison(path,*,stop_requested=None,progress=None,invocation_limit=None):
    require(invocation_limit is None or type(invocation_limit) is int and invocation_limit>=1,'今回の実行上限が不正です')
    path=Path(path)
    with run_lock(path):
        db,manifest=connect(path,True)
        with closing(db):
            _,config=validate_current(manifest)
            cooldown=get(db,'cooldown_until',0.)
            require(not cooldown or time.time()>=cooldown,'連続実行後の冷却中です。10分休憩後に再開してください')
            prior=get(db,'elapsed',0.)
            if get(db,'active',False):prior+=10. # OS job closes with the supervisor; charge a conservative heartbeat gap.
            count=db.execute('SELECT count(*) FROM comparison_results').fetchone()[0]
            require(count<len(manifest['frozen']['jobs']),'全条件は記録済みです。結果を閲覧してください')
            budget_remaining=config.max_seconds-prior
            require(budget_remaining>=4,'比較全体の計算時間上限に到達しました。保存結果は閲覧できます')
            remaining=min(budget_remaining,3000.)
            job=Job(config.memory_mib)
            job.info.Basic.Flags|=0x20;job.info.Basic.Priority=0x4000
            if not job.api.SetInformationJobObject(job.handle,9,ctypes.byref(job.info),ctypes.sizeof(job.info)):
                job.close();raise ctypes.WinError(ctypes.get_last_error())
            ctx=mp.get_context('spawn');gate,stop,ack=ctx.Event(),ctx.Event(),ctx.Value('i',0)
            child=ctx.Process(target=coordinator,args=(str(path),gate,stop,invocation_limit,ack))
            tracker=StatusTracker(manifest);tracker.update(db)
            started=time.monotonic();sampled=0.;reason=None;stopping=None
            with db:put(db,'active',True);put(db,'status','running');put(db,'stop_reason',None);put(db,'warning',None)
            try:
                child.start();job.assign(child);gate.set()
                while child.is_alive():
                    elapsed=time.monotonic()-started
                    if reason is None and elapsed>=remaining-3:
                        reason='cooling' if budget_remaining>3000 else 'budget';stopping=time.monotonic();stop.set()
                    if reason is None and stop_requested and stop_requested():reason='user';stopping=time.monotonic();stop.set()
                    if stop.is_set() and stopping is None:stopping=time.monotonic()
                    if stopping is not None and time.monotonic()-stopping>=2:job.terminate();break
                    if elapsed-sampled>=.5:
                        with db:put(db,'elapsed',prior+elapsed)
                        if progress:
                            tracker.update(db);progress(tracker.summary(db))
                        sampled=elapsed
                    time.sleep(.05)
                child.join(timeout=.3)
            except KeyboardInterrupt:
                reason='user';stop.set();job.terminate()
            finally:
                job.close()
                if child.pid:child.join(timeout=.3)
                elapsed=prior+time.monotonic()-started
                count=db.execute('SELECT count(*) FROM comparison_results').fetchone()[0]
                if reason is None:reason=get(db,'stop_reason')
                if ack.value!=1 and reason is None:reason='worker_error'
                incomplete=db.execute("SELECT count(*) FROM comparison_results WHERE json_extract(report,'$.completed')=0").fetchone()[0]
                status=('finished_with_incomplete' if incomplete else 'finished') if count==len(manifest['frozen']['jobs']) else 'error' if reason in ('worker_error','game_error') else 'paused'
                with db:
                    put(db,'active',False);put(db,'status',status);put(db,'elapsed',elapsed);put(db,'stop_reason',reason or ('invocation_limit' if invocation_limit else None))
                    if reason=='cooling':put(db,'cooldown_until',time.time()+600.)
        result=comparison_status(path)
        if progress:progress(result)
        return result


def export_comparison(path,output):
    require(not Path(output).exists(),'出力先の既存ファイルは上書きしません。別の保存先を指定してください')
    db,manifest=connect(path)
    with closing(db):
        db.execute('BEGIN');tracker=StatusTracker(manifest);tracker.update(db);status=tracker.summary(db)
        rows=[]
        for index,raw in db.execute('SELECT id,report FROM comparison_results ORDER BY id'):
            r=json.loads(raw)
            rows.append({'id':index,**{k:r.get(k) for k in ('recipe_versions','versions','seed','first','completed','winner','reason','steps','turns','state_hash','first_attack')},'tactical':public_tactics(r.get('tactical'))})
    document={'schema':SCHEMA,'source':'simulation-version-comparison','human_match_records_included':False,
              'summary':status,'results':rows,'scope':'S13-A execution checkpoint; no promotion, automatic recipe adoption or S13-B intervals'}
    write_json(output,document)
    return document
