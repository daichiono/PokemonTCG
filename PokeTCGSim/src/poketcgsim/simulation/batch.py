"""Resumable, spawn-safe, bounded parallel batches using the shared headless engine."""
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from contextlib import contextmanager, closing
from dataclasses import dataclass, asdict
from hashlib import sha256
from itertools import islice
import json
import multiprocessing as mp
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
from tempfile import NamedTemporaryFile
from time import perf_counter

from poketcgsim.agents.policy import AI_STEP_LIMIT
from poketcgsim.agents.versions import CURRENT, VERSIONS, is_supported
from poketcgsim.agents.evaluation import load_version
from poketcgsim.replay.history import CARD_EFFECT_REVISION, ENGINE_VERSION
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.simulation.metrics import copy_benchmark
from poketcgsim.storage.official_decks import load_reference
from poketcgsim.storage.snapshot import content_hash


SCHEMA = 's8-batch-1'
DEFAULT_WORKERS = min(4, os.cpu_count() or 1)
MAX_WORKERS = 61 if os.name == 'nt' else 128


@dataclass(frozen=True)
class BatchConfig:
    total: int
    pairs: tuple[tuple[str, str], ...]
    versions: tuple[str, str] = (CURRENT, CURRENT)
    seed: int = 42
    strategy: str = 'deck'
    step_limit: int = AI_STEP_LIMIT
    timeout_seconds: float | None = None
    log_actions: bool = False

    def validate(self):
        if type(self.total) is not int or not 1 <= self.total < 2**63:
            raise ValueError('対戦数は1以上の整数を指定してください')
        if not self.pairs or any(len(pair) != 2 or any(not isinstance(deck, str) for deck in pair) for pair in self.pairs) or len({tuple(pair) for pair in self.pairs}) != len(self.pairs):
            raise ValueError('重複のない対面を指定してください')
        if len(self.versions) != 2 or any(not is_supported(v) for v in self.versions) or self.strategy not in ('deck', 'common', 'random'):
            raise ValueError('AI版または戦術が不正です')
        if type(self.seed) is not int or type(self.step_limit) is not int or not 1 <= self.step_limit <= AI_STEP_LIMIT:
            raise ValueError('seedまたはステップ上限が不正です')
        if self.timeout_seconds is not None and not 0 < self.timeout_seconds < float('inf'):
            raise ValueError('タイムアウトは正の有限秒数です')
        if type(self.log_actions) is not bool:
            raise ValueError('ログ設定が不正です')

    def job(self, index):
        if not 0 <= index < self.total:
            raise ValueError('対戦IDが範囲外です')
        pair = self.pairs[(index//2) % len(self.pairs)]
        seed = self.seed+index//(2*len(self.pairs))
        return index, pair, seed, index % 2

    @property
    def deck_ids(self):
        return tuple(sorted({deck for pair in self.pairs for deck in pair}))


def config_from_document(document):
    raw = document['config']
    config = BatchConfig(**{**raw, 'pairs': tuple(tuple(p) for p in raw['pairs']), 'versions': tuple(raw['versions'])})
    config.validate()
    return config


def identity(snapshot, config):
    config.validate()
    package = Path(__file__).resolve().parents[1]
    agent = package/'agents'
    source_paths = [agent/name for name in ('policy.py', 'observation.py', 'versions.py', 'profiles.py', 'common_strategy.py', 'deck_strategy.py', 'deck_profiles.json',
                                           'baselines/s6_heuristic_1/policy.py', 'baselines/s6_heuristic_1/observation.py')]
    source_paths += sorted((agent/'strategies').glob('*.py'))+[package/'simulation/headless.py']
    from poketcgsim.agents.search.config import load as load_search
    from poketcgsim.agents.tactical.policy import load as load_tactical
    from poketcgsim.agents.ablation.policy import load as load_ablation
    from poketcgsim.agents.planner.config import load as load_planner
    from poketcgsim.agents.selective.config import load as load_selective
    from poketcgsim.agents.deck_planner.config import load as load_deck
    from poketcgsim.agents.multiturn.config import load as load_multi
    from poketcgsim.agents.efficient.config import load as load_efficient
    from poketcgsim.agents.integrated.config import load as load_integrated
    candidate_profiles = {version: ({'config':asdict(load_integrated(version)), 'parent':asdict(load_efficient(load_integrated(version).parent)), 'auxiliary':load_ablation(load_efficient(load_integrated(version).parent).evaluator)} if version.startswith('s11j4-') else
                                   {'config':asdict(load_efficient(version)), 'auxiliary':load_ablation(load_efficient(version).evaluator)} if version.startswith('s11jc-') else
                                   {'config':asdict(load_multi(version)), 'auxiliary':load_ablation(load_multi(version).evaluator)} if version.startswith('s11j3-') else
                                   {'config':asdict(load_deck(version)), 'auxiliary':load_ablation(load_deck(version).evaluator)} if version.startswith('s11j2-') else
                                   {'config':asdict(load_selective(version)), 'auxiliary':load_ablation(load_selective(version).evaluator)} if version.startswith('s11jb-') else
                                   {'config':asdict(load_planner(version)), 'auxiliary':load_ablation(load_planner(version).evaluator)} if version.startswith('s11j-') else
                                   load_ablation(version) if version.startswith('s11i-') else
                                   load_tactical(version) if version.startswith('s11h-') else
                                   asdict(load_search(version)) if version.startswith('s10-') else load_version(version))
                          for version in set(config.versions) if version not in VERSIONS}
    if any(v.startswith(('s11h-', 's11i-', 's11j-', 's11jb-', 's11j2-', 's11j3-', 's11jc-', 's11j4-')) for v in config.versions):
        source_paths += sorted((agent/'tactical').glob('*.py'))
    if any(v.startswith(('s11i-', 's11j-', 's11jb-', 's11j2-', 's11j3-', 's11jc-', 's11j4-')) for v in config.versions):
        source_paths += sorted((agent/'ablation').glob('*.py'))
    if any(v.startswith(('s11j-', 's11jb-', 's11j2-', 's11j3-', 's11jc-', 's11j4-')) for v in config.versions):
        source_paths += sorted((agent/'planner').glob('*.py'))+[agent/'sampling.py',agent/'search/core.py',agent/'search/adapter.py']
    if any(v.startswith(('s11jb-', 's11j2-', 's11j3-', 's11jc-', 's11j4-')) for v in config.versions):
        source_paths += sorted((agent/'selective').glob('*.py'))
    if any(v.startswith('s11j2-') for v in config.versions):
        source_paths += sorted((agent/'deck_planner').rglob('*.py'))
    if any(v.startswith('s11j3-') for v in config.versions):
        source_paths += sorted((agent/'multiturn').glob('*.py'))
    if any(v.startswith('s11jc-') for v in config.versions):
        source_paths += sorted((agent/'efficient').glob('*.py'))
    if any(v.startswith('s11j4-') for v in config.versions):
        source_paths += sorted((agent/'integrated').glob('*.py'))+sorted((agent/'efficient').glob('*.py'))+sorted((agent/'multiturn').glob('*.py'))+sorted((agent/'search').glob('*.py'))
    if any(v.startswith('s10-') for v in config.versions):
        source_paths += sorted((agent/'search').glob('*.py'))+[agent/'sampling.py']
    if candidate_profiles:
        source_paths += [agent/'evaluation.py', agent/'evaluation_defaults.json']
    sources = {p.relative_to(package).as_posix(): sha256(p.read_bytes()).hexdigest() for p in source_paths}
    decks = []
    for name in config.deck_ids:
        deck = snapshot.deck(name)
        reference = load_reference(deck)
        if reference is None:
            raise ValueError(f'公式デッキが未確認です: {name}')
        decks.append({'deck_id': name, 'version_id': deck.version_id, 'deck_code': reference['deck_code'], 'recipe_hash': deck.recipe_hash})
    result = {'schema_version': SCHEMA, 'config': asdict(config), 'snapshot_hash': snapshot.content_hash,
            'engine_version': ENGINE_VERSION, 'card_effect_revision': CARD_EFFECT_REVISION,
            'sources': sources, 'decks': decks}
    if candidate_profiles:
        result['candidate_profiles'] = candidate_profiles
    return result


def compatible_identity(stored, current):
    if content_hash(stored) == content_hash(current):
        return True
    if any(v.startswith('s11j4-') for v in current.get('config',{}).get('versions',())):return False
    integrated_path=Path(__file__).with_name('s11j4_dispatch_compatibility.json')
    if integrated_path.is_file():
        transition=json.loads(integrated_path.read_text(encoding='utf-8'))
        if all(current.get('sources',{}).get(k)==v for k,v in transition['new'].items()):
            from copy import deepcopy
            normalized=deepcopy(current);normalized['sources'].update(transition['old']);prior=deepcopy(stored)
            legacy=json.loads(Path(__file__).with_name('s8_compatibility.json').read_text(encoding='utf-8'))
            if (prior.get('sources',{}).get('agents/versions.py')==legacy['s10']['agents/versions.py'] and prior['sources'].get('simulation/headless.py')==transition['new']['simulation/headless.py']):
                prior['sources']['simulation/headless.py']=transition['old']['simulation/headless.py']
            return compatible_identity(prior,normalized)
    if any(v.startswith('s11jc-') for v in current.get('config',{}).get('versions',())):return False
    efficient_path=Path(__file__).with_name('s11jc_dispatch_compatibility.json')
    if efficient_path.is_file():
        transition=json.loads(efficient_path.read_text(encoding='utf-8'))
        if all(current.get('sources',{}).get(k)==v for k,v in transition['new'].items()):
            from copy import deepcopy
            normalized=deepcopy(current);normalized['sources'].update(transition['old']);prior=deepcopy(stored)
            legacy=json.loads(Path(__file__).with_name('s8_compatibility.json').read_text(encoding='utf-8'))
            if (prior.get('sources',{}).get('agents/versions.py')==legacy['s10']['agents/versions.py'] and prior['sources'].get('simulation/headless.py')==transition['new']['simulation/headless.py']):
                prior['sources']['simulation/headless.py']=transition['old']['simulation/headless.py']
            return compatible_identity(prior,normalized)
    if any(v.startswith('s11j3-') for v in current.get('config',{}).get('versions',())):return False
    multi_path=Path(__file__).with_name('s11j3_dispatch_compatibility.json')
    if multi_path.is_file():
        transition=json.loads(multi_path.read_text(encoding='utf-8'))
        if all(current.get('sources',{}).get(k)==v for k,v in transition['new'].items()):
            from copy import deepcopy
            normalized=deepcopy(current);normalized['sources'].update(transition['old']);prior=deepcopy(stored)
            legacy=json.loads(Path(__file__).with_name('s8_compatibility.json').read_text(encoding='utf-8'))
            if (prior.get('sources',{}).get('agents/versions.py')==legacy['s10']['agents/versions.py']
                    and prior['sources'].get('simulation/headless.py')==transition['new']['simulation/headless.py']):
                prior['sources']['simulation/headless.py']=transition['old']['simulation/headless.py']
            return compatible_identity(prior,normalized)
    if any(v.startswith('s11j2-') for v in current.get('config',{}).get('versions',())):return False
    deck_transition=Path(__file__).with_name('s11j2_dispatch_compatibility.json')
    if deck_transition.is_file():
        transition=json.loads(deck_transition.read_text(encoding='utf-8'))
        if all(current.get('sources',{}).get(k)==v for k,v in transition['new'].items()):
            from copy import deepcopy
            normalized=deepcopy(current);normalized['sources'].update(transition['old']);prior=deepcopy(stored)
            legacy=json.loads(Path(__file__).with_name('s8_compatibility.json').read_text(encoding='utf-8'))
            if (prior.get('sources',{}).get('agents/versions.py')==legacy['s10']['agents/versions.py'] and prior['sources'].get('simulation/headless.py')==transition['new']['simulation/headless.py']):
                prior['sources']['simulation/headless.py']=transition['old']['simulation/headless.py']
            return compatible_identity(prior,normalized)
    if any(v.startswith('s11jb-') for v in current.get('config',{}).get('versions',())):return False
    transition_path=Path(__file__).with_name('s11jb_dispatch_compatibility.json')
    if transition_path.is_file():
        transition=json.loads(transition_path.read_text(encoding='utf-8'))
        if all(current.get('sources',{}).get(k)==v for k,v in transition['new'].items()):
            from copy import deepcopy
            normalized=deepcopy(current);normalized['sources'].update(transition['old'])
            prior=deepcopy(stored)
            # Regression fixture and legacy S10 dispatch-only combinations:
            # audit the exact two hashes; no arbitrary source is normalized.
            legacy=json.loads(Path(__file__).with_name('s8_compatibility.json').read_text(encoding='utf-8'))
            if (prior.get('sources',{}).get('agents/versions.py')==legacy['s10']['agents/versions.py']
                    and prior['sources'].get('simulation/headless.py')==transition['new']['simulation/headless.py']):
                prior['sources']['simulation/headless.py']=transition['old']['simulation/headless.py']
            return compatible_identity(prior,normalized)
    if any(v.startswith('s11j-') for v in current.get('config', {}).get('versions', ())):
        return False
    if any(v.startswith('s11i-') for v in current.get('config', {}).get('versions', ())):
        # Exact audited dispatch/history additions only; all evaluator/profile,
        # rule, recipe and remaining source pins stay byte-identical.
        p = Path(__file__).with_name('s11j_dispatch_compatibility.json')
        if p.is_file():
            transition = json.loads(p.read_text(encoding='utf-8'))
            from copy import deepcopy
            normalized = deepcopy(stored)
            if all(stored.get('sources', {}).get(k) == v and current.get('sources', {}).get(k) == transition['new'][k]
                   for k, v in transition['old'].items()):
                normalized['sources'].update(transition['new'])
                return content_hash(normalized) == content_hash(current)
        return False
    # Only the enumerated, regression-tested dispatch/metrics changes preserve
    # S8/S9 decisions. Search code/settings remain exact, with the narrowly
    # enumerated dispatch-only allowance below.
    path = Path(__file__).with_name('s8_compatibility.json')
    if not path.is_file():
        return False
    compatibility = json.loads(path.read_text(encoding='utf-8'))
    old_sources, new_sources = stored.get('sources', {}), current.get('sources', {})
    keys = set(compatibility['s9'])
    old_base = {k: v for k, v in old_sources.items() if k in keys}
    new_base = {k: v for k, v in new_sources.items() if k in keys}
    if any(v.startswith('s10-') for v in current.get('config', {}).get('versions', ())):
        # Search settings/evaluator remain exact; only the audited H dispatch
        # addition is interchangeable. Arbitrary search/source edits still fail.
        allowed = (compatibility.get('s10'), compatibility.get('s11h'), compatibility.get('s11i'), compatibility.get('s11j'), compatibility.get('s11j_s10_dispatch'))
        if old_base not in allowed or new_base not in allowed:
            return False
    if any(v.startswith('s11h-') for v in current.get('config', {}).get('versions', ())):
        if old_base not in (compatibility.get('s11h'), compatibility.get('s11i'), compatibility.get('s11j')) or new_base not in (compatibility.get('s11h'), compatibility.get('s11i'), compatibility.get('s11j')):
            return False
    if old_base not in compatibility.values() or new_base not in compatibility.values():
        return False
    if {k: v for k, v in old_sources.items() if k not in keys} != {k: v for k, v in new_sources.items() if k not in keys}:
        return False
    return content_hash({k: v for k, v in stored.items() if k != 'sources'}) == content_hash({k: v for k, v in current.items() if k != 'sources'})


def environment_metadata():
    root = Path(__file__).resolve().parents[4]
    try:
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True, stderr=subprocess.DEVNULL).strip()
        dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=root, text=True, stderr=subprocess.DEVNULL).strip())
    except (OSError, subprocess.SubprocessError):
        commit, dirty = None, None
    return {'platform': platform.platform(), 'python': platform.python_version(), 'logical_cpus': os.cpu_count(), 'git_commit': commit, 'working_tree_dirty': dirty}


