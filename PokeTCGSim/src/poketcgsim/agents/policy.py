"""Deterministic observation-only heuristics; scores are priorities, not win rates."""
from dataclasses import dataclass, asdict
from random import Random

from poketcgsim.domain.game import Action
from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS, attack_damage
from poketcgsim.agents.profiles import PROFILES, infer_profile
from poketcgsim.agents.common_strategy import common_factors, missing_energy
from poketcgsim.agents.deck_strategy import deck_factors

AI_VERSION = 's6-heuristic-2'
POLICIES = ('deck', 'common', 'random', 'baseline')
AI_STEP_LIMIT = 1000

# The verified printing IDs and strategic priorities are based on section 7.
# They express a first heuristic, not a claim of optimal play.
COPY_CARDS = {'official:45922', 'official:46402', 'official:48374', 'official:50143'}
SEARCH_CARDS = {'ultra_ball', 'pokepad', 'poffin', 'cyan', 'hikari', 'touko', 'lantern', 'akamatsu', 'hadou_seeker'}
SEARCH_PHASES = {'ultra_search', 'pokepad_search', 'poffin_search', 'cyan_search', 'hikari_search', 'touko_search',
                 'lantern_search', 'akamatsu_search', 'hadou_choice', 'attack_search', 'attack_recover', 'talon_search',
                 'meowth_choice', 'telepath_search', 'scouting_choice', 'roar_choice', 'mighty_choice', 'revive_duskull'}

REASON_NAMES = {'base': '基本優先度', 'deck': 'デッキ戦術', 'development': '盤面展開', 'energy': 'エネルギー準備',
                'damage': '想定打点', 'effect': 'ワザ効果の評価', 'knockout': 'きぜつ・サイド', 'risk': '損失・危険', 'draw': '手札補充',
                'search': '必要カード確保', 'cost': 'コスト', 'top': '山札上の準備維持', 'switch': '入替・後続',
                'disruption': '相手の展開妨害', 'mandatory': '必須選択', 'random': 'ランダム検証',
                'tempo': '攻撃機会', 'win': '勝利条件', 'readiness': '攻撃準備', 'followup': '後続育成',
                'threat': '次の番の脅威', 'resource': 'リソース温存', 'combo': '戦術連携',
                'hp': '残りHP', 'turns_to_attack': '攻撃までの準備', 'hand_value': '手札価値',
                'continuity': '盤面継続性', 'prize_balance': 'サイド交換', 'evolution_progress': '進化ライン'}


@dataclass(frozen=True)
class Factor:
    code: str
    value: int


@dataclass(frozen=True)
class Evaluation:
    action: Action
    factors: tuple[Factor, ...]

    @property
    def score(self):
        return sum(f.value for f in self.factors)


@dataclass(frozen=True)
class Decision:
    selected_index: int
    candidates: tuple[Evaluation, ...]

    @property
    def selected(self):
        return self.candidates[self.selected_index]

    def document(self):
        return {'selected_index': self.selected_index,
                'candidates': [{**asdict(candidate), 'score': candidate.score} for candidate in self.candidates]}


def decision_from_document(document):
    candidates = []
    for candidate in document['candidates']:
        action = candidate['action']
        evaluation = Evaluation(Action(action['actor'], action['kind'], action['target'], action['card'], tuple(action['payment'])),
                                tuple(Factor(f['code'], f['value']) for f in candidate['factors']))
        if any(f.code not in REASON_NAMES or type(f.value) is not int for f in evaluation.factors) or candidate['score'] != evaluation.score:
            raise ValueError('AI評価の内訳が一致しません')
        candidates.append(evaluation)
    index = document['selected_index']
    if type(index) is not int or not 0 <= index < len(candidates):
        raise ValueError('AI採用手を確認できません')
    return Decision(index, tuple(candidates))


def pokemon_field(board):
    return ((board['active'],) if board['active'] else ()) + board['bench']


