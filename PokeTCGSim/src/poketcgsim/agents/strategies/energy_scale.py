"""Energy scale tactical adjustments."""
from poketcgsim.agents.common_strategy import apparent_threat, attack_needed
from .shared import printing


def energy_scale(e, action):
    card = e.definition(action.card)
    target = e.pokemon(action.target, e.field)
    if action.kind == 'setup_active' and card and card.ability == 'errand_dash':
        return [('combo', 45 if len(e.hand) <= 7 else 15)]
    if action.kind == 'cyan' and e.o['turn'] <= 4:
        return [('combo', 35)]
    if action.kind == 'errand_dash' and e.o['turn'] <= 4:
        return [('combo', 35)]
    if action.kind == 'golden_flame' and target:
        # The shared engine permits only fire attachments to benched Ho-Oh.
        fire_in_hand = sum(e.definition(c).energy_type == 'fire' for c in e.hand)
        reserve = bool(e.active and printing(e, e.active) == 'official:50396' and 'fire' not in e.types(e.active) and not e.o['attached_energy'])
        return [('combo', 25*len(action.payment)), ('resource', -100 if reserve and fire_in_hand == len(action.payment) else 0)]
    if action.kind == 'attach' and target and card and card.energy_type in ('fire', 'electric'):
        if printing(e, target) == 'official:50396' and e.energy_gain(target, action.card):
            return [('combo', 55)]
        if any(printing(e, p) == 'official:50396' and attack_needed(e, p) == 0 for p in e.field):
            return [('combo', 30)]
    if action.kind == 'attach_tool' and target and card and card.id == 'official:48300':
        threat = apparent_threat(e, target)
        if e.remaining_hp(target) <= threat < e.remaining_hp(target)+100:
            return [('threat', 90)]
        if printing(e, target) == 'official:50396':
            return [('combo', 30)]
    if action.kind == 'stadium_play' and card and card.id == 'official:50411-left':
        own_abilities = sum(e.definition(p.stack[-1]).kind == 'evolution' and bool(e.definition(p.stack[-1]).ability) for p in e.field)
        opposing_abilities = sum(e.definition(p.stack[-1]).kind == 'evolution' and bool(e.definition(p.stack[-1]).ability) for p in e.opposing)
        return [('combo', 25*(opposing_abilities-own_abilities))]
    return []