@contextmanager
def run_lock(path):
    """OS releases the lock on process exit, including a crashed coordinator."""
    lock = Path(str(path)+'.lock')
    with lock.open('a+b') as file:
        if file.tell() == 0:
            file.write(b'0')
            file.flush()
        file.seek(0)
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise ValueError('このバッチは別プロセスで実行中です') from exc
            try:
                yield
            finally:
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise ValueError('このバッチは別プロセスで実行中です') from exc
            try:
                yield
            finally:
                fcntl.flock(file.fileno(), fcntl.LOCK_UN)


def read_batch_config(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError('バッチファイルがありません')
    with closing(sqlite3.connect(path)) as db:
        try:
            row = db.execute("SELECT value FROM meta WHERE key='identity'").fetchone()
        except sqlite3.DatabaseError as exc:
            raise ValueError('バッチ形式が不正です') from exc
    if not row:
        raise ValueError('バッチ設定がありません')
    document = json.loads(row[0])
    if document.get('schema_version') != SCHEMA:
        raise ValueError('バッチ版が一致しません')
    return config_from_document(document)


def outcome(report):
    if report['completed']:
        return 'draw' if report['winner'] is None else f"p{report['winner']+1}_win"
    return report['reason'] if report['reason'] in ('error', 'timeout', 'step_limit') else 'error'


class BatchStore:
    def __init__(self, path, fingerprint, config, *, read_only=False):
        self.config = config
        if read_only:
            self.db = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True)
            self.db.execute('BEGIN')
            return
        self.db = sqlite3.connect(path)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        self.db.execute('''CREATE TABLE IF NOT EXISTS results (
            id INTEGER PRIMARY KEY, outcome TEXT NOT NULL, first_player INTEGER NOT NULL, steps INTEGER NOT NULL,
            seconds REAL NOT NULL, cpu REAL NOT NULL, decision_seconds REAL NOT NULL, decisions INTEGER NOT NULL,
            apply_seconds REAL NOT NULL, pid INTEGER, rss INTEGER, report TEXT NOT NULL)''')
        self.db.commit()
        stored = self.get('identity')
        if stored is None:
            self.set('identity', fingerprint)
            self.set('environment', environment_metadata())
            self.set('elapsed', 0.0)
            self.set('status', 'ready')
            self.db.commit()
        elif not compatible_identity(stored, fingerprint):
            self.db.close()
            raise ValueError('保存済みバッチのデッキ・AI版・ルール・条件が一致しません')

    def close(self):
        self.db.close()

    def get(self, key):
        row = self.db.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set(self, key, value):
        self.db.execute('INSERT INTO meta(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                        (key, json.dumps(value, ensure_ascii=False, allow_nan=False)))

    def record(self, reports, elapsed):
        rows = []
        for report in reports:
            index = report['id']
            _, decks, seed, first = self.config.job(index)
            if (tuple(report['decks']), report['seed'], report['first'], tuple(report['versions']), report['ai_seed']) != (tuple(decks), seed, first, self.config.versions, seed+1000003):
                raise ValueError('対戦結果のIDと実行条件が一致しません')
            rows.append((index, outcome(report), first, report['steps'], report['seconds'], report['cpu_seconds'],
                         sum(report['decision_seconds']), sum(report['decisions']), report['apply_seconds'],
                         report.get('worker_pid'), report.get('peak_rss_bytes'), json.dumps(report, ensure_ascii=False, allow_nan=False)))
        with self.db:
            self.db.executemany('INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', rows)
            self.set('elapsed', elapsed)

    def summary(self):
        counts = {key: 0 for key in ('p1_win', 'p2_win', 'draw', 'error', 'timeout', 'step_limit')}
        counts.update(dict(self.db.execute('SELECT outcome, count(*) FROM results GROUP BY outcome')))
        count, steps, seconds, cpu, decision, decisions, apply, rss = self.db.execute('''SELECT count(*),
            coalesce(sum(steps),0),coalesce(sum(seconds),0),coalesce(sum(cpu),0),coalesce(sum(decision_seconds),0),
            coalesce(sum(decisions),0),coalesce(sum(apply_seconds),0),max(rss) FROM results''').fetchone()
        elapsed = self.get('elapsed') or 0.0
        matchup_results = [{'decks': self.config.pairs[pair_index], 'first': first, 'outcome': result, 'count': number}
                           for pair_index, first, result, number in self.db.execute('SELECT (id/2)%?,first_player,outcome,count(*) FROM results GROUP BY 1,2,3', (len(self.config.pairs),))]
        return {'status': self.get('status'), 'requested': self.config.total, 'processed': count,
                'remaining': self.config.total-count, 'completed': counts['p1_win']+counts['p2_win']+counts['draw'],
                'outcomes': counts, 'first_counts': dict(self.db.execute('SELECT first_player,count(*) FROM results GROUP BY first_player')), 'matchup_results': matchup_results,
                'steps': steps, 'elapsed_seconds': elapsed, 'sum_match_seconds': seconds, 'worker_cpu_seconds': cpu,
                'matches_per_second': count/elapsed if elapsed else 0, 'actions_per_second': steps/elapsed if elapsed else 0,
                'mean_match_seconds': seconds/count if count else None, 'mean_decision_ms': 1000*decision/decisions if decisions else None,
                'mean_apply_ms': 1000*apply/steps if steps else None, 'worker_core_percent': 100*cpu/elapsed if elapsed else 0,
                'worker_machine_percent': 100*cpu/elapsed/(os.cpu_count() or 1) if elapsed else 0,
                'peak_worker_rss_bytes': rss, 'workers_used': self.db.execute('SELECT count(DISTINCT pid) FROM results').fetchone()[0],
                'search_seconds': self.db.execute("SELECT sum(json_extract(report,'$.search_seconds')) FROM results").fetchone()[0],
                'copy_benchmark': self.get('copy_benchmark')}


_prepared = None
_config = None


def init_worker(snapshot, config):
    global _prepared, _config
    _prepared, _config = PreparedDecks(snapshot, config.deck_ids), config


def execute_chunk(jobs):
    return execute_jobs(_prepared, _config, jobs)


def execute_jobs(prepared, config, jobs):
    reports = []
    for index, decks, seed, first in jobs:
        try:
            report = run_headless(prepared, decks, config.versions, seed, first, strategy=config.strategy,
                                  step_limit=config.step_limit, timeout_seconds=config.timeout_seconds, log_actions=config.log_actions)
        except Exception as exc:
            # The failed job has no winner; other jobs in the chunk may continue.
            report = {'decks': list(decks), 'versions': list(config.versions), 'seed': seed, 'ai_seed': seed+1000003,
                      'first': first, 'completed': False, 'winner': None, 'error': f'{type(exc).__name__}: {exc}', 'reason': 'error',
                      'steps': 0, 'turns': 0, 'decision_seconds': [0, 0], 'decisions': [0, 0], 'apply_seconds': 0,
                      'seconds': 0, 'cpu_seconds': 0, 'worker_pid': os.getpid(), 'peak_rss_bytes': None, 'state_hash': None}
        reports.append({'id': index, **report})
    return reports


def run_batch(snapshot, config, path, *, workers=DEFAULT_WORKERS, chunk_size=8, stop_requested=None, progress=None, invocation_limit=None):
    if type(workers) is not int or not 1 <= workers <= MAX_WORKERS or type(chunk_size) is not int or not 1 <= chunk_size <= 64:
        raise ValueError('プロセス数またはチャンク数が不正です')
    if invocation_limit is not None and (type(invocation_limit) is not int or invocation_limit < 1):
        raise ValueError('今回の対戦上限が不正です')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fingerprint = identity(snapshot, config)
    with run_lock(path):
        store = BatchStore(path, fingerprint, config)
        try:
            return _run(store, snapshot, config, workers, chunk_size, stop_requested, progress, invocation_limit)
        finally:
            store.close()


def _run(store, snapshot, config, workers, chunk_size, stop_requested, progress, invocation_limit):
    existing = {row[0] for row in store.db.execute('SELECT id FROM results')}
    if any(not 0 <= index < config.total for index in existing):
        raise ValueError('チェックポイントに範囲外の対戦IDがあります')
    if len(existing) == config.total:
        store.set('status', 'finished')
        store.db.commit()
        return store.summary()
    jobs = (config.job(i) for i in range(config.total) if i not in existing)
    if invocation_limit is not None:
        jobs = islice(jobs, invocation_limit)
    elapsed_base = store.get('elapsed') or 0.0
    store.set('status', 'running')
    store.set('workers_last', workers)
    if not store.get('copy_benchmark'):
        prepared = PreparedDecks(snapshot, config.deck_ids)
        store.set('copy_benchmark', copy_benchmark(prepared.start(config.pairs[0], config.seed, 0)))
    store.db.commit()
    started = perf_counter()
    last_progress = 0.0
    status = None

    def stopping():
        nonlocal status
        if status is None and stop_requested:
            result = stop_requested()
            if result:
                status = result if result in ('paused', 'stopped') else 'paused'
        return status is not None

    def commit(reports):
        nonlocal last_progress
        store.record(reports, elapsed_base+perf_counter()-started)
        if progress and perf_counter()-last_progress >= .25:
            progress(store.summary())
            last_progress = perf_counter()

    try:
        if workers == 1:
            prepared = PreparedDecks(snapshot, config.deck_ids)
            while not stopping():
                chunk = list(islice(jobs, chunk_size))
                if not chunk:
                    break
                commit(execute_jobs(prepared, config, chunk))
        else:
            with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context('spawn'), initializer=init_worker,
                                     initargs=(snapshot, config)) as pool:
                pending = set()
                exhausted = False
                while pending or not exhausted:
                    while not exhausted and not stopping() and len(pending) < workers*2:
                        chunk = list(islice(jobs, chunk_size))
                        if not chunk:
                            exhausted = True
                            break
                        pending.add(pool.submit(execute_chunk, chunk))
                    if not pending:
                        break
                    done, pending = wait(pending, timeout=.2, return_when=FIRST_COMPLETED)
                    for future in done:
                        commit(future.result())
                    if stopping():
                        exhausted = True
    except KeyboardInterrupt:
        status = 'stopped'
    except Exception:
        store.set('status', 'error')
        store.set('elapsed', elapsed_base+perf_counter()-started)
        store.db.commit()
        raise
    store.set('elapsed', elapsed_base+perf_counter()-started)
    summary = store.summary()
    store.set('status', 'finished' if summary['remaining'] == 0 else status or 'paused')
    store.db.commit()
    summary = store.summary()
    if progress:
        progress(summary)
    return summary


def export_batch(path, destination):
    """Stream results in job order, atomically replace the JSON export."""
    if Path(path).resolve() == Path(destination).resolve():
        raise ValueError('バッチDBとJSON出力先を別ファイルにしてください')
    config = read_batch_config(path)
    store = BatchStore(path, None, config, read_only=True)
    try:
        db = store.db
        meta = {key: json.loads(value) for key, value in db.execute('SELECT key,value FROM meta')}
        temporary = None
        try:
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=Path(destination).parent, suffix='.tmp', delete=False) as file:
                temporary = Path(file.name)
                file.write('{"metadata":')
                json.dump(meta, file, ensure_ascii=False, allow_nan=False)
                file.write(',"summary":')
                json.dump(store.summary(), file, ensure_ascii=False, allow_nan=False)
                file.write(',"results":[')
                first = True
                for (report,) in db.execute('SELECT report FROM results ORDER BY id'):
                    if not first:
                        file.write(',')
                    file.write(report)
                    first = False
                file.write(']}\n')
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, destination)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()
    finally:
        store.close()


def read_batch_summary(path):
    config = read_batch_config(path)
    store = BatchStore(path, None, config, read_only=True)
    try:
        return store.summary()
    finally:
        store.close()
