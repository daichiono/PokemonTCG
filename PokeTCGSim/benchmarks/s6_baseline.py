"""Reproducible initial v4 baseline measurement and Dragapult observations."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
import platform
from pathlib import Path
import statistics
import subprocess
from time import perf_counter

from poketcgsim.agents.baselines.s6_heuristic_1 import observation, policy
from poketcgsim.agents.baselines.s6_heuristic_1.run import run_baseline
from poketcgsim.replay.history import CARD_EFFECT_REVISION, ENGINE_VERSION
from poketcgsim.replay.snapshot import state_hash
from poketcgsim.rules.engine import RULESET, REVISION
from poketcgsim.storage.official_decks import ROSTER, load_reference
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot

ROOT = DEFAULT_SCHEMAS.parents[1]
SEEDS = (42, 43, 20261220)
TARGET_SEEDS = tuple(range(12))
BUD = 'official:46662'
LINE = {'official:46779', 'official:46780', 'official:48656'}


def candidate_detail(candidate, obs):
    action = candidate.action
    definitions = obs['visible_definitions']
    def name(card):
        return definitions[card].id if card in definitions else card
    field_target = next(({'owner': owner, 'location': 'active' if p == board['active'] else 'bench',
                          'top_printing': name(p.stack[-1])}
                         for owner, board in enumerate(obs['players']) for p in policy.pokemon_field(board)
                         if action.target in p.stack), None)
    return {'kind': action.kind, 'card': name(action.card), 'target': name(action.target), 'target_field': field_target,
            'payment': [name(c) for c in action.payment], 'score': candidate.score,
            'factors': [{'code': f.code, 'value': f.value} for f in candidate.factors]}


class DragapultAudit:
    def __init__(self, seed, first, cases):
        self.seed, self.first, self.cases = seed, first, cases
        self.counts = Counter()
        self.first_attack = None
        self.phantom_turn = None

    def save_case(self, key, before, decision, obs, alternatives):
        if key in self.cases:
            return
        self.cases[key] = {'seed': self.seed, 'first': self.first, 'decks': ['rayquaza', 'dragapult'],
                           'step_before_action': before.step, 'turn': before.turn, 'state_hash': state_hash(before),
                           'actor': before.current, 'public_fields': [[{'printing': obs['visible_definitions'][p.stack[-1]].id,
                               'damage': p.damage, 'energy_types': [obs['visible_definitions'][c].energy_type for c in p.attached],
                               'location': 'active' if p == board['active'] else 'bench'}
                               for p in policy.pokemon_field(board)] for board in obs['players']],
                           'selected': candidate_detail(decision.selected, obs),
                           'alternatives': [candidate_detail(c, obs) for c in alternatives[:8]]}

    def __call__(self, before, decision, obs, after, events):
        action = decision.selected.action
        if action.actor == 1:
            card = obs['visible_definitions'].get(action.card)
            if action.kind in ('setup_active', 'bench', 'poffin_search') and card and card.id == BUD:
                self.counts['budew_deployed'] += 1
            active = obs['players'][1]['active']
            if action.kind == 'attack' and active:
                active_def = obs['visible_definitions'][active.stack[-1]]
                self.first_attack = before.turn if self.first_attack is None else self.first_attack
                if active_def.id == BUD:
                    self.counts['budew_attacks'] += 1
                if active_def.id == 'official:48656' and action.target == '1':
                    self.phantom_turn = before.turn if self.phantom_turn is None else self.phantom_turn
            if action.kind == 'setup_active' and card and card.id != BUD:
                options = [c for c in decision.candidates if c.action.kind == 'setup_active' and
                           obs['visible_definitions'][c.action.card].id == BUD]
                if options:
                    self.counts['budew_setup_alternative'] += 1
                    self.save_case('budew_setup_alternative', before, decision, obs, options)
            if action.kind == 'poffin_search' and card and card.id != BUD:
                options = [c for c in decision.candidates if c.action.card and
                           obs['visible_definitions'].get(c.action.card) and obs['visible_definitions'][c.action.card].id == BUD]
                if options:
                    self.counts['budew_poffin_alternative'] += 1
                    self.save_case('budew_poffin_alternative', before, decision, obs, options)
            if action.kind == 'attach':
                target = next(p for p in policy.pokemon_field(obs['players'][1]) if p.stack[0] == action.target)
                if obs['visible_definitions'][target.stack[-1]].id not in LINE:
                    options = [c for c in decision.candidates if c.action.kind == 'attach' and any(
                        p.stack[0] == c.action.target and obs['visible_definitions'][p.stack[-1]].id in LINE
                        for p in policy.pokemon_field(obs['players'][1]))]
                    if options:
                        self.counts['energy_other_with_line_alternative'] += 1
                        self.save_case('energy_other_with_line_alternative', before, decision, obs, options)
            if action.kind == 'end_turn' and before.turn <= 6 and not before.players[1].attached_energy:
                self.counts['early_turn_without_manual_attachment'] += 1
                if any(c.action.kind == 'attach' for c in decision.candidates):
                    self.counts['early_turn_attachment_available'] += 1
        for event in events[1:]:
            if event.kind == 'knockout' and event.actor == 1 and any(before.definition(c).id == 'official:46780' for c in event.cards):
                # A full Dragapult stack also contains Drakloak; check the top of the pre-action field.
                if any(p.stack[0] in event.cards and before.definition(p.stack[-1]).id == 'official:46780'
                       for p in ((before.players[1].active,) if before.players[1].active else ()) + before.players[1].bench):
                    self.counts['drakloak_knockouts'] += 1
                    self.save_case('drakloak_knockout', before, decision, obs, [])

    def summary(self):
        return {'seed': self.seed, 'first': self.first, 'first_attack_turn': self.first_attack,
                'first_phantom_dive_turn': self.phantom_turn, **dict(self.counts)}


def metadata(snapshot):
    decks = []
    for deck_id in ROSTER:
        deck = snapshot.deck(deck_id)
        reference = load_reference(deck)
        decks.append({'deck_id': deck_id, 'version_id': deck.version_id, 'deck_code': reference['deck_code'],
                      'recipe_hash': deck.recipe_hash})
    return {'ai_version': policy.AI_VERSION, 'policy': 'deck', 'baseline_sources': {
                Path(module.__file__).name: sha256(Path(module.__file__).read_bytes()).hexdigest() for module in (policy, observation)},
            'engine_version': ENGINE_VERSION, 'ruleset': RULESET, 'definition_revision': REVISION,
            'card_effect_revision': CARD_EFFECT_REVISION, 'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
            'working_tree_dirty': bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True).strip()),
            'environment': {'platform': platform.platform(), 'python': platform.python_version(), 'processor': platform.processor()},
            'decks': decks, 'seeds': list(SEEDS), 'targeted_seeds': list(TARGET_SEEDS), 'step_limit': policy.AI_STEP_LIMIT,
            'training_parameters': None, 'search_budget': None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')
    started = perf_counter()
    runs = [run_baseline(snapshot, decks, seed, first) for seed in SEEDS for decks in combinations(ROSTER, 2) for first in (0, 1)]
    cases, targeted = {}, []
    for seed in TARGET_SEEDS:
        for first in (0, 1):
            audit = DragapultAudit(seed, first, cases)
            report = run_baseline(snapshot, ('rayquaza', 'dragapult'), seed, first, on_decision=audit)
            targeted.append({**report, 'audit': audit.summary()})
    completed = [r for r in runs if r['completed']]
    wins = Counter(r['decks'][r['winner']] for r in completed if r['winner'] is not None)
    seconds = sum(r['seconds'] for r in runs)
    steps = sum(r['steps'] for r in runs)
    summary = {'matches': len(runs), 'completed': len(completed), 'draws': sum(r['winner'] is None for r in completed),
               'incomplete': len(runs)-len(completed), 'wins': dict(wins), 'steps': steps,
               'seconds': seconds, 'median_match_seconds': statistics.median(r['seconds'] for r in runs),
               'matches_per_second': len(runs)/seconds, 'actions_per_second': steps/seconds,
               'mean_decision_ms': 1000*sum(r['decision_seconds'] for r in runs)/steps,
               'targeted_matches': len(targeted), 'targeted_completed': sum(r['completed'] for r in targeted),
               'elapsed_seconds': perf_counter()-started}
    result = {'metadata': metadata(snapshot), 'summary': summary, 'runs': runs, 'targeted_runs': targeted, 'problem_candidates': cases}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print('Problem candidate keys:', ', '.join(cases))


if __name__ == '__main__':
    main()