class Heuristic:
    def __init__(self, observation, deck_id, policy):
        self.o = observation
        self.player = observation['player']
        self.own, self.other = observation['players'][self.player], observation['players'][1-self.player]
        self.field, self.opposing = pokemon_field(self.own), pokemon_field(self.other)
        self.hand = self.own['hand'] or ()
        self.defs = observation['visible_definitions']
        self.active, self.enemy = self.own['active'], self.other['active']
        self.deck = deck_id if policy == 'deck' else ''
        if self.deck in PROFILES:
            self.profile = PROFILES[self.deck]
        else:
            known_own = self.hand + self.own['discard'] + tuple(c for p in self.field for c in p.stack + p.attached)
            self.profile = infer_profile(self.defs[c] for c in known_own)
        self.strategy = self.profile['strategy']
        self.top = observation.get('known_top', ())

    def definition(self, card):
        return self.defs.get(card)

    def pokemon(self, card, side):
        return next((p for p in side if p.stack[0] == card), None)

    def remaining_hp(self, pokemon):
        return self.o['max_hp'][pokemon.stack[0]]-pokemon.damage

    def priority(self, definition):
        return self.profile['priority'].get(definition.id.removeprefix('official:'), 0) if definition else 0

    def card_value(self, card):
        definition = self.definition(card)
        if not definition:
            return 0
        if definition.kind == 'energy':
            return 30 if not any(self.definition(c).kind == 'energy' for c in self.hand if c != card) else 16
        if definition.kind in ('basic', 'evolution'):
            value = 12+self.priority(definition)
            if definition.kind == 'basic':
                count = sum(self.definition(p.stack[0]).id == definition.id for p in self.field)
                desired = self.profile['copies'].get(definition.id.removeprefix('official:'), 1)
                value += 22 if count < desired and len(self.field) < 6 else -22
            elif any(self.definition(p.stack[-1]).id in (definition.evolves_from,)+definition.alternate_predecessors for p in self.field):
                value += 35
            elif definition.copy_only and self.strategy == 'copy':
                value += 10
            elif definition.ability == 'mighty_soul':
                value -= 25  # Transform from deck, not from hand.
            else:
                value -= 12
            if any(c != card and self.definition(c).id == definition.id for c in self.hand):
                value -= 18
            return value
        return 22 if definition.kind in ('supporter', 'goods') else 12

    def types(self, pokemon):
        return [self.definition(c).energy_type for c in pokemon.attached]

    def desired_attack(self, pokemon):
        definition = self.definition(pokemon.stack[-1])
        future = self.profile['future'].get(definition.id.removeprefix('official:'))
        if future:
            definition = OFFICIAL_DEFINITIONS.get('official:'+future, definition)
        attacks = tuple(a for a in (definition.attack,)+definition.extra_attacks if a)
        if not attacks:
            return None
        special = {'inspiration', 'jet_blow', 'phantom_dive', 'storm_emerald', 'extra_vs_ex', 'self_attack_lock'}
        return next((a for a in attacks if a.effect in special), max(attacks, key=lambda a: a.damage))

    def energy_gain(self, pokemon, card):
        if not pokemon or not self.definition(card):
            return 0
        attack = self.desired_attack(pokemon)
        if not attack:
            return 0
        types = self.types(pokemon)
        symbol = self.definition(card).energy_type
        return missing_energy(attack, types)-missing_energy(attack, types+[symbol])

    def attack_estimate(self, attacker, attack, defender):
        if not attacker or not attack or not defender:
            return 0, 0
        own_def = self.definition(attacker.stack[-1])
        opposing_def = self.definition(defender.stack[-1])
        amount = attack.damage
        if attack.effect == 'extra_vs_ex' and opposing_def.is_ex:
            amount += 120
        if attack.effect == 'moltres_ex_bonus' and opposing_def.is_ex:
            amount += 90
        if attack.effect == 'storm_emerald':
            amount = 50*sum(self.definition(c).energy_type in ('fire', 'electric') for p in self.field for c in p.attached)
        if attack.effect == 'coin_combo':
            amount += 50  # Expected number of heads before first tails is one.
        if amount and self.o['damage_bonus'] == 'karate' and opposing_def.is_ex:
            amount += 40
        if amount and self.o['damage_bonus'] == 'korrina' and own_def.is_ex and own_def.prizes == 3:
            amount += 20*(6-self.other['prize_count'])
        if attack.effect != 'ignore_defender':
            amount = attack_damage(own_def, opposing_def, amount)
            if (attacker.stack[0], defender.stack[0]) in self.o['protected_targets']:
                amount = 0
        value = 0
        if attack.effect in ('phantom_dive', 'jet_blow', 'trifrost') and self.other['bench']:
            value += 25
        if attack.effect == 'inspiration':
            value += 70 if self.top and self.top[0] in COPY_CARDS else 25
        if attack.effect == 'mutual_ko':
            value += 40*(opposing_def.prizes-own_def.prizes)
            if len(self.field) == 1 and self.own['prize_count'] > opposing_def.prizes:
                value -= 150
        if attack.effect in ('attack_search', 'talon_search', 'attack_recover'):
            value += 12
        if attack.effect == 'goods_lock':
            value += 18
        if attack.effect in ('self_attack_lock', 'recoil_20', 'return_self'):
            value -= 10
        if attack.effect == 'heal_field_50':
            value += min(20, sum(p.damage for p in self.field)//10)
        if attack.coin or 'confused' in attacker.conditions:
            amount //= 2
            value -= 12
        return amount, value

    def best_damage(self, pokemon, target=None, bench=False, utility=False):
        if not pokemon or not (target or self.enemy):
            return 0
        if not bench and (pokemon.attack_lock_turn == self.o['turn'] or set(pokemon.conditions) & {'paralyzed', 'sleep'}):
            return 0
        definition = self.definition(pokemon.stack[-1])
        attacks = tuple(a for a in (definition.attack,)+definition.extra_attacks if a and missing_energy(a, self.types(pokemon)) == 0)
        estimates = (self.attack_estimate(pokemon, attack, target or self.enemy) for attack in attacks)
        return max((damage+effect if utility else damage for damage, effect in estimates), default=0)

    def switch_value(self, target):
        pokemon = self.pokemon(target, self.field)
        if not pokemon:
            return -100
        if self.strategy == 'transform' and self.active and self.definition(self.active.stack[-1]).ability == 'mighty_change' and self.o['ability_enabled'].get(self.active.stack[0]):
            return 245
        gain = self.best_damage(pokemon, bench=True, utility=True)-self.best_damage(self.active, utility=True)
        if gain > 15:
            return 180+min(60, gain//5)
        if self.active and self.remaining_hp(self.active) <= 40 and self.remaining_hp(pokemon) > 80:
            return 155
        return 12+self.priority(self.definition(pokemon.stack[-1]))+self.remaining_hp(pokemon)//20

    def target_value(self, target):
        pokemon = self.pokemon(target, self.opposing)
        if not pokemon:
            return -100
        hp = self.remaining_hp(pokemon)
        if hp <= 0:
            return -200
        return self.definition(pokemon.stack[-1]).prizes*12 + max(0, 160-hp)//5 + len(pokemon.attached)*3

    def evaluate(self, action):
        k = action.kind
        card = self.definition(action.card)
        target = self.pokemon(action.target, self.field)
        factors = []

        def add(code, value):
            if value:
                factors.append(Factor(code, int(value)))

        if k == 'setup_active':
            add('base', 70)
            add('deck', self.priority(card))
            add('development', min(25, card.hp//10) + (14 if any(a and a.cost <= 1 for a in (card.attack,)+card.extra_attacks) else 0))
            if self.strategy == 'copy' and card.id in COPY_CARDS:
                add('risk', -65)
        elif k in ('bench', 'setup_done'):
            add('base', 40 if k == 'setup_done' else 32)
            if k == 'bench':
                add('development', self.card_value(action.card)+(90 if self.o['phase'] == 'main' and len(self.field) < 2 else 0))
                add('deck', self.priority(card))
                if self.o['phase'] == 'main' and self.card_value(action.card) >= 45:
                    add('development', 135)
                if self.strategy == 'copy' and card.id in COPY_CARDS:
                    add('risk', -250)
        elif k in ('evolve', 'rare_candy'):
            evolved = self.definition(action.payment[0]) if k == 'rare_candy' else card
            add('development', 205 if evolved and self.priority(evolved) >= 20 else 155)
            add('deck', self.priority(evolved))
        elif k in ('attach', 'akamatsu_attach', 'wonder_patch', 'gypso', 'mei', 'energy_switch', 'golden_flame'):
            energy = action.payment[-1] if k in ('wonder_patch', 'energy_switch', 'golden_flame') and action.payment else action.card
            gain = self.energy_gain(target, energy) if target else 0
            if k in ('gypso', 'mei'):
                gain = 1 if target and self.desired_attack(target) and missing_energy(self.desired_attack(target), self.types(target)) else 0
            if k == 'golden_flame':
                gain = max(gain, len(action.payment) if self.strategy == 'energy_scale' else 0)
            add('energy', 175+25*gain if gain else 25)
            if k == 'attach' and self.strategy == 'energy_scale' and target:
                add('deck', 120)
            if target:
                add('deck', self.priority(self.definition(target.stack[-1]))//2)
                if target == self.active:
                    add('energy', 15 if gain else 0)
            if k == 'energy_switch':
                source = self.pokemon(action.payment[0], self.field)
                if source and self.best_damage(source, bench=source != self.active) > 0:
                    add('cost', -90)
                add('cost', -60 if not gain else -15)
        elif k in ('attack', 'copy_attack'):
            source = self.definition(self.o.get('ability_source')) if k == 'copy_attack' else self.definition(self.active.stack[-1])
            if k == 'attack' and action.payment:
                borrowed = self.pokemon(action.payment[0], self.field)
                if borrowed:
                    source = self.definition(borrowed.stack[-1])
            attack = ((source.attack,)+source.extra_attacks)[int(action.target or 0)]
            damage, effect = self.attack_estimate(self.active, attack, self.enemy)
            add('base', 85)
            add('damage', damage//5)
            add('effect', effect)
            if self.enemy and damage >= self.remaining_hp(self.enemy):
                prizes = self.definition(self.enemy.stack[-1]).prizes
                add('knockout', 35+12*prizes+(500 if self.own['prize_count'] <= prizes or len(self.opposing) == 1 else 0))
            if attack.effect == 'revive_duskull' and not any(self.definition(c).id == 'official:45893' for c in self.own['discard']):
                add('risk', -35)
            if attack.effect == 'return_self' and len(self.field) == 1:
                add('risk', -500)
        elif k in ('promote', 'bomb_promote', 'prime_switch', 'attack_switch', 'optional_attack_switch', 'return_self_promote', 'runaway_promote', 'opponent_switch'):
            add('mandatory', 30 if target else 0)
            if target:
                add('switch', self.best_damage(target, bench=True, utility=True)//2 + self.remaining_hp(target)//10 + self.priority(self.definition(target.stack[-1]))//2)
            elif k == 'optional_attack_switch':
                add('switch', 35+self.best_damage(self.active, utility=True)//2)
        elif k in ('retreat', 'switch', 'surfing_beach'):
            add('switch', self.switch_value(action.target))
            add('cost', -12*len(action.payment) if k == 'retreat' else -15 if k == 'switch' else 0)
        elif k in ('boss', 'prime'):
            damage = self.best_damage(self.active, self.pokemon(action.target, self.opposing))
            enemy = self.pokemon(action.target, self.opposing)
            direct = self.best_damage(self.active)
            if enemy and damage >= self.remaining_hp(enemy) and (not self.enemy or direct < self.remaining_hp(self.enemy) or self.definition(enemy.stack[-1]).prizes > self.definition(self.enemy.stack[-1]).prizes):
                add('knockout', 240+self.target_value(action.target))
            else:
                add('disruption', 20+self.target_value(action.target)//4)
        elif k == 'bomb':
            source = self.pokemon(action.card, self.field)
            enemy = self.pokemon(action.target, self.opposing)
            damage = 50 if source and self.definition(source.stack[-1]).id == 'official:46726' else 130
            if source and enemy:
                hp = self.remaining_hp(enemy)
                combo = enemy == self.enemy and self.best_damage(self.active) >= hp-damage and self.best_damage(self.active) < hp and source != self.active
                if (hp <= damage or combo) and hp > 0:
                    add('knockout', 220+self.target_value(action.target)+min(damage, hp)//5)
                else:
                    add('risk', -60)
                if source == self.active:
                    add('risk', -100 if len(self.field) > 1 else -600)
        elif k in ('phantom_counters', 'jet_bench', 'trifrost_targets', 'cruel_target', 'hammer_target', 'adrena_brain'):
            add('disruption', 150+self.target_value(action.target))
            if k == 'adrena_brain':
                add('damage', int(action.payment[-1])*8)
            if k == 'hammer_target' and self.pokemon(action.target, self.opposing) == self.enemy:
                add('disruption', 15)
        elif k in SEARCH_CARDS:
            needed = len(self.field) < 3 or len(self.hand) < 5 or any(self.desired_attack(p) and missing_energy(self.desired_attack(p), self.types(p)) for p in self.field)
            add('search', 175 if needed else 65)
            if k == 'hadou_seeker':
                add('draw', 55 if len(self.hand) < 5 else 15)
            if k == 'cyan' and self.strategy == 'energy_scale' and self.o['turn'] <= 4:
                add('deck', 65)
            if k == 'poffin' and self.strategy in ('disruption_evolution', 'bomb', 'transform') and len(self.field) < 5:
                add('deck', 65)
            if k == 'ultra_ball':
                add('cost', -sum(self.card_value(c) for c in action.payment)//2)
            if k in ('lantern', 'akamatsu') and not any(self.definition(c).kind == 'energy' for c in self.hand):
                add('energy', 45)
            if self.strategy == 'copy' and self.top and self.top[0] in COPY_CARDS:
                add('top', -220)
        elif k in SEARCH_PHASES or k in ('cipher_search', 'gypso_energy', 'mei_energy'):
            if action.card:
                add('search', 20+self.card_value(action.card))
                if self.strategy == 'copy' and k == 'cipher_search' and not self.o['search_selection']:
                    add('deck', 100 if card.id in COPY_CARDS else -40)
                    if card.id == 'official:45922' and len(self.opposing) >= 3:
                        add('deck', 40)
                    if card.id == 'official:46402' and self.enemy and self.definition(self.enemy.stack[-1]).prizes >= 2:
                        add('deck', 45)
                if k == 'mighty_choice':
                    add('deck', 100)
                if k in ('roar_choice', 'gypso_energy', 'mei_energy'):
                    recipient = self.pokemon(self.o.get('ability_source'), self.field)
                    add('energy', 35*self.energy_gain(recipient, action.card))
                if k == 'akamatsu_search':
                    add('energy', 25*max((self.energy_gain(p, action.card) for p in self.field), default=0))
            else:
                add('base', 1)
        elif k in ('cipher', 'academy'):
            wanted = self.strategy == 'copy' and not (self.top and self.top[0] in COPY_CARDS)
            if k == 'academy':
                wanted = wanted and card and card.id in COPY_CARDS
                # Without an executable Inspiration this turn, the same card
                # would simply be drawn again on the next turn. Do not cycle it.
                wanted = wanted and self.active and self.definition(self.active.stack[-1]).id == 'official:45978' and any(
                    a.kind == 'attack' and int(a.target or 0) == 0 for a in self.o['actions'])
            add('top', 200 if wanted and self.active and self.definition(self.active.stack[-1]).id == 'official:45978' else 70 if wanted else -40)
        elif k in ('scouting_orders', 'fez_draw', 'errand_dash', 'runaway_draw'):
            add('draw', 235 if len(self.hand) < 7 else 155)
            if self.strategy == 'copy' and self.top and self.top[0] in COPY_CARDS:
                add('top', -280)
        elif k in ('lillie', 'judge', 'unfair_stamp', 'red_card'):
            size = len(self.hand)-1
            target_draw = (8 if self.own['prize_count'] == 6 else 6) if k == 'lillie' else 5 if k == 'unfair_stamp' else 4
            add('draw', 170+20*(target_draw-size) if size < target_draw else 25)
            if k in ('judge', 'unfair_stamp', 'red_card'):
                add('disruption', max(0, self.other['hand_count']-target_draw)*8)
            if self.strategy == 'copy' and self.top and self.top[0] in COPY_CARDS and k != 'red_card':
                add('top', -230)
        elif k in ('stadium_play', 'attach_tool', 'stretcher', 'hammer', 'acerola', 'karate', 'korrina', 'excite_dive'):
            add('base', 140)
            if k == 'stadium_play':
                useful = ((self.strategy == 'energy_scale' and card.id == 'official:50411-left') or
                          (self.strategy == 'copy' and card.id == 'official:45939') or
                          (self.strategy == 'transform' and card.id == 'official:47858') or
                          (self.strategy == 'disruption_evolution' and card.id == 'official:47796'))
                add('deck', 55 if useful else -75)
            if k == 'attach_tool' and target:
                add('deck', self.priority(self.definition(target.stack[-1]))//2)
            if k == 'stretcher':
                add('search', self.card_value(action.target)//2)
            if k in ('acerola', 'karate', 'korrina'):
                add('risk', -100 if self.best_damage(self.active) < 30 else 0)
        elif k in ('roar_accept', 'mighty_accept', 'meowth_accept'):
            add('mandatory', 100)
        elif k in ('roar_decline', 'mighty_decline', 'meowth_decline'):
            add('base', 0)
        elif k in ('voltage_choice', 'metallic_choice'):
            add('mandatory', 30 if action.target == 'yes' else 20)
            if action.target == 'yes' and self.active and self.remaining_hp(self.active) <= 60 and k == 'voltage_choice':
                add('risk', -60)
        elif k in ('prize', 'bomb_prize'):
            add('mandatory', 1)
        elif k == 'bonus':
            add('draw', int(action.target or 0))
        elif k == 'volt_move':
            add('energy', 30+self.energy_gain(target, action.card)*25)
        elif k == 'end_turn':
            add('base', 0)
        else:
            add('base', 10)
        for code, value in common_factors(self, action) + deck_factors(self, action):
            add(code, value)
        return Evaluation(action, tuple(factors) or (Factor('base', 0),))


def choose(observation, deck_id, policy, seed):
    if policy not in POLICIES:
        raise ValueError('AI戦術が不正です')
    if policy == 'baseline':
        from poketcgsim.agents.baselines.s6_heuristic_1.policy import choose as baseline_choose
        return decision_from_document(baseline_choose(observation, deck_id, 'deck', seed).document())
    actions = observation['actions']
    if not actions:
        raise ValueError('AIが実行可能な合法手がありません')
    if policy == 'random':
        candidates = tuple(Evaluation(action, (Factor('random', 0),)) for action in actions)
    else:
        evaluator = Heuristic(observation, deck_id, policy)
        candidates = tuple(evaluator.evaluate(action) for action in actions)
    best = max(candidate.score for candidate in candidates)
    tied = [index for index, candidate in enumerate(candidates) if candidate.score == best]
    rng = Random(f'{seed}:{observation["player"]}:{observation["step"]}')
    return Decision(rng.choice(tied), candidates)
