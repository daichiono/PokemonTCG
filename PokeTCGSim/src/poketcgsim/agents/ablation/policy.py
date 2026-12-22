"""Immutable per-feature multipliers; the H feature formulas remain untouched."""
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile

from poketcgsim.agents import evaluation, policy
from poketcgsim.agents.tactical.features import NAMES, features
from poketcgsim.agents.tactical.policy import config as h_config, fingerprint as h_fingerprint
from poketcgsim.storage.snapshot import content_hash, unique_pairs

SCHEMA = 's11-i1-multipliers-1'
CODES = tuple(NAMES)
GROUPS = {'A': ('post_energy', 'route_preservation', 'real_followup', 'copy_route'),
          'B': ('public_bomb', 'public_acceleration', 'bomb_sequence'),
          'C': ('deck_horizon', 'disruption_exit')}


@lru_cache(maxsize=1)
def fingerprint():
    return content_hash({'frozen_h': h_fingerprint(), 'sources': {
        p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(Path(__file__).parent.glob('*.py'))}})


def settings(base_version='s9-8ba8620b63aa239f', common=100, overrides=None):
    weights = {k: common for k in CODES}
    if overrides:
        if not set(overrides) <= set(CODES):
            raise ValueError('Unknown H feature')
        weights.update(overrides)
    d = {'schema': SCHEMA, 'base': h_config(base_version), 'multipliers': weights,
         'safety': 'fixed-H-win-and-fatal-bomb', 'source': fingerprint()}
    return validate(d)


def validate(d):
    if (set(d) != {'schema', 'base', 'multipliers', 'safety', 'source'} or d['schema'] != SCHEMA
            or d['base'] != h_config(d['base']['base_version']) or d['source'] != fingerprint()
            or d['safety'] != 'fixed-H-win-and-fatal-bomb' or set(d['multipliers']) != set(CODES)):
        raise ValueError('S11-I1 settings/source/base mismatch')
    if any(type(v) is not int or not 0 <= v <= 150 for v in d['multipliers'].values()):
        raise ValueError('Multipliers must be integer percentages 0..150')
    return d


def version_id(d):
    validate(d)
    return 's11i-'+content_hash(d).split(':')[1][:16]


def register(d):
    v = version_id(d)
    directory = evaluation.DIRECTORY
    directory.mkdir(parents=True, exist_ok=True)
    target = directory/f'{v}.json'
    document = {'version': v, 'settings': deepcopy(d)}
    if target.exists():
        if load(v) != d:
            raise ValueError('Existing immutable version differs')
        return v
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=directory, delete=False) as f:
        temporary = Path(f.name)
        json.dump(document, f, ensure_ascii=False, indent=2, allow_nan=False)
    temporary.replace(target)
    return v


@lru_cache(maxsize=256)
def _load(v):
    if not isinstance(v, str) or len(v) != 21 or not v.startswith('s11i-') or any(c not in '0123456789abcdef' for c in v[5:]):
        raise ValueError('Invalid I1 version')
    try:
        d = json.loads((evaluation.DIRECTORY/f'{v}.json').read_text(encoding='utf-8'), object_pairs_hook=unique_pairs)
        if set(d) != {'version', 'settings'} or d['version'] != v or version_id(d['settings']) != v:
            raise ValueError('I1 immutable settings mismatch')
        return d['settings']
    except (OSError, KeyError, TypeError) as exc:
        raise ValueError('I1 settings missing or invalid') from exc


def load(v):
    return deepcopy(_load(v))


load.cache_clear = _load.cache_clear


def available():
    result = []
    for p in sorted(evaluation.DIRECTORY.glob('s11i-*.json')):
        try:
            load(p.stem)
            result.append(p.stem)
        except ValueError:
            continue
    return tuple(result)


def base_decision(obs, deck_id, strategy, seed, d):
    h = d['base']
    return (policy.choose(obs, deck_id, strategy, seed) if h['base_parameters'] is None else
            evaluation.choose_weighted(obs, deck_id, strategy, seed, h['base_parameters']))


def choose(obs, deck_id, strategy, seed, d):
    original = base_decision(obs, deck_id, strategy, seed, d)
    if strategy == 'random':
        return original
    e = policy.Heuristic(obs, deck_id, strategy)
    weights = d['multipliers']
    candidates = tuple(policy.Evaluation(c.action, c.factors+tuple(
        policy.Factor(f.code, evaluation.scale(f.value, weights[f.code]))
        for f in features(e, c.action) if weights[f.code])) for c in original.candidates)
    # Intentionally identical to H. These guards cannot be disabled or fitted.
    wins = [i for i, c in enumerate(original.candidates) if any(f.code == 'win' and f.value >= 500 for f in c.factors)]
    safe = [i for i, c in enumerate(original.candidates) if not any(f.code == 'risk' and f.value <= -500 for f in c.factors)]
    eligible = wins or safe or list(range(len(candidates)))
    best = max(candidates[i].score for i in eligible)
    tied = [i for i in eligible if candidates[i].score == best]
    rng = Random(f'{seed}:{obs["player"]}:{obs["step"]}')
    return policy.Decision(rng.choice(tied), candidates)
