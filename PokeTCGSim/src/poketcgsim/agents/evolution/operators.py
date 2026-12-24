"""Deterministic, bounded crossover and diversity over approved S9 weights."""
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from itertools import combinations
from math import log2
from random import Random
from statistics import mean
from time import sleep

from poketcgsim.agents.evaluation import (default_parameters, load_version, effective_weights,
    validate_parameters, register_parameters, EXTRA_CODES)
from poketcgsim.agents.optimize import mutation, OptimizationConfig
from poketcgsim.agents.versions import CURRENT
from poketcgsim.storage.snapshot import content_hash
from poketcgsim.simulation.batch import run_lock


@contextmanager
def publication_lock():
    # Serialize creation only. Existing content-addressed profiles are immutable.
    from poketcgsim.agents import evaluation
    evaluation.DIRECTORY.mkdir(parents=True, exist_ok=True)
    for _ in range(100):
        lock = run_lock(evaluation.DIRECTORY/'s11-e-publication')
        try:
            lock.__enter__()
        except ValueError:
            sleep(.05)
            continue
        try:
            yield
        finally:
            lock.__exit__(None, None, None)
        return
    raise ValueError('AI設定の発行が混雑しています。保存状態から再開してください')


def register_profile(document):
    with publication_lock():
        return register_parameters(document)


def mutate(parent, trial, settings, excluded):
    with publication_lock():
        return mutation(parent, trial, settings, excluded)


def parameters(version):
    return default_parameters() if version == CURRENT else load_version(version)['parameters']


def genes(document, decks):
    names = sorted(document['common'])
    blocks = [document['common']]+[effective_weights(document, d) for d in sorted(decks)]
    return tuple((name, block[name]) for block in blocks for name in names)


def phenotype(version, decks):
    return content_hash(genes(parameters(version), decks))


def distance(a, b, decks):
    x, y = genes(parameters(a), decks), genes(parameters(b), decks)
    return mean(abs(v-w)/(300 if name in EXTRA_CODES else 225) for (name, v), (_, w) in zip(x, y))


def diversity(versions, decks):
    pairs = [distance(a, b, decks) for a, b in combinations(versions, 2)]
    values = [genes(parameters(v), decks) for v in versions]
    entropy = []
    if len(values) > 1:
        for column in zip(*values):
            frequencies = Counter(value for _, value in column)
            entropy.append(-sum((n/len(values))*log2(n/len(values)) for n in frequencies.values())/log2(len(values)))
    return {'size': len(versions), 'unique_genotypes': len(set(versions)),
        'unique_phenotypes': len({phenotype(v, decks) for v in versions}),
        'minimum_distance': min(pairs) if pairs else 0,
        'mean_distance': mean(pairs) if pairs else 0,
        'mean_allele_entropy': mean(entropy) if entropy else 0}


def crossover(left, right, decks, kind, seed):
    """Use effective deck blocks so absent overrides have unambiguous genes."""
    validate_parameters(left)
    validate_parameters(right)
    if kind not in ('uniform', 'block'):
        raise ValueError('未対応の交叉方式です')
    rng = Random(seed)
    child = default_parameters()
    donors = {}
    contribution = Counter()
    all_decks = sorted(set(decks) | set(left['decks']) | set(right['decks']))
    for block in (None, *all_decks):
        a = left['common'] if block is None else effective_weights(left, block)
        b = right['common'] if block is None else effective_weights(right, block)
        whole = rng.randrange(2) if kind == 'block' else None
        mask = {name: (whole if whole is not None else rng.randrange(2)) for name in sorted(a)}
        weights = {name: (a if donor == 0 else b)[name] for name, donor in mask.items()}
        contribution.update(mask.values())
        donors['common' if block is None else block] = mask if kind == 'uniform' else whole
        if block is None:
            child['common'] = weights
        else:
            overrides = {name: value for name, value in weights.items() if child['common'][name] != value}
            if overrides:
                child['decks'][block] = overrides
    return validate_parameters(child), {'kind': kind, 'seed': seed, 'donors': donors,
        'parent_gene_counts': [contribution[0], contribution[1]]}


