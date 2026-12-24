"""S12 approved Bubble Energy correction and rule-version boundaries."""
import unittest
import json
import importlib.util
from pathlib import Path
from dataclasses import replace

from poketcgsim.domain.game import Attack, Definition
from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
from poketcgsim.rules.engine import apply_action, legal_actions, start_game, REVISION
from poketcgsim.replay.snapshot import validate_state, save_state, load_state


def followup_probe(name):
    path = Path(__file__).resolve().parents[1] / 'benchmarks/s12_followup_audit.py'
    spec = importlib.util.spec_from_file_location('s12_followup_audit', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, name)()


def bubble_scene(pokemon_type='water', energy='official:50547'):
    basic = Definition('test-s12-basic', 'basic', hp=200, retreat=0,
                       pokemon_type=pokemon_type, attack=Attack('test', 1, 20))
    definitions = (basic, OFFICIAL_DEFINITIONS['official:50547'], OFFICIAL_DEFINITIONS['official:47905'])
    deck = (basic.id,) * 20 + ('official:50547',) * 20 + ('official:47905',) * 20
    state = start_game((deck, deck), definitions, 42)
    while state.phase != 'main':
        actions = legal_actions(state)
        state, _ = apply_action(state, next((a for a in actions if a.kind == 'setup_done'), actions[0]))
    board = state.players[0]
    if not any(state.definition(c).id == energy for c in board.hand):
        card = next(c for c in board.deck if state.definition(c).id == energy)
        board = replace(board, deck=tuple(c for c in board.deck if c != card), hand=board.hand + (card,))
    board = replace(board, active=replace(board.active, conditions=('confused',), paralysis_until=3))
    state = replace(state.board(0, board), turn=3, current=0)
    validate_state(state)
    action = next(a for a in legal_actions(state) if a.kind == 'attach' and state.definition(a.card).id == energy)
    return state, action


class S12QualityTests(unittest.TestCase):
    def test_bubble_recovers_paralysis_and_conditions_and_restores_attack(self):
        state, action = bubble_scene()
        self.assertFalse(any(a.kind == 'attack' for a in legal_actions(state)))
        after, events = apply_action(state, action)
        active = after.players[0].active
        self.assertEqual(active.paralysis_until, 0)
        self.assertEqual(active.conditions, ())
        self.assertTrue(any(a.kind == 'attack' for a in legal_actions(after)))
        validate_state(after)
        self.assertEqual((after, events), apply_action(load_state(save_state(state)), action))
        self.assertEqual(load_state(save_state(after)), after)

    def test_bubble_does_not_remove_a_non_status_attack_restriction(self):
        state, action = bubble_scene()
        board = state.players[0]
        state = state.board(0, replace(board, active=replace(board.active, attack_lock_turn=3)))
        after, _ = apply_action(state, action)
        self.assertEqual(after.players[0].active.paralysis_until, 0)
        self.assertEqual(after.players[0].active.attack_lock_turn, 3)
        self.assertFalse(any(a.kind == 'attack' for a in legal_actions(after)))

    def test_basic_water_energy_does_not_recover_status(self):
        state, action = bubble_scene(energy='official:47905')
        after, _ = apply_action(state, action)
        self.assertEqual(after.players[0].active.paralysis_until, 3)
        self.assertEqual(after.players[0].active.conditions, ('confused',))

    def test_bubble_on_non_water_does_not_recover_status(self):
        state, action = bubble_scene('psychic')
        after, _ = apply_action(state, action)
        self.assertEqual(after.players[0].active.paralysis_until, 3)
        self.assertEqual(after.players[0].active.conditions, ('confused',))

    def test_pre_fix_state_cannot_be_silently_resumed(self):
        state, _ = bubble_scene()
        self.assertEqual(REVISION, '5')
        for old_revision in ('2', '3', '4'):
            document = json.loads(save_state(state))
            document['state']['definition_revision'] = old_revision
            with self.assertRaisesRegex(ValueError, 'incompatible ruleset'):
                load_state(json.dumps(document))

    def test_golden_flame_is_fire_only_as_printed_in_card_image(self):
        result = followup_probe('golden_flame')
        self.assertFalse(result['actual_electric_selection'])
        self.assertTrue(result['control_fire_selection'])

    def test_rare_candy_recovers_paralysis_and_restores_retreat(self):
        result = followup_probe('rare_candy')
        self.assertEqual(result['actual_paralysis_until'], 0)
        self.assertTrue(result['actual_retreat_available'])
