"""Content-addressed fixed S11-H candidates; retained base source bytes untouched."""
from functools import lru_cache
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from random import Random

from poketcgsim.agents import policy as base
from poketcgsim.agents.evaluation import base_fingerprint, cached_parameters, choose_weighted
from poketcgsim.domain.game import Action
from poketcgsim.storage.snapshot import content_hash

from .features import NAMES, features

BASES = ('s6-heuristic-2', 's9-8ba8620b63aa239f')


@lru_cache(maxsize=1)
def fingerprint():
    return content_hash({'base': base_fingerprint(), 'sources': {
        p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(Path(__file__).parent.glob('*.py'))}})


def config(base_version):
    if base_version not in BASES:
        raise ValueError('S11-Hは固定された基準AIだけを使用します')
    parameters = deepcopy(cached_parameters(base_version)) if base_version.startswith('s9-') else None
    return {'schema': 's11-h-tactical-1', 'base_version': base_version, 'base_parameters': parameters,
            'source': fingerprint(), 'optimized': False}


def version_for(base_version):
    return 's11h-'+content_hash(config(base_version)).split(':')[1][:16]


def available():
    versions = []
    for v in BASES:
        try:
            versions.append(version_for(v))
        except ValueError:
            pass
    return tuple(versions)


def load(version):
    for v in BASES:
        try:
            if version == version_for(v):
                return config(v)
        except ValueError:
            continue
    raise ValueError('S11-H候補の版または基準AIが一致しません')


def choose(obs, deck_id, strategy, seed, candidate):
    if candidate != config(candidate['base_version']):
        raise ValueError('S11-H候補の設定が一致しません')
    if candidate['base_parameters'] is None:
        original = base.choose(obs, deck_id, strategy, seed)
    else:
        original = choose_weighted(obs, deck_id, strategy, seed, candidate['base_parameters'])
    if strategy == 'random':
        return original
    evaluator = base.Heuristic(obs, deck_id, strategy)
    candidates = tuple(base.Evaluation(c.action, c.factors+features(evaluator, c.action)) for c in original.candidates)
    wins = [i for i, c in enumerate(original.candidates) if any(f.code == 'win' and f.value >= 500 for f in c.factors)]
    safe = [i for i, c in enumerate(original.candidates) if not any(f.code == 'risk' and f.value <= -500 for f in c.factors)]
    eligible = wins or safe or list(range(len(candidates)))
    best = max(candidates[i].score for i in eligible)
    tied = [i for i in eligible if candidates[i].score == best]
    rng = Random(f'{seed}:{obs["player"]}:{obs["step"]}')
    return base.Decision(rng.choice(tied), candidates)


def from_document(document):
    """Same validation as retained parser, extended only for explicit H factors."""
    candidates = []
    for c in document['candidates']:
        a = c['action']
        factors = tuple(base.Factor(f['code'], f['value']) for f in c['factors'])
        if any(f.code not in (base.REASON_NAMES | NAMES) or type(f.value) is not int for f in factors):
            raise ValueError('S11-H判断の評価項目が不正です')
        entry = base.Evaluation(Action(a['actor'], a['kind'], a['target'], a['card'], tuple(a['payment'])), factors)
        if entry.score != c['score']:
            raise ValueError('S11-H判断のスコアが一致しません')
        candidates.append(entry)
    index = document['selected_index']
    if type(index) is not int or not 0 <= index < len(candidates):
        raise ValueError('S11-H判断の採用手が不正です')
    return base.Decision(index, tuple(candidates))
