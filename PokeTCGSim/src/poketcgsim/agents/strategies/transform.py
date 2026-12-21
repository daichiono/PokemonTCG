"""Transform tactical adjustments."""
from poketcgsim.agents.common_strategy import attack_needed, followup_ready, selected_attack
from .shared import printing


def transform(e, action):
    target = e.pokemon(action.target, e.field)
    active = printing(e, e.active)
    if action.kind in ('retreat', 'switch', 'surfing_beach') and target:
        if active == 'official:46706' and e.o['ability_enabled'].get(e.active.stack[0]):
            return [('combo', 80+30*(attack_needed(e, target) == 0))]
        if active == 'official:48932' and e.active.attack_lock_turn == e.o['turn'] and attack_needed(e, target) == 0:
            return [('combo', 80)]
    if action.kind in ('mighty_accept', 'mighty_choice') and (action.kind == 'mighty_accept' or action.card):
        return [('combo', 100)]
    if action.kind == 'attach_tool' and target and e.definition(action.card).id == 'official:50848':
        if e.o['retreat_cost'].get(target.stack[0], 0) > 0 and printing(e, target) in ('official:46706', 'official:48932', 'official:49654'):
            return [('combo', 45)]
    if action.kind == 'attack' and selected_attack(e, action).effect == 'self_attack_lock' and followup_ready(e, e.active):
        return [('followup', 25)]
    return []

