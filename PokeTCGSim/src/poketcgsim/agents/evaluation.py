"""S9 parameterised priorities over the approved S6 observation-only evaluator."""
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
import json
import os
from pathlib import Path
from random import Random
import re
from tempfile import NamedTemporaryFile

from poketcgsim.agents import policy
from poketcgsim.agents.common_strategy import attack_needed, selected_attack, threatened
from poketcgsim.effects.bomb import BOMB
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, content_hash, unique_pairs


DIRECTORY = DEFAULT_SCHEMAS.parents[1]/'PokeTCGSim/data/ai_versions'
SCHEMA = 's9-evaluation-1'
VERSION_NAME = re.compile(r's9-[0-9a-f]{16}\Z')
EXTRA_CODES = frozenset(('hp', 'turns_to_attack', 'hand_value', 'continuity', 'prize_balance', 'evolution_progress'))
DEFAULTS = json.loads(files(__package__).joinpath('evaluation_defaults.json').read_text(encoding='utf-8'))


def default_parameters():
    return deepcopy(DEFAULTS)


def validate_parameters(parameters):
    if not isinstance(parameters, dict) or set(parameters) != {'schema_version', 'base_ai_version', 'common', 'decks'}:
        raise ValueError('評価設定の形式が不正です')
    if parameters['schema_version'] != SCHEMA or parameters['base_ai_version'] != policy.AI_VERSION:
        raise ValueError('評価設定の基準AI版が一致しません')
    common, decks = parameters['common'], parameters['decks']
    if not isinstance(common, dict) or set(common) != set(DEFAULTS['common']) or not isinstance(decks, dict):
        raise ValueError('共通評価項目が不足しています')
    def weights(values):
        if not isinstance(values, dict) or not set(values) <= set(DEFAULTS['common']):
            raise ValueError('未対応の評価項目です')
        for name, weight in values.items():
            low, high = (0, 300) if name in EXTRA_CODES else (25, 250)
            if type(weight) is not int or not low <= weight <= high:
                raise ValueError(f'評価重み {name} は {low}〜{high} の整数を指定してください')
    weights(common)
    for deck, overrides in decks.items():
        if not isinstance(deck, str) or not deck:
            raise ValueError('デッキ設定IDが不正です')
        weights(overrides)
    return parameters


@lru_cache(maxsize=1)
def base_fingerprint():
    root = Path(__file__).resolve().parent
    paths = [root/name for name in ('policy.py', 'common_strategy.py', 'deck_strategy.py', 'profiles.py', 'deck_profiles.json', 'observation.py', 'evaluation.py', 'evaluation_defaults.json')]
    paths += sorted((root/'strategies').glob('*.py'))
    return content_hash({p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest() for p in paths})


def version_id(parameters):
    validate_parameters(parameters)
    return 's9-'+content_hash({'parameters': parameters, 'base_fingerprint': base_fingerprint()}).split(':')[1][:16]


