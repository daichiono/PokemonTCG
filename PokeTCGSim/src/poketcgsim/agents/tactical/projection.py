"""Small, deterministic own-public-field projections, never a hidden GameState.

These are feature estimates. Only the shared engine executes legal actions.
Unsupported effects are not simulated. No future draw or unknown card is invented.
"""
from dataclasses import replace

from poketcgsim.agents.common_strategy import attacks, missing_energy
from poketcgsim.agents.policy import Heuristic

ENERGY_ACTIONS = frozenset(('attach', 'akamatsu_attach', 'wonder_patch', 'golden_flame', 'energy_switch'))
MOVES = frozenset(('retreat', 'switch', 'surfing_beach', 'promote', 'bomb_promote', 'prime_switch'))


def project(e, action):
    """Project energy placements and swaps for a root-legal action; input unchanged."""
    field = {p.stack[0]: p for p in e.field}
    active = e.active.stack[0] if e.active else None
    hand = list(e.hand)
    spent = []
    if action.kind in ENERGY_ACTIONS:
        target = field.get(action.target)
        if target is None:
            return e
        if action.kind == 'golden_flame':
            energy = action.payment
            source = field[action.card]
            field[action.card] = replace(source, ability_used_turn=e.o['turn'])
            target = field[action.target]
        elif action.kind == 'energy_switch':
            source_id, card = action.payment
            source = field[source_id]
            field[source_id] = replace(source, attached=tuple(c for c in source.attached if c != card))
            energy = (card,)
        elif action.kind == 'wonder_patch':
            energy = action.payment
        else:
            energy = (action.card,)
        field[action.target] = replace(target, attached=target.attached+energy)
        spent.extend(c for c in energy if c in hand)
    elif action.kind in MOVES and action.target in field:
        if e.active and action.kind == 'retreat':
            field[active] = replace(field[active], attached=tuple(c for c in e.active.attached if c not in action.payment))
        if e.active:
            field[active] = replace(field[active], conditions=(), attack_lock_turn=0, retreat_lock_turn=0,
                                    paralysis_until=0, protected_from_ex_turn=0)
        active = action.target
    else:
        return e
    if action.card in hand:
        spent.append(action.card)
    hand = tuple(c for c in hand if c not in spent)
    board = {**e.own, 'hand': hand, 'hand_count': len(hand),
             'active': field.get(active), 'bench': tuple(p for key, p in field.items() if key != active)}
    players = list(e.o['players'])
    players[e.player] = board
    obs = {**e.o, 'players': tuple(players),
           'attached_energy': e.o['attached_energy'] or action.kind == 'attach'}
    return Heuristic(obs, e.deck, 'deck' if e.deck else 'common')


def usable(e, pokemon, *, extra=(), next_turn=False):
    """Actual printed attacks, with observed colors/locks; future evolution excluded."""
    turn = e.o['turn']+(2 if next_turn else 0)
    if (not next_turn and turn == 1) or pokemon.attack_lock_turn == turn:
        return ()
    if set(pokemon.conditions) & {'sleep', 'paralyzed'}:
        return ()
    types = e.types(pokemon)+list(extra)
    return tuple(a for a in attacks(e.definition(pokemon.stack[-1])) if missing_energy(a, types) == 0)


def active_route(e):
    """Can the active attack now or after one remaining *known* hand attachment?"""
    if not e.active:
        return False
    if usable(e, e.active):
        return True
    if e.o['phase'] != 'main' or e.o['attached_energy']:
        return False
    return any(e.definition(c).kind == 'energy' and usable(e, e.active, extra=(e.definition(c).energy_type,)) for c in e.hand)


def goal_missing(e, p):
    attack = e.desired_attack(p)
    return missing_energy(attack, e.types(p)) if attack else 99


def actual_followups(e):
    """Ready benched attackers, not energy-ready unevolved future attackers."""
    return sum(bool(usable(e, p, next_turn=True)) for p in e.field if p != e.active
               and e.definition(p.stack[-1]).id.removeprefix('official:') not in e.profile['future'])
