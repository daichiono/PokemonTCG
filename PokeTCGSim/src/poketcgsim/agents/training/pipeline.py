"""S11: deterministic elitist mutation, fixed league, independent generation gates.

Only training results select mutations. Validation decides the working parent;
the held-out final split is used once, after all generations are frozen.
"""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import combinations_with_replacement
import json
from pathlib import Path
import sqlite3
from time import perf_counter

from poketcgsim.agents.evaluation import base_fingerprint, load_version
from poketcgsim.agents.optimize import (SeedRange, OptimizationConfig, mutation, write_json,
    compare_results, group_summary, rank, OptimizationPaused)
from poketcgsim.agents.search.config import SearchConfig, register, fingerprint
from poketcgsim.agents.versions import CURRENT
from poketcgsim.agents.training import league
from poketcgsim.replay.history import CARD_EFFECT_REVISION
from poketcgsim.simulation.batch import BatchConfig, identity, run_batch, run_lock
from poketcgsim.storage.official_decks import ROSTER
from poketcgsim.storage.snapshot import content_hash

SCHEMA = 's11-self-play-1'
STATE = 'self-play-state.json'


@dataclass(frozen=True)
class TrainingConfig:
    decks: tuple[str, ...] = tuple(ROSTER)
    generations: int = 2
    candidates: int = 2
    train: SeedRange = SeedRange(51000, 2)
    validation: SeedRange = SeedRange(61000, 3)
    final: SeedRange = SeedRange(71000, 5)
    optimizer_seed: int = 11025
    workers: int = 4
    step_limit: int = 1000
    match_seconds: int = 30
    max_seconds: int = 3600
    max_memory_mib: int = 4096
    patience: int = 2
    analysis_games: int = 2
    scenarios: int = 2
    comparison_samples: int = 2
    comparison_steps: int = 80
    search: SearchConfig = SearchConfig(mode='hybrid', steps=64, iterations=8, rollout=12)
    retained: tuple[str, ...] = ()
    initial_parent: str = CURRENT

    @property
    def pairs(self):
        return tuple(combinations_with_replacement(self.decks, 2))

    def split(self, name, generation):
        value = getattr(self, name)
        return SeedRange(value.start+generation*value.count, value.count)

    def validate(self):
        if not self.decks or len(set(self.decks)) != len(self.decks) or any(d not in ROSTER for d in self.decks):
            raise ValueError('対応済みデッキを重複なく選択してください')
        for key, low, high in (('generations', 1, 100), ('candidates', 1, 100), ('workers', 1, 61),
            ('step_limit', 1, 1000), ('match_seconds', 1, 3600), ('max_seconds', 1, 604800),
            ('max_memory_mib', 128, 1048576), ('patience', 1, 100), ('analysis_games', 1, 100),
            ('scenarios', 1, 100), ('comparison_samples', 2, 64), ('comparison_steps', 1, 1000)):
            value = getattr(self, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f'学習設定 {key} が範囲外です')
        # Reserve an entire, disjoint split for every generation in advance.
        ranges = []
        for name in ('train', 'validation', 'final'):
            s = getattr(self, name)
            if type(s.start) is not int or type(s.count) is not int or s.start < 0 or not 1 <= s.count <= 10000:
                raise ValueError('seed範囲が不正です')
            ranges.append((s.start, s.start+s.count*(1 if name == 'final' else self.generations)))
        used = ((0, 51000),)  # All pre-S11 development and evaluation ranges are reserved.
        for i, (a, b) in enumerate(ranges):
            if any(max(a, c) < min(b, d) for c, d in (*used, *ranges[:i])):
                raise ValueError('学習・検証・最終評価と既使用seedを分離してください')
        if type(self.optimizer_seed) is not int:
            raise ValueError('更新seedは整数です')
        self.search.validate()
        if self.initial_parent != CURRENT:
            load_version(self.initial_parent)
        if self.search.milliseconds:
            raise ValueError('学習では再現可能な回数予算の探索を使用してください')
        return self


def read_config(directory):
    raw = json.loads((Path(directory)/STATE).read_text(encoding='utf-8'))['identity']['config']
    return config_from_dict(raw)


def config_from_dict(raw):
    values = {**asdict(TrainingConfig()), **raw}
    return TrainingConfig(**{**values, 'decks': tuple(values['decks']), 'retained': tuple(values['retained']),
        **{k: SeedRange(**values[k]) for k in ('train', 'validation', 'final')},
        'search': SearchConfig(**values['search'])}).validate()


def read_state(directory):
    return json.loads((Path(directory)/STATE).read_text(encoding='utf-8'))


def report(state):
    # Raw evaluations and private situations remain in local checkpoints/DBs.
    return json.loads(json.dumps({k: v for k, v in state.items() if k != 'evaluations'}))


