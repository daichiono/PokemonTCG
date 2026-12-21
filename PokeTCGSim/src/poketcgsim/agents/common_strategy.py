"""Observation-only tactical evaluation shared by all decks.

The estimates are priorities. The rule engine alone determines legal moves,
damage resolution and exact victory; no hidden game state is used here.
"""
from poketcgsim.effects.official_pokemon import attack_damage


def missing_energy(attack, types):
    available = list(types)
    missing = 0
    for symbol in attack.typed_cost:
        if symbol in ('none', 'void'):
            continue
        if symbol in available:
            available.remove(symbol)
        else:
            missing += 1
    return max(missing, attack.cost-len(types), 0)


def attacks(definition):
    return tuple(a for a in (definition.attack,) + definition.extra_attacks if a)


def attack_needed(evaluator, pokemon):
    attack = evaluator.desired_attack(pokemon)
    return missing_energy(attack, evaluator.types(pokemon)) if attack else 99


def apparent_threat(evaluator, defender, attacker=None, extra_energy=1, types=None):
    """Next-turn damage estimate from public attackers, allowing one hand attachment.

    The extra attachment is a possibility, never assumed to be a known draw.
    Ability acceleration, future evolution and unknown supporters are omitted.
    """
    attacker = attacker or evaluator.enemy
    if not attacker or not defender or attacker.attack_lock_turn == evaluator.o['turn']+1:
        return 0
    source = evaluator.definition(attacker.stack[-1])
    target = evaluator.definition(defender.stack[-1])
    types = evaluator.types(attacker) if types is None else types
    estimates = []
    for attack in attacks(source):
        if missing_energy(attack, types) > extra_energy:
            continue
        damage = attack.damage
        if attack.effect == 'extra_vs_ex' and target.is_ex:
            damage += 120
        if attack.effect == 'moltres_ex_bonus' and target.is_ex:
            damage += 90
        if attack.effect == 'storm_emerald':
            damage = 50*(sum(t in ('fire', 'electric') for p in evaluator.opposing for t in (types if p == attacker else evaluator.types(p)))+extra_energy)
        if attack.effect == 'coin_combo':
            damage += 50
        if attack.effect == 'mutual_ko':
            damage = evaluator.remaining_hp(defender)
        estimates.append(damage if attack.effect == 'ignore_defender' else attack_damage(source, target, damage))
    return max(estimates, default=0)


def threatened(e, pokemon):
    return bool(pokemon and apparent_threat(e, pokemon) >= e.remaining_hp(pokemon))


def selected_attack(e, action):
    source = e.definition(e.o.get('ability_source')) if action.kind == 'copy_attack' else e.definition(e.active.stack[-1])
    if action.kind == 'attack' and action.payment:
        borrowed = e.pokemon(action.payment[0], e.field)
        if borrowed:
            source = e.definition(borrowed.stack[-1])
    return ((source.attack,) + source.extra_attacks)[int(action.target or 0)]


def followup_ready(e, exclude=None):
    return any(p != exclude and attack_needed(e, p) <= 1 for p in e.field)


