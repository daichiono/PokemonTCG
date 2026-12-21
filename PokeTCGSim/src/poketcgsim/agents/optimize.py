"""Small, reproducible evolutionary search over S9 evaluation weights."""
from collections import defaultdict
from contextlib import closing
from dataclasses import asdict, dataclass
from itertools import combinations_with_replacement
import json
import os
from pathlib import Path
from random import Random
import sqlite3
from statistics import mean
from tempfile import NamedTemporaryFile

from poketcgsim.agents.evaluation import (default_parameters, register_parameters, version_id, load_version,
                                          base_fingerprint, effective_weights, EXTRA_CODES)
from poketcgsim.agents.versions import CURRENT, BASELINE
from poketcgsim.replay.history import CARD_EFFECT_REVISION, ENGINE_VERSION
from poketcgsim.simulation.batch import BatchConfig, run_batch, run_lock, environment_metadata
from poketcgsim.storage.official_decks import ROSTER
from poketcgsim.storage.snapshot import content_hash


@dataclass(frozen=True)
class SeedRange:
    start: int
    count: int

    def values(self):
        return set(range(self.start, self.start+self.count))


@dataclass(frozen=True)
class OptimizationConfig:
    train: SeedRange = SeedRange(14000, 3)
    validation: SeedRange = SeedRange(24000, 5)
    final: SeedRange = SeedRange(34000, 8)
    trials: int = 6
    generation_size: int = 3
    optimizer_seed: int = 91025
    pairs: tuple[tuple[str, str], ...] = tuple(combinations_with_replacement(ROSTER, 2))

    def validate(self):
        for split in (self.train, self.validation, self.final):
            if type(split.start) is not int or type(split.count) is not int or split.count < 1:
                raise ValueError('各seed範囲は正の試行数が必要です')
        for a, b in ((self.train, self.validation), (self.train, self.final), (self.validation, self.final)):
            if max(a.start, b.start) < min(a.start+a.count, b.start+b.count):
                raise ValueError('学習・検証・最終評価seedを重複させないでください')
        if type(self.trials) is not int or not 1 <= self.trials <= 1000 or type(self.generation_size) is not int or not 1 <= self.generation_size <= self.trials:
            raise ValueError('試行数または世代サイズが不正です')
        if not self.pairs or len(set(self.pairs)) != len(self.pairs) or any(len(pair) != 2 for pair in self.pairs):
            raise ValueError('評価対面の設定が不正です')


def read_config(directory):
    with (Path(directory)/'optimization-state.json').open(encoding='utf-8') as file:
        raw = json.load(file)['identity']['config']
    config = OptimizationConfig(**{**raw, 'train': SeedRange(**raw['train']), 'validation': SeedRange(**raw['validation']),
                                   'final': SeedRange(**raw['final']), 'pairs': tuple(tuple(pair) for pair in raw['pairs'])})
    config.validate()
    return config


def write_json(path, value):
    path = Path(path)
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, suffix='.tmp', delete=False) as file:
            temporary = Path(file.name)
            json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def mutation(parent_version, trial, config, excluded):
    parent = default_parameters() if parent_version == CURRENT else load_version(parent_version)['parameters']
    rng = Random(f'{config.optimizer_seed}:{trial}')
    factors = ('tempo', 'energy', 'readiness', 'development', 'draw', 'search', 'risk', 'threat', 'resource', 'followup', 'combo')
    decks = sorted({deck for pair in config.pairs for deck in pair})
    for _ in range(100):
        candidate = json.loads(json.dumps(parent))
        for factor in rng.sample(factors, 2):
            candidate['common'][factor] = max(25, min(250, candidate['common'][factor]+rng.choice((-50, -25, 25, 50))))
        feature = rng.choice(sorted(EXTRA_CODES))
        candidate['common'][feature] = max(0, min(300, candidate['common'][feature]+rng.choice((25, 50, 75))))
        deck = rng.choice(decks)
        factor = rng.choice(factors)
        overrides = candidate['decks'].setdefault(deck, {})
        overrides[factor] = max(25, min(250, overrides.get(factor, candidate['common'][factor])+rng.choice((-50, 50))))
        version = version_id(candidate)
        if version not in excluded and candidate != parent:
            return register_parameters(candidate)
    raise ValueError('重複しない評価設定を生成できません')


