"""S12 read-only follow-up: approved fix and newly discovered effect defects.

No matches are played; fixtures reuse unchanged official recipes and tests.
Run with PYTHONPATH=PokeTCGSim/src;.python-deps;PokeTCGSim/tests.
"""
import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from test_s12_quality import bubble_scene
from test_s4_batch import batch_fixture
from poketcgsim.agents.versions import is_supported
from poketcgsim.domain.game import Pokemon
from poketcgsim.rules.engine import apply_action, legal_actions, REVISION
from poketcgsim.replay.snapshot import validate_state
from poketcgsim.replay.history import CARD_EFFECT_REVISION
from poketcgsim.storage.snapshot import content_hash

ROOT = Path(__file__).resolve().parents[1]


def bubble_fix():
    state, action = bubble_scene()
    after, _ = apply_action(state, action)
    result = {'id': 'S12-A-001', 'status': 'fixed',
              'paralysis_until': after.players[0].active.paralysis_until,
              'attack_available': any(a.kind == 'attack' for a in legal_actions(after))}
    assert result['paralysis_until'] == 0 and result['attack_available']
    return result


def golden_flame():
    state = batch_fixture('golden_flame')._state
    board = state.players[0]
    electric = next(c for c in board.deck if state.definition(c).energy_type == 'electric')
    fire = board.hand[0]
    state = state.board(0, replace(board, hand=(electric,) + board.hand[1:],
                        deck=tuple(fire if c == electric else c for c in board.deck)))
    validate_state(state)
    payments = [a.payment for a in legal_actions(state) if a.kind == 'golden_flame']
    result = {'id': 'S12-A-002', 'status': 'retracted_false_positive',
              'source': 'https://www.pokemon-card.com/card-search/details.php/card/48543/',
              'visual_source': 'https://www.pokemon-card.com/assets/images/card_images/large/M2a/048543_P_HIBIKINOHOUOUEX.jpg',
              'correction': 'Official card image specifies basic Fire Energy; text extraction omitted the Fire icon. Existing restriction is correct.',
              'recipe': 'rayquaza-v1.0', 'fixture': 'existing two-Ho-Oh fixture; one fire hand card exchanged with electric from deck',
              'expected_electric_selection': False,
              'actual_electric_selection': any(electric in p for p in payments),
              'control_fire_selection': any(state.definition(c).energy_type == 'fire' for p in payments for c in p)}
    assert not result['actual_electric_selection'] and result['control_fire_selection']
    return result


def rare_candy():
    state = batch_fixture('ultra_ball')._state
    board = state.players[0]
    pool = list(board.deck + board.hand + board.prizes + board.discard + board.active.stack)
    for pokemon in board.bench:
        pool.extend(pokemon.stack + pokemon.attached)

    def take(identifier):
        card = next(c for c in pool if state.definition(c).id == identifier)
        pool.remove(card)
        return card

    active = Pokemon((take('official:45893'),), paralysis_until=3)
    evolved = take('official:48596')
    # Resolve the exact registered printing, not a guessed ID.
    from poketcgsim.effects.catalog import BY_ID
    candy = next(c for c in pool if state.definition(c).id in BY_ID
                 and BY_ID[state.definition(c).id].handler == 'rare_candy')
    pool.remove(candy)
    bench = Pokemon((take('official:43761'),))
    active = replace(active, attached=tuple(take('official:50752') for _ in range(3)))
    state = state.board(0, replace(board, active=active, bench=(bench,), hand=(candy, evolved),
                                  deck=tuple(pool[:-6]), prizes=tuple(pool[-6:]), discard=()))
    validate_state(state)
    action = next(a for a in legal_actions(state) if a.kind == 'rare_candy' and a.target == active.stack[0])
    after, _ = apply_action(state, action)
    validate_state(after)
    result = {'id': 'S12-A-003', 'status': 'fixed_controlled_state',
              'source': 'https://www.pokemon-card.com/howtoplay/',
              'recipe': 'lucario-v2.1', 'fixture': 'controlled paralyzed Duskull, three steel attached, Rare Candy to Dusknoir',
              'expected_paralysis_until': 0, 'actual_paralysis_until': after.players[0].active.paralysis_until,
              'actual_retreat_available': any(a.kind == 'retreat' for a in legal_actions(after)),
              'live_match_reachability_and_incidence': 'not established'}
    control = after.board(0, replace(after.players[0], active=replace(after.players[0].active, paralysis_until=0)))
    result['control_retreat_available'] = any(a.kind == 'retreat' for a in legal_actions(control))
    assert result['actual_paralysis_until'] == 0 and result['actual_retreat_available'] and result['control_retreat_available']
    return result


def main():
    old = json.loads((ROOT / 'benchmarks/S12_INITIAL_AUDIT.json').read_text(encoding='utf-8'))
    result = {'schema': 's12-followup-audit-2', 'status': 'identified_issues_resolved_full_audit_incomplete',
              'rule_revision': REVISION, 'card_effect_revision': CARD_EFFECT_REVISION,
              'previous_audit_hash': content_hash(old),
              'findings': [bubble_fix(), golden_flame(), rare_candy()],
              'candidate_availability': {k: {'id': d['id'], 'available': is_supported(d['id'])}
                                         for k, d in old['candidate_availability'].items()},
              'new_strength_matches': 0, 'independent_seeds_consumed': [],
              'sources': {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest()
                          for p in sorted((ROOT / 'src').rglob('*.py'))}}
    path = ROOT / 'benchmarks/S12_FOLLOWUP_AUDIT.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    validation = ROOT / 'benchmarks/S12_RULE_FIX_VALIDATION.json'
    summary = {**result, 'schema': 's12-champion-audit-2', 'champion_selected': False,
               'saved_candidate_settings': old['saved_candidate_settings'], 'recipes': old['recipes'],
               'snapshot_hash': old['snapshot_hash'], 'initial_audit': 'S12_INITIAL_AUDIT.json',
               'validation': json.loads(validation.read_text(encoding='utf-8')) if validation.exists() else None,
               'comparison_results': None, 'confidence_intervals': None, 'tactical_match_metrics': None,
               'throughput': None,
               'resources': {'budget_seconds': 7200, 'inherited_functional_reservation_seconds': 400,
                             'previous_functional_reservation_seconds': 500,
                             'current_functional_reservation_seconds': 300, 'cumulative_seconds': 1200,
                             'new_strength_evaluation_seconds': 0, 'temperature_c': None}}
    (ROOT / 'benchmarks/S12_CHAMPION_RESULTS.json').write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('status', 'findings', 'candidate_availability')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
