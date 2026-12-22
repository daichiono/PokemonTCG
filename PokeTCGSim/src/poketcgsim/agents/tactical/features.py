"""Fixed S11-H tactical features. No fitted weights or optimization loop."""
from poketcgsim.agents.common_strategy import apparent_threat, missing_energy, selected_attack
from poketcgsim.agents.policy import COPY_CARDS, Factor
from poketcgsim.effects.bomb import BOMB
from poketcgsim.effects.official_pokemon import attack_damage

from .projection import ENERGY_ACTIONS, MOVES, active_route, actual_followups, goal_missing, project, usable

NAMES = {'post_energy': '行動後の色・攻撃準備', 'route_preservation': '主力への経路維持',
         'real_followup': '実働する後続', 'copy_route': '既知トップとの連携',
         'public_bomb': '公開ボムの可能性', 'bomb_sequence': 'ボム後の継続',
         'public_acceleration': '公開加速源の可能性',
         'deck_horizon': '残り山札と使用目的', 'disruption_exit': '妨害から攻撃への移行'}


def bomb_potential(e, target):
    """Public upper bound, not a guaranteed opponent action or hidden hand claim."""
    if not target:
        return 0
    return sum(BOMB.get(e.definition(p.stack[-1]).id, 0) for p in e.opposing
               if e.o['ability_enabled'].get(p.stack[0], False))


def public_danger(e, target):
    return max(apparent_threat(e, target), bomb_potential(e, target), acceleration_bound(e, target))


def acceleration_bound(e, target):
    """Rayquaza/Ho-Oh public-source upper bound; unknown fire is only possible.

Not a prediction that the opponent holds fire or a switch/supporter. Other
acceleration/evolution routes remain unmodelled rather than guessed.
"""
    if not e.enemy or not target:
        return 0
    source = e.definition(e.enemy.stack[-1])
    if not any(a and a.effect == 'storm_emerald' and missing_energy(a, e.types(e.enemy)) <= 1
               for a in (source.attack,)+source.extra_attacks):
        return 0
    flames = sum(e.definition(p.stack[-1]).ability == 'golden_flame' and e.o['ability_enabled'].get(p.stack[0], False)
                 for p in e.opposing)
    if not flames:
        return 0
    count = sum(t in ('fire', 'electric') for p in e.opposing for t in e.types(p))
    return attack_damage(source, e.definition(target.stack[-1]), 50*(count+1+2*flames))


def features(e, action):
    values = []
    def add(code, value):
        if value:
            values.append(Factor(code, int(value)))

    k = action.kind
    target = e.pokemon(action.target, e.field)
    if k in ENERGY_ACTIONS | MOVES:
        after = project(e, action)
        before_by_id = {p.stack[0]: p for p in e.field}
        # Compare *all* touched attackers, including the donor and retreat payer.
        delta = sum(max(-4, min(4, goal_missing(e, before_by_id[p.stack[0]])-goal_missing(after, p)))
                    for p in after.field)
        add('post_energy', 35*delta)
        if active_route(after) and not active_route(e):
            add('post_energy', 65)
        elif active_route(e) and not active_route(after):
            add('route_preservation', -90)
        if k in MOVES and e.active and after.active:
            old = next((p for p in after.field if p.stack[0] == e.active.stack[0]), None)
            loss = max(0, goal_missing(after, old)-goal_missing(e, e.active)) if old else 0
            protected = public_danger(e, e.active) >= e.remaining_hp(e.active) and public_danger(after, after.active) < after.remaining_hp(after.active)
            # Do not destroy a nearly-ready main attacker merely to expose an
            # unprepared one. Protection and executable switching remain useful.
            if not protected and not active_route(after):
                add('route_preservation', -70*loss)
                if goal_missing(e, e.active) <= 1 and goal_missing(after, after.active) > 1:
                    add('route_preservation', -70)
            if protected:
                add('public_bomb', 45)
        add('real_followup', 25*(actual_followups(after)-actual_followups(e)))

    if e.strategy == 'copy':
        known = bool(e.top and e.top[0] in COPY_CARDS)
        if k == 'attack' and selected_attack(e, action).effect == 'inspiration':
            add('copy_route', 50 if known else -25)
        if k in ('evolve', 'rare_candy') and target:
            card = e.definition(action.payment[0] if k == 'rare_candy' else action.card)
            if card and card.attack and card.attack.effect == 'inspiration':
                # Known top is an observation, not the actual hidden top.
                add('copy_route', 45 if known else 15)
        if k in ENERGY_ACTIONS and target:
            goal = e.desired_attack(target)
            after = project(e, action)
            changed = next(p for p in after.field if p.stack[0] == target.stack[0])
            if goal and goal.effect == 'inspiration' and goal_missing(after, changed) < goal_missing(e, target):
                add('copy_route', 35 if known else 20)
        if k in ('academy', 'cipher') and not any(a.kind == 'attack' and selected_attack(e, a).effect == 'inspiration' for a in e.o['actions']):
            add('copy_route', -80)

    if k == 'attack' and selected_attack(e, action).effect == 'self_attack_lock':
        add('real_followup', 25 if actual_followups(e) else -45)
    if k in ('attack', 'copy_attack', 'end_turn') and e.active:
        potential = bomb_potential(e, e.active)
        if potential >= e.remaining_hp(e.active) and potential:
            add('public_bomb', -35*e.definition(e.active.stack[-1]).prizes)
        accelerated = acceleration_bound(e, e.active)
        if accelerated >= e.remaining_hp(e.active) > apparent_threat(e, e.active):
            add('public_acceleration', -25)
    if k == 'bomb':
        source = e.pokemon(action.card, e.field)
        enemy = e.pokemon(action.target, e.opposing)
        if source and enemy:
            damage = BOMB[e.definition(source.stack[-1]).id]
            taken = e.definition(enemy.stack[-1]).prizes if damage >= e.remaining_hp(enemy) else 0
            own_loss = e.definition(source.stack[-1]).prizes
            continues = any(p != source and usable(e, p) for p in e.field)
            # Immediate wins/fatal trades are guarded by the retained base AI.
            add('bomb_sequence', 20*(taken-own_loss)+(25 if continues else -25))

    draw = {'scouting_orders': 1, 'errand_dash': 2, 'fez_draw': 3, 'runaway_draw': 3}.get(k, 0)
    available_cards = e.own['deck_count']
    if k in ('judge', 'lillie', 'unfair_stamp'):
        draw = 4 if k == 'judge' else 5 if k == 'unfair_stamp' else 8 if e.own['prize_count'] == 6 else 6
        available_cards += max(0, len(e.hand)-1)
    if draw and available_cards <= draw:
        # Taking the last card does not itself lose; reserve for the next draw.
        # Known legal solutions can still take priority, never inspect deck order.
        add('deck_horizon', -280 if any(a.kind in ('attack', 'copy_attack', 'bomb') for a in e.o['actions']) else -80)
    if e.strategy == 'disruption_evolution' and k in MOVES and target:
        budew = 'official:46662'
        if e.definition(target.stack[-1]).id == budew and e.active and usable(e, e.active) and e.best_damage(e.active) >= 100:
            add('disruption_exit', -120)
        elif e.active and e.definition(e.active.stack[-1]).id == budew and usable(e, target) and e.best_damage(target, bench=True) >= 100:
            add('disruption_exit', 65)
    return tuple(values)