def register_parameters(parameters):
    version = version_id(parameters)
    document = {'version': version, 'base_fingerprint': base_fingerprint(), 'parameters': parameters}
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    path = DIRECTORY/f'{version}.json'
    if path.exists():
        if load_version(version) != document:
            raise ValueError('既存AI版と評価設定が一致しません')
        return version
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=DIRECTORY, suffix='.tmp', delete=False) as file:
            temporary = Path(file.name)
            json.dump(document, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
    return version


def list_versions():
    return tuple(sorted(path.stem for path in DIRECTORY.glob('s9-*.json') if VERSION_NAME.fullmatch(path.stem)))


def load_version(version):
    if not isinstance(version, str) or not VERSION_NAME.fullmatch(version):
        raise ValueError('評価AI版が不正です')
    try:
        with (DIRECTORY/f'{version}.json').open(encoding='utf-8') as file:
            document = json.load(file, object_pairs_hook=unique_pairs)
        if set(document) != {'version', 'base_fingerprint', 'parameters'} or document['version'] != version or document['base_fingerprint'] != base_fingerprint() or version_id(document['parameters']) != version:
            raise ValueError('評価AI版の内容または基準ソースが一致しません')
    except (OSError, KeyError, TypeError) as exc:
        raise ValueError('評価AI設定が見つからないか不正です') from exc
    return document


@lru_cache(maxsize=128)
def cached_parameters(version):
    return load_version(version)['parameters']


def effective_weights(parameters, deck_id):
    return {**parameters['common'], **parameters['decks'].get(deck_id, {})}


def scale(value, weight):
    magnitude = (abs(value)*weight+50)//100
    return magnitude if value >= 0 else -magnitude


def extra_factors(evaluator, action, weights):
    e = evaluator
    kind = action.kind
    target = e.pokemon(action.target, e.field)
    card = e.definition(action.card)
    scores = []

    def add(code, value):
        if weights[code] and value:
            contribution = scale(int(value), weights[code])
            if contribution:
                scores.append(policy.Factor(code, contribution))

    if target and kind in ('switch', 'retreat', 'surfing_beach', 'promote', 'bomb_promote', 'prime_switch'):
        if e.active and target != e.active:
            add('hp', (e.remaining_hp(target)-e.remaining_hp(e.active))//5)
        needed = attack_needed(e, target)
        if needed != 99:
            add('turns_to_attack', max(-30, 30-15*needed))
    if target and kind in ('attach', 'akamatsu_attach', 'wonder_patch', 'golden_flame', 'energy_switch'):
        energy = action.payment[-1] if kind in ('wonder_patch', 'golden_flame', 'energy_switch') and action.payment else action.card
        gain = e.energy_gain(target, energy)
        needed = attack_needed(e, target)
        if gain:
            add('turns_to_attack', 35 if needed <= gain else 15)
            if target != e.active and not any(p != e.active and attack_needed(e, p) == 0 for p in e.field):
                add('continuity', 30)
            if target == e.active and threatened(e, target) and needed > gain:
                add('continuity', -35)
    if kind in ('evolve', 'rare_candy') and target:
        evolved = e.definition(action.payment[0]) if kind == 'rare_candy' else card
        if evolved:
            add('hp', max(0, evolved.hp-e.definition(target.stack[-1]).hp)//5)
            add('evolution_progress', 25)
    if kind in ('setup_active', 'bench', 'poffin_search', 'ultra_search', 'pokepad_search') and card:
        if card.id.removeprefix('official:') in e.profile['future']:
            add('evolution_progress', 20)
        if kind.endswith('_search'):
            add('hand_value', e.card_value(action.card)//3)
    if kind == 'ultra_ball':
        add('hand_value', -sum(e.card_value(c) for c in action.payment)//3)
    if kind in ('attack', 'copy_attack') and e.enemy and e.active:
        attack = selected_attack(e, action)
        damage, _ = e.attack_estimate(e.active, attack, e.enemy)
        if damage >= e.remaining_hp(e.enemy):
            add('prize_balance', 25*e.definition(e.enemy.stack[-1]).prizes)
    if kind == 'bomb':
        source, enemy = e.pokemon(action.card, e.field), e.pokemon(action.target, e.opposing)
        if source and enemy:
            definition = e.definition(source.stack[-1])
            if BOMB.get(definition.id, 0) >= e.remaining_hp(enemy):
                add('prize_balance', 25*(e.definition(enemy.stack[-1]).prizes-definition.prizes))
            else:
                add('prize_balance', -20*definition.prizes)
    return tuple(scores)


def choose_weighted(observation, deck_id, strategy, seed, parameters):
    if strategy == 'random':
        return policy.choose(observation, deck_id, strategy, seed)
    if strategy not in ('deck', 'common') or not observation['actions']:
        raise ValueError('評価AIの戦術または合法手が不正です')
    weights = effective_weights(parameters, deck_id if strategy == 'deck' else '')
    evaluator = policy.Heuristic(observation, deck_id, strategy)
    candidates = []
    has_extra = any(weights[code] for code in EXTRA_CODES)
    for action in observation['actions']:
        base = evaluator.evaluate(action)
        factors = tuple(policy.Factor(f.code, scale(f.value, weights[f.code])) for f in base.factors)
        if has_extra:
            factors += extra_factors(evaluator, action, weights)
        candidates.append(policy.Evaluation(action, factors))
    best = max(candidate.score for candidate in candidates)
    tied = [i for i, candidate in enumerate(candidates) if candidate.score == best]
    rng = Random(f'{seed}:{observation["player"]}:{observation["step"]}')
    return policy.Decision(rng.choice(tied), tuple(candidates))