def group_summary(records):
    wins = sum(r['completed'] and r['winner'] == r['side'] for r in records)
    draws = sum(r['completed'] and r['winner'] is None for r in records)
    incomplete = sum(not r['completed'] for r in records)
    attacks = [r['first_attack'] for r in records if r['first_attack'] is not None]
    size = len(records)
    # The objective is actual game wins / scheduled games; unfinished runs
    # receive no win credit and separately invalidate promotion eligibility.
    return {'games': size, 'wins': wins, 'losses': size-wins-draws-incomplete, 'draws': draws, 'incomplete': incomplete,
            'win_rate': wins/size if size else None, 'mean_first_attack_turn': mean(attacks) if attacks else None,
            'attack_observed': len(attacks)}


def evaluation_summary(records):
    return {'overall': group_summary(records),
            'by_opponent': {opp: group_summary([r for r in records if r['opponent'] == opp]) for opp in (CURRENT, BASELINE)},
            'by_deck': {deck: group_summary([r for r in records if r['decks'][r['side']] == deck]) for deck in sorted({r['decks'][r['side']] for r in records})},
            'by_first': {'first': group_summary([r for r in records if r['first'] == r['side']]),
                         'second': group_summary([r for r in records if r['first'] != r['side']])}}


class OptimizationPaused(Exception):
    pass


def evaluate(snapshot, version, split, pairs, directory, label, workers, stop_requested=None, progress=None):
    records = []
    for opponent in (CURRENT, BASELINE):
        for side in (0, 1):
            if stop_requested and stop_requested():
                raise OptimizationPaused()
            versions = (version, opponent) if side == 0 else (opponent, version)
            path = directory/f'{label}-{opponent}-p{side+1}.ptcgbatch.sqlite3'
            config = BatchConfig(len(pairs)*2*split.count, pairs, versions, split.start)
            summary = run_batch(snapshot, config, path, workers=workers, stop_requested=stop_requested)
            if summary['status'] != 'finished':
                raise OptimizationPaused()
            with closing(sqlite3.connect(path)) as db:
                for (text,) in db.execute('SELECT report FROM results ORDER BY id'):
                    result = json.loads(text)
                    records.append({'opponent': opponent, 'side': side, 'decks': result['decks'], 'seed': result['seed'], 'first': result['first'],
                                    'completed': result['completed'], 'winner': result['winner'], 'reason': result['reason'],
                                    'state_hash': result['state_hash'], 'first_attack': result.get('first_attack', [None, None])[side]})
            if progress:
                progress(f'{label} vs {opponent} P{side+1}: {summary["processed"]}/{summary["requested"]}')
    return {'version': version, 'split': asdict(split), 'summary': evaluation_summary(records), 'records': records}


def condition(record):
    return (record['opponent'], tuple(record['decks']), record['seed'], record['first'], record['side'])


def win(record):
    return int(record['completed'] and record['winner'] == record['side'])


def compare_results(candidate, control):
    left = {condition(r): r for r in candidate['records']}
    right = {condition(r): r for r in control['records']}
    if len(left) != len(candidate['records']) or len(right) != len(control['records']) or left.keys() != right.keys():
        raise ValueError('比較条件が一致しません')
    clusters = defaultdict(list)
    deck_deltas, opponent_deltas = defaultdict(list), defaultdict(list)
    for key, record in left.items():
        delta = win(record)-win(right[key])
        clusters[record['seed']].append(delta)
        deck_deltas[record['decks'][record['side']]].append(delta)
        opponent_deltas[record['opponent']].append(delta)
    seed_means = [mean(values) for _, values in sorted(clusters.items())]
    delta = mean(seed_means)
    rng = Random(91217)
    bootstrap = sorted(mean(rng.choices(seed_means, k=len(seed_means))) for _ in range(2000)) if len(seed_means) >= 2 else []
    interval = [bootstrap[49], bootstrap[1949]] if bootstrap else None
    return {'paired_games': len(left), 'seed_clusters': len(seed_means), 'win_rate_delta': delta,
            'paired_seed_bootstrap_95': interval, 'by_deck_delta': {k: mean(v) for k, v in deck_deltas.items()},
            'by_opponent_delta': {k: mean(v) for k, v in opponent_deltas.items()}}


def rank(evaluation):
    summary = evaluation['summary']['overall']
    return (-summary['incomplete'], summary['win_rate'])


def promotion_checks(validation, final, validation_control, final_control):
    comparison = final['comparison']
    interval = comparison['paired_seed_bootstrap_95']
    return {'all_complete': all(r['summary']['overall']['incomplete'] == 0 for r in (validation, final, validation_control, final_control)),
            'validation_improved': validation['comparison']['win_rate_delta'] > 0,
            'final_interval_above_zero': bool(interval and interval[0] > 0),
            'beats_current': final['summary']['by_opponent'][CURRENT]['win_rate'] > .5,
            'baseline_not_regressed': comparison['by_opponent_delta'][BASELINE] >= 0,
            'no_large_deck_regression': min(comparison['by_deck_delta'].values()) >= -.10}


