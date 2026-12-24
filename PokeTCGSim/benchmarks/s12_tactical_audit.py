"""S12-A/B: retained-rule inventory and frozen AI on existing synthetic cases.

No learning, configuration registration, new recipes or strength-evaluation games.
Known winning paths are retained J2 test certificates, not a new search algorithm.
"""
import json
import sys
import time
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from s11_planner_cases import fixtures as core_fixtures
from s11_deck_cases import fixtures as deck_fixtures
from s12_quality_audit import CANDIDATES
from poketcgsim.domain.game import Action
from poketcgsim.agents.versions import observe_version, choose_version, is_supported
from poketcgsim.agents.observation import KnownTopTracker
from poketcgsim.agents.planner.adapter import PlannerEntry
from poketcgsim.agents.search.core import information_key
from poketcgsim.rules.engine import apply_action, legal_actions, field, REVISION
from poketcgsim.replay.snapshot import validate_state, state_hash
from poketcgsim.replay.history import CARD_EFFECT_REVISION
from poketcgsim.storage.snapshot import load_snapshot, DEFAULT_SCHEMAS
from poketcgsim.storage.official_decks import load_reference, ROSTER
from poketcgsim.simulation.official_match import available_definitions, printing_ids
from poketcgsim.agents.optimize import write_json


def cases():
    # Deliberately exclude old injected missing-sampler/tiny-budget cases: the
    # candidate configurations in this comparison must remain unchanged.
    core = [(label, deck, state, 'tactical_hypothesis', None) for label, deck, state, _ in core_fixtures()
            if label not in ('node-fallback', 'sampler-fallback', 'goal-maintenance')]
    old = json.loads((ROOT / 'benchmarks/s11-j2-cases.json').read_text(encoding='utf-8'))
    certificates = {c['label']: c['selective'] for c in old['cases']}
    for label, deck, state in deck_fixtures():
        report = certificates[label]
        route = report['baseline_route'] or report['alternative_route']
        actual = state
        for raw in route['path']:
            action = Action(raw['actor'], raw['kind'], raw['target'], raw['card'], tuple(raw['payment']))
            assert action in legal_actions(actual), label
            actual, _ = apply_action(actual, action)
        assert actual.phase == 'finished' and actual.winner == state.current, label
        core.append((label, deck, state, 'known_legal_winning_route', len(route['path'])))
    # Existing goal-maintenance fixture with the opponent in immediate KO range.
    label, deck, state, _ = next(x for x in core_fixtures() if x[0] == 'attach-attack')
    own, other = state.players[0], state.players[1]
    state = state.board(1, replace(other, active=replace(other.active, damage=100)))
    proof = state
    for kind in ('attach', 'attack'):
        proof, _ = apply_action(proof, next(a for a in legal_actions(proof) if a.kind == kind))
    count = 2
    while proof.phase != 'finished':
        assert proof.phase == 'prize'
        proof, _ = apply_action(proof, legal_actions(proof)[0]); count += 1
    assert proof.winner == 0
    core.append(('palafin-attach-last-pokemon-win', deck, state, 'known_legal_winning_route', count))
    core.append(('giga-impact-locked', deck, state.board(0, replace(own, active=replace(own.active, attack_lock_turn=3))),
                 'legal_attack_restriction', None))
    _, deck, state, _ = next(x for x in core_fixtures() if x[0] == 'ability-win')
    own, other = state.players[0], state.players[1]
    energy = tuple(c for c in own.deck if state.definition(c).id == 'official:50752')[:2]
    assert len(energy) == 2
    state = state.board(0, replace(own, deck=tuple(c for c in own.deck if c not in energy),
                                   active=replace(own.active, attached=energy)))
    state = state.board(1, replace(other, active=replace(other.active, damage=170),
                                   prizes=other.prizes[:1], deck=other.deck + other.prizes[1:]))
    validate_state(state)
    fatal, _ = apply_action(state, next(a for a in legal_actions(state) if a.kind == 'bomb'))
    while fatal.phase != 'finished':
        assert fatal.phase == 'bomb_prize'
        fatal, _ = apply_action(fatal, legal_actions(fatal)[0])
    assert fatal.winner == 1
    core.append(('fatal-self-bomb-avoidance', deck, state, 'known_immediate_self_loss_action', None))
    _, deck, state, _ = next(x for x in core_fixtures() if x[0] == 'unknown-draw')
    own = state.players[0]
    state = state.board(0, replace(own, deck=own.deck[:1], discard=own.discard + own.deck[1:]))
    core.append(('one-card-deck-resource-risk', deck, state, 'tactical_hypothesis', None))
    return core


def check_hidden_boundary(version, deck, state):
    actor = state.current
    other = state.players[1-actor]
    changed = state.board(1-actor, replace(other, hand=tuple(reversed(other.hand)),
                                           deck=tuple(reversed(other.deck)), prizes=tuple(reversed(other.prizes))))
    changed = replace(changed, rng=Random(88771).getstate())
    entries = (PlannerEntry(state, None, ()),)
    altered_entries = (PlannerEntry(changed, None, ()),)
    original = observe_version(version, state, actor, entries)
    altered = observe_version(version, changed, actor, altered_entries)
    assert information_key(original) == information_key(altered)
    assert original['players'][1-actor]['hand'] is None
    assert not {'rng', 'seed', 'state', 'deck_order', 'prizes'} & set(original)
    own = state.players[actor]
    hidden = set(other.hand + other.deck + other.prizes + own.prizes)
    assert not hidden & set(original['visible_definitions'])
    left = choose_version(version, original, deck, 'deck', 1000042)
    if hasattr(left, 'selective'):
        # Reuse the recorded transition cap, not a new candidate or budget.
        altered['_selective_replay'] = deepcopy(left.selective)
    right = choose_version(version, altered, deck, 'deck', 1000042)
    assert left.selected.action == right.selected.action, (version, deck)
    return {'permitted_observation_equal': True, 'recorded_budget_action_equal': True}


