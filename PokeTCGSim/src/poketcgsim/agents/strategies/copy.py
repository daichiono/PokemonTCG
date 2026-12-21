"""Copy tactical adjustments."""
from poketcgsim.agents.common_strategy import selected_attack, threatened
from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS

COPY_PRINTINGS = {"official:45922", "official:46402", "official:48374", "official:50143"}


def copy_value(e, definition):
    if not definition or not e.enemy:
        return 0
    enemy_prizes = e.definition(e.enemy.stack[-1]).prizes
    own_prizes = e.definition(e.active.stack[-1]).prizes if e.active else 1
    if definition.id == 'official:45922':
        # The known copy discards energy; compare up to three public targets.
        targets = [p for p in e.opposing if p == e.enemy or e.definition(p.stack[-1]).ability != 'tera_bench_guard']
        knockouts = sum(e.definition(p.stack[-1]).prizes for p in targets if e.remaining_hp(p) <= 110)
        return 25*min(3, len(targets))+30*min(knockouts, 3) - (25 if len(targets) < 2 else 0)
    if definition.id == 'official:46402':
        return 45*max(0, enemy_prizes-own_prizes) + (70 if enemy_prizes >= e.own['prize_count'] and own_prizes < e.other['prize_count'] else 0)
    if definition.id == 'official:48374':
        return 45 if threatened(e, e.active) and e.remaining_hp(e.active) > 60 else 15
    if definition.id == 'official:50143':
        return 35 + (50 if e.remaining_hp(e.enemy) <= 150 else 0)
    return 0


def copy(e, action):
    card = e.definition(action.card)
    if action.kind == 'academy' and not any(a.kind == 'attack' and selected_attack(e, a).effect == 'inspiration' for a in e.o['actions']):
        return [('resource', -300)]
    if action.kind in ('cipher_search', 'academy') and card and card.id in COPY_PRINTINGS:
        return [('combo', copy_value(e, card))]
    if action.kind == 'attack' and selected_attack(e, action).effect == 'inspiration' and e.top and e.top[0] in COPY_PRINTINGS:
        return [('combo', 65+copy_value(e, OFFICIAL_DEFINITIONS[e.top[0]])//2)]
    if action.kind == 'copy_attack':
        attack = selected_attack(e, action)
        if attack.effect == 'trifrost':
            return [('combo', copy_value(e, e.definition(e.o['ability_source'])))]
        if attack.effect == 'mutual_ko' and e.enemy and e.definition(e.enemy.stack[-1]).prizes > e.definition(e.active.stack[-1]).prizes:
            return [('combo', 85)]
    if action.kind == 'stretcher' and action.target:
        target = e.definition(action.target)
        if target.id in COPY_PRINTINGS and not e.top:
            return [('combo', 40+copy_value(e, target)//3)]
    return []

