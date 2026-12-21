"""Disruption evolution tactical adjustments."""
from poketcgsim.agents.common_strategy import attack_needed, threatened
from .shared import printing, hand_has


def disruption_evolution(e, action):
    card = e.definition(action.card)
    target = e.pokemon(action.target, e.field)
    budew = 'official:46662'
    line = {'official:46779', 'official:46780', 'official:48656'}
    line_count = sum(printing(e, p) in line for p in e.field)
    if action.kind == 'setup_active' and card and card.id == budew:
        has_line = hand_has(e, 'official:46779')
        return [('disruption', 52 if has_line and e.player != e.o.get('first') else 14 if has_line else 0)]
    if action.kind in ('bench', 'poffin_search', 'pokepad_search', 'ultra_search') and card and card.id == budew:
        if not any(printing(e, p) == budew for p in e.field) and line_count >= 1 and e.o['turn'] <= 4:
            return [('disruption', 45 if line_count >= 2 or hand_has(e, 'official:46779') else 12)]
    if action.kind in ('retreat', 'switch', 'promote') and target and printing(e, target) == budew and e.o['turn'] <= 6:
        if line_count and (not e.active or e.best_damage(e.active) < 40) and e.other['hand_count'] >= 3:
            return [('disruption', 80 if action.kind != 'retreat' or not action.payment else 30)]
    if action.kind == 'attach' and target and printing(e, target) in line and e.energy_gain(target, action.card):
        return [('combo', 65 if printing(e, target) == 'official:48656' else 35)]
    if action.kind == 'evolve' and target and card and card.id == 'official:48656':
        # Use the available draw ability before replacing Drakloak when possible.
        if any(a.kind == 'scouting_orders' and a.target == target.stack[0] for a in e.o['actions']):
            return [('resource', -100)]
        return [('threat', 55 if target == e.active and threatened(e, target) else 0), ('readiness', 30 if attack_needed(e, target) == 0 else 0)]
    if action.kind == 'hammer_target' and action.target and e.pokemon(action.target, e.opposing) == e.enemy:
        return [('disruption', 25)]
    if action.kind == 'adrena_brain':
        enemy = e.pokemon(action.target, e.opposing)
        if enemy and e.remaining_hp(enemy) <= int(action.payment[-1])*10:
            return [('combo', 125)]
    return []