def accepted(candidate, control):
    comparison = compare_results(candidate, control)
    ci = comparison['paired_seed_bootstrap_95']
    checks = {'complete': all(r['completed'] for r in candidate['records']+control['records']),
              'positive': comparison['win_rate_delta'] > 0,
              'independent_interval': bool(ci and ci[0] > 0),
              'deck_regression': min(comparison['by_deck_delta'].values()) >= -.10,
              'opponent_regression': min(comparison['by_opponent_delta'].values()) >= -.10}
    return {'accepted_for_training': all(checks.values()), 'checks': checks, 'comparison': comparison,
            'formal_adoption': False}


def evaluate(snapshot, version, split, pairs, opponents, directory, label, config, stop, progress):
    records = []
    for n, opponent in enumerate(opponents):
        for side in (0, 1):
            if stop():
                raise OptimizationPaused()
            versions = (version, opponent) if side == 0 else (opponent, version)
            path = directory/f'{label}-o{n}-p{side}.ptcgbatch.sqlite3'
            batch = BatchConfig(len(pairs)*2*split.count, pairs, versions, split.start,
                                step_limit=config.step_limit, timeout_seconds=config.match_seconds)
            summary = run_batch(snapshot, batch, path, workers=config.workers, chunk_size=1,
                                stop_requested=stop, progress=lambda s: progress({'stage': label, 'batch': s}))
            if summary['status'] != 'finished':
                raise OptimizationPaused()
            with closing(sqlite3.connect(path)) as db:
                for (text,) in db.execute('SELECT report FROM results ORDER BY id'):
                    r = json.loads(text)
                    records.append({'opponent': opponent, 'side': side, 'decks': r['decks'], 'seed': r['seed'],
                        'first': r['first'], 'completed': r['completed'], 'winner': r['winner'], 'reason': r['reason'],
                        'state_hash': r['state_hash'], 'first_attack': r['first_attack'][side]})
    summary = {'overall': group_summary(records),
               'by_opponent': {v: group_summary([r for r in records if r['opponent'] == v]) for v in opponents}}
    return {'version': version, 'summary': summary, 'records': records}


