import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from poketcgsim.agents.baselines.s6_heuristic_1.run import run_baseline
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.policy import choose
from poketcgsim.agents.profiles import analyze_confirmed_deck, PROFILES
from poketcgsim.agents.versions import BASELINE, CURRENT
from poketcgsim.simulation.compare_ai import compare_match
from poketcgsim.simulation.ai_match import run_ai_match
from poketcgsim.storage.official_decks import ROSTER
from poketcgsim.ui.session import ManualMatch
from test_s5 import SNAPSHOT, scenario, submit


def decision(match):
    obs = agent_observation(match._state, match.current, match.history.path)
    return choose(obs, match.deck_records[match.current]['deck_id'], 'deck', 1000045)


class StrategyTests(unittest.TestCase):
    def test_budew_context_varies_with_first_player(self):
        found = []

        def inspect(before, old, obs, after, events):
            if before.step != 3:
                return
            obs = {**obs, 'first': before.first}
            new = choose(obs, 'dragapult', 'deck', 1000004)
            alternative = choose({**obs, 'first': 1}, 'dragapult', 'deck', 1000004)
            self.assertEqual(obs['visible_definitions'][old.selected.action.card].id, 'official:46779')
            self.assertEqual(obs['visible_definitions'][new.selected.action.card].id, 'official:46662')
            self.assertEqual(obs['visible_definitions'][alternative.selected.action.card].id, 'official:46779')
            found.append(True)

        run_baseline(SNAPSHOT, ('rayquaza', 'dragapult'), 1, 0, on_decision=inspect)
        self.assertEqual(found, [True])

    def test_dragapult_energy_priority_and_draw_before_evolving(self):
        match = scenario(('dragapult', 'rayquaza'), ({'active': ['46662'], 'bench': [['46779', '46780']], 'hand': ['50609', '48307', '48656']}, {'active': ['50396']}))
        options = decision(match).candidates
        evolve = next(c for c in options if c.action.kind == 'evolve')
        draw = next(c for c in options if c.action.kind == 'scouting_orders')
        self.assertGreater(draw.score, evolve.score)
        attachment = [c for c in options if c.action.kind == 'attach']
        self.assertEqual(max(attachment, key=lambda c: c.score).action.target, match._state.players[0].bench[0].stack[0])

    def test_bomb_does_not_hand_over_final_prize(self):
        match = scenario(('lucario', 'rayquaza'), ({'active': ['43761', '50912'], 'energy': ['50752', '50752'], 'bench': [['45893', '46726']]}, {'active': ['50396']}))
        other = match._state.players[1]
        match._state = match._state.board(1, replace(other, prizes=other.prizes[:1], deck=other.deck+other.prizes[1:]))
        match._reset_history()
        self.assertNotEqual(decision(match).selected.action.kind, 'bomb')

    def test_academy_not_used_without_executable_copy_attack(self):
        match = scenario(('slowking', 'rayquaza'), ({'active': ['45977', '45978'], 'hand': ['45939', '45922']}, {'active': ['50396']}))
        submit(match, 'stadium_play')
        options = decision(match).candidates
        self.assertTrue(any(c.action.kind == 'academy' for c in options))
        self.assertNotEqual(decision(match).selected.action.kind, 'academy')

    def test_confirmed_roster_role_analysis_and_generic_strategy(self):
        self.assertEqual(set(PROFILES), set(ROSTER))
        for deck in ROSTER:
            report = analyze_confirmed_deck(SNAPSHOT.deck(deck))
            self.assertTrue(report['energy_requirements'])
            self.assertEqual(report['profile']['strategy'], 'generic')
            self.assertTrue(any('attacker' in roles for roles in report['roles'].values()))
        drag = analyze_confirmed_deck(SNAPSHOT.deck('dragapult'))
        self.assertIn('disruption', drag['roles']['official:46662'])
        self.assertIn('46779', drag['profile']['future'])
        match = scenario(('dragapult', 'rayquaza'), ({'active': ['46779']}, {'active': ['50396']}))
        obs = agent_observation(match._state, 0)
        self.assertIn(choose(obs, 'new-deck', 'deck', 11).selected.action, obs['actions'])

    def test_baseline_version_and_mixed_mirror(self):
        decks = ('rayquaza', 'dragapult')
        match, report = run_ai_match(SNAPSHOT, decks, seed=42, policy='baseline')
        frozen = run_baseline(SNAPSHOT, decks, 42, 0)
        self.assertEqual(report['ai_version'], BASELINE)
        self.assertEqual(report['state_hash'], frozen['state_hash'])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'baseline.ptcgreplay.json'
            match.save_replay(path)
            restored = ManualMatch.from_replay(path)
            self.assertEqual(restored.history.ai_version, BASELINE)
            self.assertEqual(restored.history.current.hash, match.history.current.hash)
        mixed = compare_match(SNAPSHOT, ('water', 'water'), (CURRENT, BASELINE), 42, 0)
        self.assertTrue(mixed['completed'])
        self.assertIn(mixed['winner'], (0, 1, None))


class RestrictionUiTests(unittest.TestCase):
    def test_shared_attack_restriction_live_replay_and_expiry(self):
        from PySide6.QtWidgets import QApplication, QLabel
        from poketcgsim.ui.desktop import MatchWindow
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        app = QApplication.instance() or QApplication([])
        match = scenario(('water', 'rayquaza'), ({'active': ['46705', '48932'], 'energy': ['47905']}, {'active': ['50396']}))
        submit(match, 'attack')
        window = MatchWindow(SNAPSHOT)
        window.images.online = False
        window.session = match
        window.show()
        match.seek(match.history.position)
        window.render()
        labels = window.findChildren(QLabel, 'attack_restriction')
        self.assertTrue(any('次の自分の番：ワザ不可' in label.text() for label in labels))
        match.resume()
        submit(match, 'end_turn')
        match.seek(match.history.position)
        window.render()
        pokemon = match._state.players[0].active
        self.assertIn('この番：ワザ不可', window.restriction_labels(pokemon))
        self.assertIn('この番：にげる不可', window.restriction_labels(replace(pokemon, retreat_lock_turn=match._state.turn)))
        self.assertFalse(window.restriction_labels(replace(pokemon, attack_lock_turn=match._state.turn-1)))
        window.close()
        app.processEvents()