def initial_pool(config):
    pool, origins = [], {}
    offered = tuple(dict.fromkeys((config.initial_parent, *config.initial_population)))
    for version in offered:
        if phenotype(version, config.decks) not in {phenotype(v, config.decks) for v in pool}:
            pool.append(version)
            origins[version] = {'origin': 'reused', 'parents': []}
    # Choose the available archive by distance, independently of fitness/final data.
    chosen = [config.initial_parent]
    while len(chosen) < min(config.population_size, len(pool)):
        remaining = [v for v in pool if v not in chosen]
        chosen.append(max(remaining, key=lambda v: (min(distance(v, s, config.decks) for s in chosen), v)))
    settings = OptimizationConfig(pairs=config.pairs, optimizer_seed=config.optimizer_seed)
    attempt = 0
    while len(chosen) < config.population_size:
        if attempt >= 256:
            raise ValueError('多様な初期集団を生成できません')
        version = mutate(config.initial_parent, 100000+attempt, settings, set(chosen))
        attempt += 1
        if phenotype(version, config.decks) in {phenotype(v, config.decks) for v in chosen}:
            continue
        chosen.append(version)
        origins[version] = {'origin': 'seeded-mutation', 'parents': [config.initial_parent],
                            'mutation_trial': 100000+attempt-1, 'optimizer_seed': config.optimizer_seed}
    return chosen, {v: origins[v] for v in chosen}


def offspring(config, generation, index, ranked_parents, excluded):
    excluded_phenotypes = {phenotype(v, config.decks) for v in excluded}
    settings = OptimizationConfig(pairs=config.pairs, optimizer_seed=config.optimizer_seed)
    for attempt in range(256):
        token = f'{config.optimizer_seed}:{generation}:{index}:{attempt}'
        rng = Random('parents:'+token)
        def tournament(options):
            sampled = rng.sample(options, min(2, len(options)))
            return min(sampled, key=ranked_parents.index)
        first = ranked_parents[0] if config.mode == 'A' else tournament(ranked_parents)
        second = None
        used = config.mode == 'C' and Random('cross:'+token).randrange(100) < config.crossover_rate
        base = first
        trace = None
        if used:
            second = tournament([v for v in ranked_parents if v != first])
            kind = config.crossover_kind
            if kind == 'mixed':
                kind = ('uniform', 'block')[(generation*config.offspring_count+index) % 2]
            document, trace = crossover(parameters(first), parameters(second), config.decks, kind, 'genes:'+token)
            base = register_profile(document)
        # The original S9 mutation operator, with an independent deterministic stream.
        trial = (generation*config.offspring_count+index)*256+attempt
        version = mutate(base, trial, settings, set(excluded))
        if phenotype(version, config.decks) in excluded_phenotypes:
            continue
        return {'version': version, 'parents': [first] if second is None else [first, second],
            'generation': generation, 'index': index, 'attempt': attempt, 'crossover': trace,
            'crossover_base': base if used else None,
            'crossover_distance': distance(base, first, config.decks) if used else 0, 'mutation_trial': trial,
            'parameters': deepcopy(parameters(version))}
    raise ValueError('重複しない子個体を生成できません')


def select_population(ranked, anchor, config):
    chosen = list(ranked[:config.elites])
    if anchor not in chosen:
        chosen.append(anchor)
    elite_versions = list(ranked[:config.elites])
    relaxed = 0
    while len(chosen) < config.population_size:
        options = [v for v in ranked if v not in chosen and
                   phenotype(v, config.decks) not in {phenotype(s, config.decks) for s in chosen}]
        if not options:
            raise ValueError('異なる個体が不足しています')
        threshold = config.diversity_threshold/1000
        suitable = [v for v in options if min(distance(v, s, config.decks) for s in chosen) >= threshold]
        if suitable:
            chosen.append(suitable[0])
        else:
            chosen.append(max(options, key=lambda v: (min(distance(v, s, config.decks) for s in chosen), -ranked.index(v))))
            relaxed += 1
    return chosen, {'elites': elite_versions, 'anchor': anchor, 'threshold_relaxations': relaxed,
                    'diversity': diversity(chosen, config.decks)}
