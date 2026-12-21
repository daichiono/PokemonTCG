"""Deck configuration and role inference from already verified definitions."""
from collections import Counter
from importlib.resources import files
import json
from poketcgsim.effects.catalog import BY_ID


PROFILES = json.loads(files(__package__).joinpath('deck_profiles.json').read_text(encoding='utf-8'))


def card_roles(definition):
    """Derive known strategic roles; executable card effects are still engine-owned."""
    roles = {definition.kind}
    attacks = tuple(a for a in (definition.attack,) + definition.extra_attacks if a)
    effects = {a.effect for a in attacks}
    if any(a.damage >= 120 for a in attacks) or effects & {'storm_emerald', 'inspiration', 'extra_vs_ex'}:
        roles.add('attacker')
    if definition.ability in {'scouting_orders', 'runaway_draw', 'fez_draw', 'errand_dash', 'hadou_seeker'}:
        roles.add('draw_search')
    if definition.ability in {'golden_flame', 'sovereign_roar'}:
        roles.add('energy_acceleration')
    if definition.ability == 'cursed_bomb' or effects & {'goods_lock', 'confuse', 'opponent_retreat_lock'}:
        roles.add('disruption')
    if definition.evolves_from or definition.alternate_predecessors:
        roles.add('evolution')
    if effects & {'phantom_dive', 'jet_blow', 'trifrost'}:
        roles.add('spread')
    trainer = BY_ID.get(definition.id)
    if trainer:
        handler = trainer.handler
        if handler in {'cyan', 'poffin', 'ultra_ball', 'pokepad', 'lantern', 'hikari', 'touko', 'lillie', 'judge', 'cipher', 'stretcher'}:
            roles.add('draw_search')
        if handler in {'akamatsu', 'wonder_patch', 'gypso', 'mei', 'energy_switch'}:
            roles.add('energy_acceleration')
        if handler in {'boss', 'prime', 'hammer', 'unfair_stamp', 'red_card'}:
            roles.add('disruption')
        if handler in {'switch', 'prime', 'surfing_beach', 'balloon'}:
            roles.add('movement')
    return frozenset(roles)


def infer_profile(definitions):
    """Generate initial priorities from a collection of verified own card definitions.

    The caller must compile the recipe through the shared engine first. This
    function only describes known effects; it cannot register unknown cards.
    """
    definitions = tuple(definitions)
    counts = Counter(d.id.removeprefix('official:') for d in definitions)
    unique = {d.id.removeprefix('official:'): d for d in definitions}
    roles = {key: card_roles(d) for key, d in unique.items()}
    priority = {key: 50 if 'attacker' in role else 35 if role & {'draw_search', 'energy_acceleration', 'disruption'} else 15
                for key, role in roles.items() if unique[key].kind in ('basic', 'evolution')}
    future = {}
    for key, definition in unique.items():
        for predecessor in (definition.evolves_from,)+definition.alternate_predecessors:
            if predecessor and predecessor.removeprefix('official:') in unique and not definition.copy_only:
                base = predecessor.removeprefix('official:')
                if base not in future or priority.get(key, 0) > priority.get(future[base], 0):
                    future[base] = key
                    priority[base] = max(priority.get(base, 0), priority.get(key, 0)-8)
    return {'priority': priority, 'future': future,
            'copies': {key: min(2, count) for key, count in counts.items() if unique[key].kind == 'basic'},
            'strategy': 'generic'}


def analyze_confirmed_deck(deck):
    """Compile an official recipe before proposing a reusable initial profile.

    Unsupported printings are reported by the existing compiler and prevent
    any result from being treated as ready for simulation or learning.
    """
    from poketcgsim.simulation.official_match import available_definitions, compile_deck
    ids = compile_deck(deck)
    catalog = available_definitions()
    definitions = [catalog[card] for card in ids]
    cards = {card: catalog[card] for card in dict.fromkeys(ids)}
    return {'deck_id': deck.deck_id, 'version_id': deck.version_id, 'recipe_hash': deck.recipe_hash,
            'profile': infer_profile(definitions),
            'roles': {card: sorted(card_roles(d)) for card, d in cards.items()},
            'energy_requirements': {card: [{'attack': a.name, 'cost': a.cost, 'types': list(a.typed_cost)}
                                            for a in (d.attack,)+d.extra_attacks if a] for card, d in cards.items()
                                    if d.attack or d.extra_attacks}}