def report_view(manifest):
    def small(evaluation):
        return {k: v for k, v in evaluation.items() if k != 'records'} if evaluation else None
    return {'schema_version': manifest['schema_version'], 'identity': manifest['identity'], 'environment': manifest['environment'],
            'status': manifest['status'], 'training_control': small(manifest.get('training_control')),
            'trials': [{**{k: v for k, v in trial.items() if k != 'evaluation'}, 'evaluation': small(trial['evaluation'])} for trial in manifest['trials']],
            'validation_control': small(manifest.get('validation_control')),
            'validation': [small(item) for item in manifest['validation']], 'selected': manifest.get('selected'),
            'final_control': small(manifest.get('final_control')), 'final': small(manifest.get('final')),
            'decision': manifest.get('decision')}


def run_optimization(snapshot, directory, config=OptimizationConfig(), *, workers=8, progress=None, stop_requested=None, trial_limit=None):
    config.validate()
    if trial_limit is not None and (type(trial_limit) is not int or trial_limit < 1):
        raise ValueError('今回の探索試行上限は1以上です')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory/'optimization-state.json'
    identity = {'config': asdict(config), 'snapshot_hash': snapshot.content_hash, 'engine_version': ENGINE_VERSION,
                'card_effect_revision': CARD_EFFECT_REVISION, 'base_fingerprint': base_fingerprint(), 'fixed_opponents': [CURRENT, BASELINE]}
    with run_lock(directory/'optimization-state'):
        if path.exists():
            manifest = json.loads(path.read_text(encoding='utf-8'))
            if manifest.get('schema_version') != 's9-optimization-1' or content_hash(manifest['identity']) != content_hash(identity):
                raise ValueError('保存済み探索条件が一致しません')
        else:
            manifest = {'schema_version': 's9-optimization-1', 'identity': identity, 'environment': environment_metadata(),
                        'status': 'ready', 'trials': [], 'validation': []}
        def save():
            write_json(path, manifest)
            write_json(directory/'optimization-result.json', report_view(manifest))
        def execute(version, split, label):
            if progress:
                progress(f'開始 {label}: {version}')
            result = evaluate(snapshot, version, split, config.pairs, directory, label, workers, stop_requested, progress)
            if progress:
                progress(f'完了 {label}: {result["summary"]["overall"]["win_rate"]:.1%}')
            return result
        if manifest['status'] == 'finished':
            return report_view(manifest)
        manifest['status'] = 'running'
        save()
        try:
            if 'training_control' not in manifest:
                manifest['training_control'] = execute(CURRENT, config.train, 'train-control')
                save()
            initial_count = len(manifest['trials'])
            while len(manifest['trials']) < config.trials:
                if trial_limit is not None and len(manifest['trials'])-initial_count >= trial_limit:
                    raise OptimizationPaused()
                index = len(manifest['trials'])
                generation = index//config.generation_size
                previous = [t for t in manifest['trials'] if t['generation'] < generation]
                parent = max(previous, key=lambda t: rank(t['evaluation']))['version'] if previous else CURRENT
                version = mutation(parent, index, config, {t['version'] for t in manifest['trials']})
                evaluation = execute(version, config.train, f'train-{index+1:03}')
                manifest['trials'].append({'trial': index+1, 'generation': generation, 'parent': parent, 'version': version,
                                           'parameters': load_version(version)['parameters'], 'evaluation': evaluation,
                                           'comparison': compare_results(evaluation, manifest['training_control'])})
                save()
            if 'validation_control' not in manifest:
                manifest['validation_control'] = execute(CURRENT, config.validation, 'validation-control')
                save()
            finalists = sorted(manifest['trials'], key=lambda t: rank(t['evaluation']), reverse=True)[:2]
            for trial in finalists:
                version = trial['version']
                if any(item['version'] == version for item in manifest['validation']):
                    continue
                result = execute(version, config.validation, f'validation-{trial["trial"]:03}')
                result['comparison'] = compare_results(result, manifest['validation_control'])
                manifest['validation'].append(result)
                save()
            if not manifest.get('selected'):
                selected = max(manifest['validation'], key=rank)
                manifest['selected'] = selected['version']
                # Selection is committed before any final-evaluation job runs.
                save()
            if 'final_control' not in manifest:
                manifest['final_control'] = execute(CURRENT, config.final, 'final-control')
                save()
            if 'final' not in manifest:
                result = execute(manifest['selected'], config.final, 'final-selected')
                result['comparison'] = compare_results(result, manifest['final_control'])
                manifest['final'] = result
                save()
            validation = next(v for v in manifest['validation'] if v['version'] == manifest['selected'])
            final = manifest['final']
            checks = promotion_checks(validation, final, manifest['validation_control'], manifest['final_control'])
            manifest['decision'] = {'eligible_for_review': all(checks.values()), 'checks': checks, 'formal_adoption': False,
                                    'candidate': manifest['selected'], 'reference': CURRENT}
            manifest['status'] = 'finished'
        except (OptimizationPaused, KeyboardInterrupt):
            manifest['status'] = 'paused'
        except Exception:
            manifest['status'] = 'error'
            save()
            raise
        save()
        return report_view(manifest)


