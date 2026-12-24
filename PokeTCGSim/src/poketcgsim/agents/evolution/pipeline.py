"""Equal-match-budget A/B/C evolution, separate from formal AI adoption."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from poketcgsim.agents.evaluation import base_fingerprint
from poketcgsim.agents.optimize import write_json, rank, compare_results, OptimizationPaused
from poketcgsim.agents.search.config import register, fingerprint, load as load_search, version_id as search_id
from poketcgsim.agents.training import league
from poketcgsim.agents.training.pipeline import evaluate, analyze, accepted, report
from poketcgsim.agents.versions import CURRENT
from poketcgsim.replay.history import CARD_EFFECT_REVISION
from poketcgsim.simulation.batch import BatchConfig, identity, run_lock
from poketcgsim.storage.snapshot import content_hash
from .config import from_dict
from .operators import parameters, initial_pool, offspring, select_population, diversity, publication_lock

STATE = 'evolution-state.json'
RESULT = 'evolution-result.json'
SCHEMA = 's11-e-evolution-1'


def ensure_search(config):
    version = search_id(config)
    try:
        if load_search(version) == config:
            return version
    except ValueError:
        pass
    with publication_lock():
        from poketcgsim.agents.search.config import DIRECTORY
        try:
            if load_search(version) == config:
                return version
        except ValueError:
            if (DIRECTORY/f'{version}.json').exists():
                raise
        return register(config)


def read_state(directory):
    return json.loads((Path(directory)/STATE).read_text(encoding='utf-8'))


def read_config(directory):
    return from_dict(read_state(directory)['identity']['config'])


def make_identity(snapshot, config):
    config.validate()
    root = Path(__file__).parent
    legacy = [root.parent/'optimize.py', root.parent/'training/pipeline.py']
    return {'schema': SCHEMA, 'config': asdict(config), 'snapshot': snapshot.content_hash,
        'rules': CARD_EFFECT_REVISION, 'base': base_fingerprint(), 'search': fingerprint(),
        'sources': {p.name: sha256(p.read_bytes()).hexdigest() for p in root.glob('*.py')},
        'legacy_sources': {p.name: sha256(p.read_bytes()).hexdigest() for p in legacy},
        'inputs': {v: parameters(v) for v in set((config.initial_parent, *config.initial_population))},
        'batch': identity(snapshot, BatchConfig(2, config.pairs))}


def verify(state, expected):
    if state.get('schema_version') != SCHEMA or content_hash(state['identity']) != content_hash(expected):
        raise ValueError('進化学習の設定・コード・AI・ルール・レシピが一致しません')
    for version, individual in state['individuals'].items():
        if parameters(version) != individual['parameters']:
            raise ValueError('保存済み個体のパラメータが一致しません')


def run_pipeline(snapshot, directory, config, *, stop_requested=None, progress=None, generation_limit=None):
    expected = make_identity(snapshot, config)
    if generation_limit is not None and (type(generation_limit) is not int or generation_limit < 1):
        raise ValueError('世代上限は1以上です')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    stop, progress = stop_requested or (lambda: False), progress or (lambda _: None)
    with run_lock(directory/'evolution'):
        if (directory/STATE).exists():
            state = read_state(directory)
            verify(state, expected)
        else:
            initial, origins = initial_pool(config)
            fixed = league.initial(ensure_search(config.search), (config.initial_parent, *config.retained))
            fixed_opponents = league.opponents(fixed)
            for version in initial:
                if version not in fixed_opponents:
                    fixed.append(league.entry(version, 'initial-parent', -1))
            state = {'schema_version': SCHEMA, 'identity': expected, 'status': 'ready',
                'parent': config.initial_parent, 'formal_ai': CURRENT, 'formal_adoption': False,
                'initial_population': initial, 'population': [config.initial_parent] if config.mode == 'A' else initial,
                'individuals': {v: {'version': v, **origins[v],
                                   'generation': -1, 'parameters': parameters(v)} for v in initial},
                'league': fixed, 'fixed_opponents': fixed_opponents,
                'evaluations': {}, 'generations': [], 'elapsed_seconds': 0, 'no_improvement': 0}
        if state['status'] == 'finished':
            return report(state)
        base_elapsed, started = state['elapsed_seconds'], perf_counter()
        def save():
            state['elapsed_seconds'] = base_elapsed+perf_counter()-started
            write_json(directory/STATE, state)
            write_json(directory/RESULT, report(state))
            progress(report(state))
        def execute(version, split, label):
            if stop():
                raise OptimizationPaused()
            if label not in state['evaluations']:
                state['stage'] = label
                save()
                state['evaluations'][label] = evaluate(snapshot, version, split, config.pairs,
                    state['fixed_opponents'], directory, label, config, stop, progress)
                save()
            return state['evaluations'][label]
        state['status'] = 'running'
        state.pop('error', None)
        state.pop('stop_reason', None)
        completed_before = sum('decision' in g for g in state['generations'])
        save()
        try:
            for generation in range(config.generations):
                if 'frozen' in state or state['no_improvement'] >= config.patience:
                    break
                if generation < len(state['generations']) and 'decision' in state['generations'][generation]:
                    continue
                if stop() or (generation_limit is not None and generation-completed_before >= generation_limit):
                    raise OptimizationPaused()
                if generation == len(state['generations']):
                    state['generations'].append({'index': generation, 'parent': state['parent'],
                        'population_before': list(state['population']), 'children': [], 'training': {}})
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
                for i, version in enumerate(g['population_before']):
                    value = execute(version, train, prefix+f'-parent-{i}')
                    g['training'][version] = {'label': prefix+f'-parent-{i}', 'summary': value['summary']}
                def fitness(version):
                    value = state['evaluations'][g['training'][version]['label']]
                    return rank(value)
                ranked_parents = sorted(g['population_before'], key=lambda v: (fitness(v), v), reverse=True)
                for i in range(config.offspring_count):
                    if i == len(g['children']):
                        child = offspring(config, generation, i, ranked_parents, set(state['individuals']))
                        state['individuals'][child['version']] = child
                        g['children'].append(child['version'])
                        save()  # Genotype and parentage committed before its first game.
                    version = g['children'][i]
                    value = execute(version, train, prefix+f'-child-{i}')
                    g['training'][version] = {'label': prefix+f'-child-{i}', 'summary': value['summary']}
                candidates = g['population_before']+g['children']
                if len(candidates) != config.training_slots:
                    raise ValueError('学習の対戦予算が方式間で一致しません')
                if any(g['training'][v]['summary']['overall']['incomplete'] for v in candidates):
                    raise ValueError('未完了の学習対戦があります。選抜と採用を停止します')
                ranked = sorted(candidates, key=lambda v: (fitness(v), v), reverse=True)
                if 'proposal' not in g:
                    # A retains the legacy offspring-only proposal and validation-gated parent.
                    eligible = g['children'] if config.mode == 'A' else candidates
                    g['proposal'] = max(eligible, key=lambda v: (fitness(v), v))
                    g['pool_diversity'] = diversity(candidates, config.decks)
                    g['training_delta'] = compare_results(
                        state['evaluations'][g['training'][g['proposal']]['label']],
                        state['evaluations'][g['training'][g['parent']]['label']])
                    if config.mode != 'A':
                        g['population_selected'], g['selection'] = select_population(ranked, g['parent'], config)
                    save()  # Selection is frozen before independent validation.
                control = execute(g['parent'], validation, prefix+'-validation-control')
                value = execute(g['proposal'], validation, prefix+'-validation-proposal')
                g['validation'] = {'control': control['summary'], 'proposal': value['summary']}
                g['decision'] = accepted(value, control)  # Unmodified S11 gate.
                state['parent'] = g['proposal'] if g['decision']['accepted_for_training'] else g['parent']
                state['no_improvement'] = 0 if g['decision']['accepted_for_training'] else state['no_improvement']+1
                if config.mode == 'A':
                    g['population_selected'] = [state['parent']]
                    g['selection'] = {'kind': 'legacy-validation-gated', 'elites': [state['parent']],
                        'diversity': diversity([state['parent']], config.decks)}
                state['population'] = list(g['population_selected'])
                g['diversity'] = diversity(state['population'], config.decks)
                for version in g['children']:
                    league.retain(state['league'], version, generation, version in state['population'])
                save()
            if 'frozen' not in state:
                last = state['generations'][-1]
                state['frozen'] = {'version': last['proposal'], 'validated_parent': state['parent'],
                    'validation_accepted': last['decision']['accepted_for_training'],
                    'selection': 'last generation training proposal; no final-data selection'}
                save()
            control = execute(CURRENT, config.final, 'final-control')
            value = execute(state['frozen']['version'], config.final, 'final-proposal')
            state['final_assessment'] = accepted(value, control)
            state['final_assessment']['candidate'] = state['frozen']['version']
            state['final_assessment']['validation_accepted'] = state['frozen']['validation_accepted']
            state['status'] = 'finished'
        except (OptimizationPaused, KeyboardInterrupt):
            state['status'] = 'paused'
        except Exception as exc:
            state['status'] = 'error'
            state['error'] = f'{type(exc).__name__}: {exc}'
            save()
            raise
        save()
        return report(state)