def play_case(version, deck, initial):
    original_hash = state_hash(initial)
    actor = initial.current
    state = initial
    entries = [PlannerEntry(state, None, ())]
    trackers = (KnownTopTracker(0), KnownTopTracker(1))
    rows = []
    for _ in range(16):
        if state.phase == 'finished' or state.turn != initial.turn:
            break
        acting = state.current
        forced_opponent = acting != actor
        if forced_opponent:
            assert state.phase in ('bomb_prize', 'bomb_promote', 'prize', 'promote', 'opponent_switch')
        selected_version = 's6-heuristic-2' if forced_opponent else version
        observation = observe_version(selected_version, state, acting, tuple(entries))
        observation['known_top'] = trackers[acting].known
        start = time.perf_counter()
        decision = choose_version(selected_version, observation, deck, 'common' if forced_opponent else 'deck', 1000042)
        elapsed = time.perf_counter() - start
        action = decision.selected.action
        assert action in legal_actions(state)
        after, events = apply_action(state, action)
        validate_state(after)
        for tracker in trackers:
            tracker.advance(state, action, events)
        entries.append(PlannerEntry(after, action, events, decision))
        rows.append({'kind': action.kind, 'actor': acting, 'forced_opponent': forced_opponent, 'seconds': elapsed,
                     'events': [e.kind for e in events[1:]],
                     'search_triggered': getattr(decision, 'selective', {}).get('triggered'),
                     'search_reason': getattr(decision, 'selective', {}).get('reason')})
        state = after
    assert state_hash(initial) == original_hash
    root_energy = sum(len(p.attached) for p in field(initial.players[actor]))
    final_energy = sum(len(p.attached) for p in field(state.players[actor]))
    return {'actions': rows, 'all_actions_legal': True, 'input_unchanged': True,
            'won': state.phase == 'finished' and state.winner == actor,
            'lost': state.phase == 'finished' and state.winner == 1-actor,
            'finished': state.phase == 'finished', 'phase_after': state.phase,
            'own_turn_ended': state.turn != initial.turn,
            'attacked': any(r['kind'] == 'attack' for r in rows),
            'copy_executed': any(r['kind'] == 'copy_attack' for r in rows),
            'energy_delta': final_energy - root_energy,
            'root_deck_count': len(initial.players[actor].deck), 'final_deck_count': len(state.players[actor].deck),
            'scope': 'at most 16 actual same-turn actions; observed draws may be replanned, not a win guarantee'}


def main():
    start = time.perf_counter()
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')
    definitions = available_definitions()
    inventory = []
    for name in ROSTER:
        deck = snapshot.deck(name)
        reference = load_reference(deck)
        assert reference is not None and deck.size == 60
        entries = []
        for card in reference['cards']:
            ids = ['official:50411-left', 'official:50411-right'] if card['official_id'] == '50411' else ['official:' + card['official_id']]
            assert all(identifier in definitions for identifier in ids)
            entries.append({'official_id': card['official_id'], 'name': card['name'], 'quantity': card['quantity'],
                            'registered': True, 'reference': card['source'],
                            'audit': 'existing source handler + retained regression; not exhaustive interaction coverage'})
        assert all(identifier in definitions for identifier in printing_ids(deck, reference))
        inventory.append({'deck': name, 'version': deck.version_id, 'hash': deck.recipe_hash, 'cards': entries})
    all_cases = cases()
    results = []
    for role, version in CANDIDATES.items():
        assert is_supported(version)
        for label, deck, state, category, route_length in all_cases:
            results.append({'role': role, 'version': version, 'case': label, 'deck': deck,
                            'category': category, 'reference_route_length': route_length,
                            'hidden_boundary': check_hidden_boundary(version, deck, state),
                            **play_case(version, deck, state)})
    result = {'schema': 's12-tactical-audit-1', 'rule_revision': REVISION,
              'card_effect_revision': CARD_EFFECT_REVISION, 'recipes': inventory,
              'cases_per_candidate': len(all_cases), 'results': results,
              'new_strength_games': 0, 'seconds': time.perf_counter() - start,
              'gate': 'no_illegal_action_or_new_confirmed_in_scope_rule_blocker',
              'limitations': ['Synthetic success is not match win rate or strategic optimality.',
                             '16-action horizon cannot establish long-term resource or deck-out avoidance.',
                             'Rules/card interaction audit is targeted, not an exhaustive formal proof.',
                             'Kyurem anti_plasma is outside fixed recipes: no opposing Colress card.',
                             'Poison/burn/sleep check mechanics outside effects in these fixed recipes are not certified.',
                             'Unknown or unregistered newer recipe printings remain blocked before import.'],
              'sources': {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest()
                          for p in sorted((ROOT / 'src').rglob('*.py'))}}
    write_json(ROOT / 'benchmarks/S12_TACTICAL_AUDIT.json', result)
    for role in CANDIDATES:
        rows = [r for r in results if r['role'] == role]
        known = [r for r in rows if r['category'] == 'known_legal_winning_route']
        print(role, 'legal', len(rows), 'known_same_turn_wins', sum(r['won'] for r in known), '/', len(known), flush=True)
    print('audit_seconds', round(result['seconds'], 3), flush=True)


if __name__ == '__main__':
    main()
