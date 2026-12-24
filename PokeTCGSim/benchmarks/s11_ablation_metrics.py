"""Public/own-observation instrumentation; no hidden-state policy inputs."""
from collections import Counter
from itertools import combinations
from random import Random

from poketcgsim.agents.policy import Heuristic
from poketcgsim.agents.ablation.policy import CODES
from poketcgsim.agents.tactical.features import features
from poketcgsim.agents.tactical.projection import actual_followups, goal_missing, usable

MAIN = {'water': {'official:48932', 'official:49654'}, 'slowking': {'official:45978'},
        'lucario': {'official:50912'}, 'rayquaza': {'official:50396'}, 'dragapult': {'official:48656'}}
PAIRS = [('post_energy', 'route_preservation'), ('post_energy', 'real_followup'),
         ('route_preservation', 'public_bomb'), ('real_followup', 'copy_route'), ('public_bomb', 'bomb_sequence')]


class TacticalMeter:
    def __init__(self, side, deck, ai_seed):
        self.side, self.deck, self.ai_seed = side, deck, ai_seed
        self.counts = Counter()
        self.turns, self.legal_turns = set(), set()
        self.first = {}
        self.last_accel = self.last_lock = self.last_attack = None
        self.last_offense = None
        self.distributions = {k: Counter() for k in CODES}
        self.candidate_distributions = {k: Counter() for k in CODES}
        self.candidate_overlap = Counter()
        self.overlap = Counter()
        self.examples = {}
        self.followups = {}

    def inspect(self, before, decision, obs, after, events):
        k = decision.selected.action.kind
        # Public prize counts allow attribution across mandatory prize choices.
        if obs['player'] == self.side and k in ('attack', 'copy_attack', 'bomb', 'adrena_brain', 'phantom_counters'):
            self.last_offense = k
        taken = len(before.players[self.side].prizes)-len(after.players[self.side].prizes)
        if taken > 0 and self.last_offense in ('bomb', 'adrena_brain', 'phantom_counters'):
            self.counts['counter_or_bomb_prizes'] += taken
        if obs['player'] != self.side:
            return
        e = Heuristic(obs, self.deck, 'deck')
        if obs['phase'] == 'main':
            self.turns.add(obs['turn'])
            if any(a.kind in ('attack', 'copy_attack') for a in obs['actions']):
                self.legal_turns.add(obs['turn'])
            ready = [p for p in e.field if e.definition(p.stack[-1]).id in MAIN[self.deck]
                     and goal_missing(e, p) == 0 and usable(e, p)]
            if ready:
                self.first.setdefault('main_ready_turn', obs['turn'])
            self.followups[obs['turn']] = actual_followups(e)
        self.counts['decisions'] += 1
        self.counts['candidate_evaluations'] += len(decision.candidates)
        for candidate in decision.candidates:
            cv = Counter()
            for f in candidate.factors:
                if f.code in CODES:
                    cv[f.code] += f.value
            for code, value in cv.items():
                if value:
                    self.candidate_distributions[code][value] += 1
            for left, right in PAIRS:
                if cv[left] and cv[right]:
                    self.candidate_overlap[left+'*'+right] += 1
                    self.examples.setdefault('candidate:'+left+'*'+right, {'seed': before.seed, 'step': before.step,
                        'kind': candidate.action.kind, 'base_score': sum(f.value for f in candidate.factors if f.code not in CODES),
                        'new': dict(cv)})
        # Reconstruct the frozen base ranking without evaluating it again.
        bases = [sum(f.value for f in c.factors if f.code not in CODES) for c in decision.candidates]
        tied = [i for i, s in enumerate(bases) if s == max(bases)]
        rng = Random(f'{self.ai_seed}:{self.side}:{obs["step"]}')
        original_index = rng.choice(tied)
        self.counts['base_disagreements'] += decision.selected.action != decision.candidates[original_index].action
        wins = [i for i, c in enumerate(decision.candidates) if any(f.code == 'win' and f.value >= 500 for f in c.factors)]
        safe = [i for i, c in enumerate(decision.candidates) if not any(f.code == 'risk' and f.value <= -500 for f in c.factors)]
        eligible = wins or safe or list(range(len(bases)))
        best = max(bases[i] for i in eligible)
        tied = [i for i in eligible if bases[i] == best]
        guarded = Random(f'{self.ai_seed}:{self.side}:{obs["step"]}').choice(tied)
        self.counts['zero_guard_base_differences'] += guarded != original_index
        values = Counter()
        for f in decision.selected.factors:
            if f.code in CODES:
                values[f.code] += f.value
        raw = Counter()
        for f in features(e, decision.selected.action):
            raw[f.code] += f.value
        for code in CODES:
            self.distributions[code][values[code]] += 1
        for left, right in PAIRS:
            if values[left] and values[right]:
                self.overlap[left+'*'+right] += 1
                self.examples.setdefault(left+'*'+right, {'seed': before.seed, 'step': before.step,
                    'kind': k, 'base_score': bases[decision.selected_index], 'new': dict(values),
                    'base_draw': sum(f.value for f in decision.selected.factors if f.code == 'draw')})
        if values['deck_horizon'] and any(f.code == 'draw' and f.value for f in decision.selected.factors):
            self.overlap['deck_horizon*base_draw'] += 1
            self.examples.setdefault('deck_horizon*base_draw', {'seed': before.seed, 'step': before.step,
                'kind': k, 'base_score': bases[decision.selected_index], 'new': dict(values),
                'base_draw': sum(f.value for f in decision.selected.factors if f.code == 'draw')})
        self.counts['new_score_dominates_base'] += abs(sum(values.values())) > max(1, abs(bases[decision.selected_index]))
        if raw['route_preservation'] <= -70 or raw['post_energy'] < 0:
            self.counts['preparation_loss_actions'] += 1
            if self.last_accel == obs['turn']:
                self.counts['loss_after_acceleration_same_turn'] += 1
        self.counts['switches'] += k in ('retreat', 'switch', 'surfing_beach', 'prime_switch')
        self.counts['retreats'] += k == 'retreat'
        if k == 'golden_flame':
            self.last_accel = obs['turn']
            self.counts['accelerations'] += 1
        if k == 'bomb':
            self.first['last_bomb_turn'] = obs['turn']
            self.counts['bombs'] += 1
        if k == 'copy_attack':
            self.first.setdefault('copy_attack_turn', obs['turn'])
            self.counts['copy_attacks'] += 1
        if k in ('evolve', 'rare_candy'):
            c = e.definition(decision.selected.action.payment[0] if k == 'rare_candy' else decision.selected.action.card)
            if c and c.id in MAIN[self.deck]:
                self.first.setdefault('main_evolution_turn', obs['turn'])
        if k == 'attack':
            from poketcgsim.agents.common_strategy import selected_attack
            attack = selected_attack(e, decision.selected.action)
            self.counts['normal_attacks'] += 1
            if self.first.get('last_bomb_turn') == obs['turn']:
                self.counts['attack_after_bomb_same_turn'] += 1
            if self.last_lock is not None and obs['turn'] == self.last_lock+2:
                self.counts['attack_after_lock_next_own_turn'] += 1
            if self.last_attack is not None and obs['turn'] == self.last_attack+2:
                self.counts['consecutive_attack_turns'] += 1
            self.last_attack = obs['turn']
            if attack.effect == 'self_attack_lock':
                self.last_lock = obs['turn']
                self.counts['self_lock_attacks'] += 1
            if e.active and e.definition(e.active.stack[-1]).id in MAIN[self.deck]:
                self.first.setdefault('main_attack_turn', obs['turn'])
                self.counts['main_attacks'] += 1
            elif self.deck == 'dragapult' and attack.effect == 'goods_lock':
                self.counts['disruption_attacks'] += 1
                self.first.setdefault('disruption_attack_turn', obs['turn'])

    def result(self, report):
        self.counts['own_main_turns'] = len(self.turns)
        self.counts['attack_legal_turns'] = len(self.legal_turns)
        self.counts['followup_ready_turns'] = sum(v > 0 for v in self.followups.values())
        self.counts['normal_attack_missing'] = self.counts['normal_attacks'] == 0
        self.counts['deck_out_loss'] = report['completed'] and report['winner'] == 1-self.side and report['reason'] == 'deck_out'
        return {'counts': dict(self.counts), 'first': self.first,
                'distributions': {k: dict(v) for k, v in self.distributions.items()},
                'candidate_nonzero_distributions': {k: dict(v) for k, v in self.candidate_distributions.items()},
                'candidate_overlap': dict(self.candidate_overlap),
                'overlap': dict(self.overlap), 'examples': self.examples,
                'terminal_reason': report['reason'],
                'last_offensive_kind': self.last_offense}