def analyze(snapshot, parent, split, directory, config, stop):
    """Bounded S7 audit. Counterfactuals use legal information-set sampling."""
    from poketcgsim.agents.analysis import detect_problems
    from poketcgsim.agents.counterfactual import compare_decision
    from poketcgsim.agents.versions import choose_version, observe_version
    from poketcgsim.replay.history import ReplayHistory, printing_hash
    from poketcgsim.rules.engine import apply_action
    from poketcgsim.simulation.headless import PreparedDecks
    from poketcgsim.storage.problem_scenarios import save_problem
    from poketcgsim.agents.sampling import supported_phase
    prepared = PreparedDecks(snapshot, config.decks)
    findings = []
    for game in range(config.analysis_games):
        if stop():
            raise OptimizationPaused()
        decks = config.pairs[(game//2) % len(config.pairs)]
        seed = split.start+(game//(2*len(config.pairs))) % split.count
        state = prepared.start(decks, seed, game % 2)
        records = tuple({'deck_id': d, 'name': snapshot.deck(d).short_name,
                         'version_id': snapshot.deck(d).version_id, 'version': snapshot.deck(d).version,
                         'recipe_hash': snapshot.deck(d).recipe_hash, 'printing_hash': printing_hash(state, i)}
                        for i, d in enumerate(decks))
        history = ReplayHistory(state, records, {'controllers': ('ai', 'ai'), 'policy': 'deck', 'seed': seed+1000003}, parent)
        for _ in range(config.step_limit):
            if state.phase == 'finished':
                break
            if stop():
                raise OptimizationPaused()
            obs = observe_version(parent, state, state.current, history.path)
            decision = choose_version(parent, obs, decks[state.current], 'deck', seed+1000003)
            before = state
            state, events = apply_action(state, decision.selected.action)
            history.record(before, [(state, decision.selected.action, events)], decision)
        for problem in detect_problems(history):
            if len(findings) >= config.scenarios:
                return findings
            before = history.path[problem.position-1].state
            if problem.alternative is None or not supported_phase(before.phase):
                continue
            if stop():
                raise OptimizationPaused()
            result = compare_decision(history, problem.position, problem.alternative,
                samples=config.comparison_samples, seed=seed+game*100+problem.position,
                step_limit=config.comparison_steps, cancelled=stop)
            path = directory/f'problem-{len(findings)}.ptcgscenario.json'
            save_problem(path, history, problem.position, problem.category, problem.reason, result)
            findings.append({'path': path.name, 'category': problem.category, 'hypothesis': True,
                             'summary': result['summary']})
    return findings


def run_pipeline(snapshot, directory, config=TrainingConfig(), *, stop_requested=None, progress=None, generation_limit=None):
    """Internal coordinator. Public callers use the resource supervisor."""
    config.validate()
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    progress = progress or (lambda value: None)
    stop = stop_requested or (lambda: False)
    search = register(config.search)
    fixed = league.initial(search, (config.initial_parent, *config.retained))
    source = {p.name: sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.glob('*.py')}
    ident = {'config': asdict(config), 'snapshot': snapshot.content_hash, 'rules': CARD_EFFECT_REVISION,
             'base': base_fingerprint(), 'search': fingerprint(), 'sources': source, 'league': fixed,
             'batch': identity(snapshot, BatchConfig(2, config.pairs))}
    path = directory/STATE
    with run_lock(directory/'self-play'):
        if path.exists():
            state = read_state(directory)
            if state.get('schema_version') != SCHEMA or content_hash(state['identity']) != content_hash(ident):
                raise ValueError('学習の版・ルール・レシピ・予算・条件が一致しません')
            for item in state['league']:
                if item != league.entry(item['version'], item['role'], item['generation']):
                    raise ValueError('保存済みLeagueのAI設定が一致しません')
            for generation in state['generations']:
                for version in generation['candidates']:
                    load_version(version)
        else:
            state = {'schema_version': SCHEMA, 'identity': ident, 'status': 'ready', 'parent': config.initial_parent,
                     'league': deepcopy(fixed), 'generations': [], 'evaluations': {}, 'elapsed_seconds': 0,
                     'formal_ai': CURRENT, 'no_improvement': 0}
        base_elapsed, started = state['elapsed_seconds'], perf_counter()
        def save():
            state['elapsed_seconds'] = base_elapsed+perf_counter()-started
            write_json(path, state)
            write_json(directory/'self-play-result.json', report(state))
            progress(report(state))
        def execute(version, split, opponents, label):
            if label not in state['evaluations']:
                state['stage'] = label
                save()
                state['evaluations'][label] = evaluate(snapshot, version, split, config.pairs, opponents,
                    directory, label, config, stop, progress)
                save()
            return state['evaluations'][label]
        if state['status'] == 'finished':
            return report(state)
        state['status'] = 'running'
        initial_generation = len([g for g in state['generations'] if 'decision' in g])
        save()
        try:
            for generation in range(config.generations):
                if 'frozen' in state or state['no_improvement'] >= config.patience:
                    break
                if generation < len(state['generations']) and 'decision' in state['generations'][generation]:
                    continue
                if stop() or (generation_limit is not None and generation-initial_generation >= generation_limit):
                    raise OptimizationPaused()
                if generation == len(state['generations']):
                    state['generations'].append({'index': generation, 'parent': state['parent'],
                        'opponents': league.opponents(state['league']), 'candidates': []})
                    save()
                g = state['generations'][generation]
                prefix = f'g{generation}'
                train, validation = config.split('train', generation), config.split('validation', generation)
                if 'analysis' not in g:
                    folder = directory/prefix
                    folder.mkdir(exist_ok=True)
                    state['stage'] = prefix+'-analysis'
                    save()
                    g['analysis'] = analyze(snapshot, g['parent'], train, folder, config, stop)
                    save()
                control = execute(g['parent'], train, g['opponents'], prefix+'-train-control')
                for index in range(config.candidates):
                    if index == len(g['candidates']):
                        excluded = set(league.opponents(state['league'])) | set(g['candidates'])
                        mutation_config = OptimizationConfig(pairs=config.pairs, optimizer_seed=config.optimizer_seed)
                        v = mutation(g['parent'], generation*config.candidates+index, mutation_config, excluded)
                        # Commit candidate identity before starting its first match.
                        g['candidates'].append(v)
                        save()
                    execute(g['candidates'][index], train, g['opponents'], prefix+f'-train-{index}')
                if 'selected' not in g:
                    best = max(range(config.candidates), key=lambda i: rank(state['evaluations'][prefix+f'-train-{i}']))
                    g['selected'] = g['candidates'][best]
                    g['training_delta'] = compare_results(state['evaluations'][prefix+f'-train-{best}'], control)
                    save()
                vc = execute(g['parent'], validation, g['opponents'], prefix+'-validation-control')
                candidate = execute(g['selected'], validation, g['opponents'], prefix+'-validation-candidate')
                g['decision'] = accepted(candidate, vc)
                for version in g['candidates']:
                    league.retain(state['league'], version, generation,
                        version == g['selected'] and g['decision']['accepted_for_training'])
                if g['decision']['accepted_for_training']:
                    state['parent'] = g['selected']
                    state['no_improvement'] = 0
                else:
                    state['no_improvement'] += 1
                save()
                if state['no_improvement'] >= config.patience:
                    state['stop_reason'] = 'no_improvement'
                    break
            # No final results are fed back into mutation or parent selection.
            if 'frozen' not in state:
                state['frozen'] = {'version': state['parent'], 'opponents': league.opponents(fixed)}
                save()
            frozen = state['frozen']
            control = execute(CURRENT, config.final, frozen['opponents'], 'final-control')
            candidate = execute(frozen['version'], config.final, frozen['opponents'], 'final-candidate')
            state['final_assessment'] = accepted(candidate, control)
            state['final_assessment']['candidate'] = frozen['version']
            state['status'] = 'finished'
        except (OptimizationPaused, KeyboardInterrupt):
            state['status'] = 'paused'
        except Exception:
            state['status'] = 'error'
            save()
            raise
        save()
        return report(state)