def common_factors(e, action):
    kind = action.kind
    target = e.pokemon(action.target, e.field)
    card = e.definition(action.card)
    scores = []

    def add(code, value):
        if value:
            scores.append((code, int(value)))

    if kind in ('attack', 'copy_attack'):
        attack = selected_attack(e, action)
        damage, utility = e.attack_estimate(e.active, attack, e.enemy)
        if damage or utility > 0:
            add('tempo', 35)
        if e.enemy and damage >= e.remaining_hp(e.enemy):
            prizes = e.definition(e.enemy.stack[-1]).prizes
            add('tempo', 55+15*prizes)
            if not attack.coin and attack.effect != 'coin_combo' and 'confused' not in e.active.conditions:
                if prizes >= e.own['prize_count'] or len(e.opposing) == 1:
                    add('win', 500)
        elif e.active and threatened(e, e.active):
            add('tempo', 20 if damage else 0)
        if attack.effect == 'mutual_ko' and e.enemy:
            own_prizes = e.definition(e.active.stack[-1]).prizes
            opposing_prizes = e.definition(e.enemy.stack[-1]).prizes
            if opposing_prizes >= e.own['prize_count'] and own_prizes < e.other['prize_count']:
                add('win', 650)
            elif own_prizes >= e.other['prize_count'] or (len(e.field) == 1 and len(e.opposing) > 1):
                add('risk', -500)
        if attack.effect == 'self_attack_lock' and not followup_ready(e, e.active):
            add('followup', -12)
    elif kind in ('attach', 'akamatsu_attach', 'wonder_patch', 'energy_switch', 'golden_flame', 'gypso', 'mei') and target:
        needed = attack_needed(e, target)
        energy = action.payment[-1] if kind in ('wonder_patch', 'energy_switch', 'golden_flame') and action.payment else action.card
        gain = e.energy_gain(target, energy)
        if kind in ('gypso', 'mei'):
            gain = min(2, needed)
        if gain:
            add('readiness', 35 if needed <= gain else 20)
            if target == e.active and e.o['turn'] != 1 and needed <= gain:
                add('tempo', 35)
            if target != e.active and not followup_ready(e, e.active):
                add('followup', 28)
        elif kind == 'attach' and needed == 0:
            add('resource', -45)
        if target == e.active and threatened(e, target) and needed > max(1, gain):
            add('threat', -40)
        if kind == 'energy_switch':
            source = e.pokemon(action.payment[0], e.field)
            if source and source != target:
                source_attack = e.desired_attack(source)
                if source_attack:
                    energy_types = e.types(source)
                    energy_types.remove(e.definition(action.payment[-1]).energy_type)
                    lost = missing_energy(source_attack, energy_types)-attack_needed(e, source)
                    add('resource', -75*lost if not threatened(e, source) else -15*lost)
    elif kind in ('retreat', 'switch', 'surfing_beach', 'promote', 'bomb_promote', 'prime_switch') and target:
        if e.active and target != e.active:
            active_threat = threatened(e, e.active)
            target_threat = threatened(e, target)
            if active_threat and not target_threat:
                add('threat', 50)
            elif target_threat and not active_threat:
                add('threat', -50)
        if attack_needed(e, target) == 0:
            add('readiness', 25)
        if kind == 'retreat' and action.payment:
            add('resource', -10*len(action.payment))
    elif kind in ('evolve', 'rare_candy') and target:
        evolved = e.definition(action.payment[0]) if kind == 'rare_candy' else card
        if evolved and target == e.active and threatened(e, target):
            add('threat', 55 if evolved.hp-target.damage > apparent_threat(e, target) else 15)
        if attack_needed(e, target) <= 1:
            add('readiness', 35)
    elif kind == 'ultra_ball':
        for payment in action.payment:
            value = e.definition(payment)
            copies = sum(e.definition(c).id == value.id for c in e.hand)
            if copies == 1 and (value.kind == 'evolution' and any(e.definition(p.stack[-1]).id in (value.evolves_from,)+value.alternate_predecessors for p in e.field)):
                add('resource', -45)
            if value.kind == 'energy' and sum(e.definition(c).energy_type == value.energy_type for c in e.hand) == 1:
                if any(e.energy_gain(p, payment) for p in e.field):
                    add('resource', -35)
    elif kind in ('hammer_target', 'phantom_counters', 'jet_bench', 'trifrost_targets', 'cruel_target'):
        enemy = e.pokemon(action.target, e.opposing)
        if enemy and kind == 'hammer_target' and action.card in enemy.attached:
            remaining = e.types(enemy)
            remaining.remove(e.definition(action.card).energy_type)
            if e.active:
                lost = apparent_threat(e, e.active, enemy, 0)-apparent_threat(e, e.active, enemy, 0, remaining)
                add('threat', min(110, max(0, lost)//2))
        elif enemy:
            amount = {'phantom_counters': 10, 'jet_bench': 50, 'trifrost_targets': 110, 'cruel_target': 100}[kind]
            is_damage = kind != 'phantom_counters'
            protected = (e.active.stack[0], enemy.stack[0]) in e.o['protected_targets'] if e.active else False
            if protected or (is_damage and enemy != e.enemy and e.definition(enemy.stack[-1]).ability == 'tera_bench_guard'):
                add('risk', -250)
            elif e.remaining_hp(enemy) <= amount:
                add('knockout', 95+25*e.definition(enemy.stack[-1]).prizes)
            elif kind == 'phantom_counters' and e.remaining_hp(enemy) <= 60:
                add('knockout', 45)
    elif kind == 'bomb' and card:
        source = e.pokemon(action.card, e.field)
        enemy = e.pokemon(action.target, e.opposing)
        if source and enemy:
            damage = 50 if e.definition(source.stack[-1]).id == 'official:46726' else 130
            prizes = e.definition(enemy.stack[-1]).prizes
            own_prizes = e.definition(source.stack[-1]).prizes
            wins_by_bomb = damage >= e.remaining_hp(enemy) and (e.own['prize_count'] <= prizes or len(e.opposing) == 1)
            if wins_by_bomb and e.other['prize_count'] > own_prizes and len(e.field) > 1:
                add('win', 700)
            elif e.other['prize_count'] <= own_prizes and not wins_by_bomb:
                add('risk', -900)
            elif damage >= e.remaining_hp(enemy):
                add('resource', 35*(prizes-own_prizes))
    elif kind == 'end_turn' and any(a.kind == 'attack' for a in e.o['actions']):
        add('tempo', -30)
    return scores
