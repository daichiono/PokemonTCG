"""Bomb tactical adjustments."""
from .shared import printing


def bomb(e, action):
    card = e.definition(action.card)
    target = e.pokemon(action.target, e.field)
    if action.kind in ('bench', 'poffin_search', 'pokepad_search', 'ultra_search') and card and card.id == 'official:43761':
        if sum(e.definition(p.stack[0]).id == 'official:43761' for p in e.field) < 2:
            return [('followup', 35)]
    if action.kind == 'attach' and target and printing(e, target) in ('official:43761', 'official:50912') and e.energy_gain(target, action.card):
        return [('combo', 35)]
    if action.kind == 'hadou_seeker':
        return [('combo', 30 if not e.o['supporter_used'] else 10)]
    if action.kind == 'bomb' and card:
        enemy = e.pokemon(action.target, e.opposing)
        source = e.pokemon(action.card, e.field)
        if enemy and source and source != e.active and enemy == e.enemy:
            damage = 50 if printing(e, source) == 'official:46726' else 130
            attack = e.best_damage(e.active)
            if attack < e.remaining_hp(enemy) <= attack+damage:
                return [('combo', 65)]
    return []