def compose_from_training(training_control, trials):
    """Choose each deck's best training-only setting, with a neutral fallback."""
    parameters = default_parameters()
    sources = {}
    for deck, baseline in training_control['summary']['by_deck'].items():
        winner, best = CURRENT, baseline['win_rate']
        for trial in trials:
            measured = trial['evaluation']['summary']['by_deck'][deck]
            if not measured['incomplete'] and measured['win_rate'] > best:
                winner, best = trial['version'], measured['win_rate']
        sources[deck] = {'version': winner, 'training_win_rate': best, 'control_win_rate': baseline['win_rate']}
        if winner != CURRENT:
            effective = effective_weights(load_version(winner)['parameters'], deck)
            overrides = {name: weight for name, weight in effective.items() if parameters['common'][name] != weight}
            if overrides:
                parameters['decks'][deck] = overrides
    return register_parameters(parameters), parameters, sources


def run_composition(snapshot, source_directory, directory, validation=SeedRange(25000, 5), final=SeedRange(35000, 8), *, workers=8, progress=None, stop_requested=None):
    source_path = Path(source_directory)/'optimization-state.json'
    source = json.loads(source_path.read_text(encoding='utf-8'))
    identity = source['identity']
    if identity['snapshot_hash'] != snapshot.content_hash or identity['card_effect_revision'] != CARD_EFFECT_REVISION or identity['base_fingerprint'] != base_fingerprint():
        raise ValueError('元の探索条件が現在のデータ・AI・ルールと一致しません')
    for split in (validation, final):
        if split.count < 1:
            raise ValueError('評価seed数は1以上です')
    used = [SeedRange(**identity['config'][name]) for name in ('train', 'validation', 'final')]
    for a, b in [(validation, final), *((split, prior) for split in (validation, final) for prior in used)]:
        if max(a.start, b.start) < min(a.start+a.count, b.start+b.count):
            raise ValueError('追加探索の検証・最終評価seedを既存評価と分離してください')
    version, parameters, sources = compose_from_training(source['training_control'], source['trials'])
    pairs = tuple(tuple(pair) for pair in identity['config']['pairs'])
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory/'composition-state.json'
    settings = {'source_training_identity': identity, 'version': version, 'parameters': parameters, 'sources': sources,
                'validation': asdict(validation), 'final': asdict(final)}
    with run_lock(directory/'composition-state'):
        if path.exists():
            manifest = json.loads(path.read_text(encoding='utf-8'))
            if content_hash(manifest['settings']) != content_hash(settings):
                raise ValueError('保存済みデッキ別探索条件が一致しません')
        else:
            manifest = {'schema_version': 's9-composition-1', 'settings': settings, 'status': 'ready', 'environment': environment_metadata()}
        def report():
            return {key: ({k: v for k, v in value.items() if k != 'records'} if key in ('validation_control', 'validation', 'final_control', 'final') else value)
                    for key, value in manifest.items()}
        def save():
            write_json(path, manifest)
            write_json(directory/'composition-result.json', report())
        if manifest['status'] == 'finished':
            return report()
        manifest['status'] = 'running'
        save()
        try:
            for label, candidate, split in (('validation_control', CURRENT, validation), ('validation', version, validation),
                                            ('final_control', CURRENT, final), ('final', version, final)):
                if label in manifest:
                    continue
                result = evaluate(snapshot, candidate, split, pairs, directory, label, workers, stop_requested, progress)
                if label in ('validation', 'final'):
                    result['comparison'] = compare_results(result, manifest[label+'_control'])
                manifest[label] = result
                save()
            checks = promotion_checks(manifest['validation'], manifest['final'], manifest['validation_control'], manifest['final_control'])
            manifest['decision'] = {'eligible_for_review': all(checks.values()), 'formal_adoption': False, 'checks': checks, 'candidate': version}
            manifest['status'] = 'finished'
        except (OptimizationPaused, KeyboardInterrupt):
            manifest['status'] = 'paused'
        except Exception:
            manifest['status'] = 'error'
            save()
            raise
        save()
        return report()
