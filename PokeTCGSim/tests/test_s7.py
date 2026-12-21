import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from random import Random

from poketcgsim.agents.analysis import detect_problems, inspect_decision, compare_branches
from poketcgsim.agents.counterfactual import compare_decision
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.sampling import sample_decision_state, public_known_hand
from poketcgsim.replay.snapshot import state_hash, validate_state
from poketcgsim.simulation.ai_match import run_ai_match
from poketcgsim.storage.problem_scenarios import save_problem, load_problem, list_problems
from poketcgsim.ui.session import ManualMatch
from test_s5 import SNAPSHOT, scenario, submit


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.match, report = run_ai_match(SNAPSHOT, ('rayquaza', 'dragapult'), seed=42, policy='baseline')
        assert report['completed']
        cls.problems = detect_problems(cls.match.history)
        cls.problem = next(p for p in cls.problems if p.alternative is not None and cls.match.history.path[p.position-1].state.phase == 'main')

    def test_sampling_hidden_zone_permutation_and_rng_invariance(self):
        match = scenario(('rayquaza', 'dragapult'), ({'active': ['50396'], 'hand': ['46442'], 'top': ['50609']}, {'active': ['46779'], 'hand': ['50855']}))
        state = match._state
        obs = agent_observation(state, 0)
        obs['known_top'] = ('official:50609',)
        opponent = state.players[1]
        obs['known_opponent_hand'] = opponent.hand  # explicit known reveal test fixture
        own = state.players[0]
        changed = state.board(0, replace(own, deck=tuple(reversed(own.deck)), prizes=tuple(reversed(own.prizes))))
        changed = changed.board(1, replace(opponent, hand=opponent.deck[:1], deck=opponent.hand+opponent.deck[1:], prizes=tuple(reversed(opponent.prizes))))
        changed = replace(changed, rng=Random(99).getstate())
        first = sample_decision_state(state, obs, 7)
        second = sample_decision_state(changed, obs, 7)
        self.assertEqual(first, second)
        self.assertEqual(first.definition(first.players[0].deck[0]).id, 'official:50609')
        self.assertTrue(set(obs['known_opponent_hand']) <= set(first.players[1].hand))
        self.assertEqual(first.players[0].hand, own.hand)
        self.assertNotEqual(sample_decision_state(state, obs, 8), first)
        validate_state(first)

    def test_search_and_top_choice_sampling_preserve_visible_membership(self):
        from poketcgsim.rules.engine import legal_actions
        match = scenario(('rayquaza', 'dragapult'), ({'active': ['50396'], 'hand': ['46442']}, {'active': ['46779']}))
        submit(match, 'cyan')
        state = match._state
        self.assertEqual(state.phase, 'cyan_search')
        obs = agent_observation(state, 0)
        sampled = sample_decision_state(state, obs, 90)
        self.assertEqual(set(sampled.players[0].deck), set(state.players[0].deck))
        self.assertEqual(set(legal_actions(sampled)), set(legal_actions(state)))
        match = scenario(('dragapult', 'rayquaza'), ({'active': ['46779', '46780']}, {'active': ['50396']}))
        submit(match, 'scouting_orders')
        state = match._state
        obs = agent_observation(state, 0)
        sampled = sample_decision_state(state, obs, 90)
        self.assertEqual(set(sampled.players[0].deck[:2]), set(state.players[0].deck[:2]))
        self.assertEqual(set(legal_actions(sampled)), set(legal_actions(state)))
        history = self.match.history
        position = next(i for i, entry in enumerate(history.path) if i and history.path[i-1].state.phase in ('cyan_search', 'poffin_search') and entry.decision and len(entry.decision.candidates) > 1)
        decision = history.path[position].decision
        alternative = next(i for i in range(len(decision.candidates)) if i != decision.selected_index)
        report = compare_decision(history, position, alternative, samples=2, step_limit=20)
        self.assertEqual(len(report['pairs']), 2)

    def test_hidden_setup_sampling_and_budew_comparison(self):
        match, _ = run_ai_match(SNAPSHOT, ('rayquaza', 'dragapult'), seed=1, policy='baseline')
        history = match.history
        position = next(i for i, entry in enumerate(history.path) if entry.action and entry.action.actor == 1 and entry.action.kind == 'setup_active')
        before = history.path[position-1].state
        obs = agent_observation(before, 1)
        self.assertIsNone(obs['players'][0]['active'])
        sampled = sample_decision_state(before, obs, 22)
        self.assertIsNotNone(sampled.players[0].active)
        opponent = before.players[0]
        other_basic = next(c for c in opponent.deck if before.definition(c).kind == 'basic')
        changed = before.board(0, replace(opponent, active=replace(opponent.active, stack=(other_basic,)),
                                         deck=tuple(c for c in opponent.deck if c != other_basic)+opponent.active.stack))
        self.assertEqual(agent_observation(changed, 1), obs)
        self.assertEqual(sample_decision_state(changed, obs, 22), sampled)
        decision = history.path[position].decision
        alternative = next(i for i, c in enumerate(decision.candidates) if before.definition(c.action.card).id == 'official:46662')
        self.assertTrue(any(p.position == position and p.category == 'disruption' and p.alternative == alternative for p in detect_problems(history)))
        result = compare_decision(history, position, alternative, samples=2, step_limit=400)
        self.assertEqual(result['summary']['paired_complete'], 2)
        self.assertTrue(all(pair[key]['prizes_taken'] >= 0 and pair[key]['prizes_lost'] >= 0 for pair in result['pairs'] for key in ('original', 'alternative')))

    def test_detect_inspect_and_paired_reproduction(self):
        history = self.match.history
        p = self.problem
        original = history.path[p.position-1].hash
        current = history.current.hash
        inspector = inspect_decision(history, p.position)
        self.assertIsNone(inspector['observation']['players'][1-p.actor]['hand'])
        self.assertTrue(inspector['plan'])
        a = compare_decision(history, p.position, p.alternative, samples=3, seed=91)
        b = compare_decision(history, p.position, p.alternative, samples=3, seed=91)
        self.assertEqual(a, b)
        self.assertEqual(len(a['pairs'])+a['rejected_samples'], 3)
        self.assertEqual(history.path[p.position-1].hash, original)
        self.assertEqual(history.current.hash, current)
        self.assertGreater(a['summary']['paired_complete'], 0)
        for pair in a['pairs']:
            self.assertIn('sample_hash', pair)
            self.assertIn('first_attack_turn', pair['alternative'])
        for owner in (0, 1):
            # Reconstructed public knowledge must be consistent with the actual
            # replay, but its reconstruction never reads the actual hand.
            known = public_known_hand(history.path[:p.position], owner)
            self.assertTrue(set(known) <= set(history.path[p.position-1].state.players[owner].hand))
        capped = compare_decision(history, p.position, p.alternative, samples=2, step_limit=1)
        self.assertEqual(capped['summary']['paired_complete'], 0)
        self.assertIsNone(capped['summary']['win_rate_difference'])

    def test_problem_save_and_restore(self):
        p = self.problem
        h = self.match.history
        report = compare_decision(h, p.position, p.alternative, samples=2)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'problem.ptcgscenario.json'
            save_problem(path, h, p.position, p.category, p.reason, report)
            document, loaded = load_problem(path)
            self.assertEqual(loaded.position, p.position)
            self.assertEqual(loaded.path[p.position-1].hash, h.path[p.position-1].hash)
            self.assertEqual(document['comparison']['summary'], report['summary'])
            self.assertEqual(ManualMatch.from_history(loaded).history.current.hash, h.path[p.position].hash)
            self.assertEqual(list_problems(directory)[0]['category'], p.category)

    def test_detection_distinguishes_legal_winning_opportunity_from_loss(self):
        from poketcgsim.agents.policy import choose, Decision
        match = scenario(('lucario', 'dragapult'), ({'active': ['43761', '50912'], 'energy': ['50752', '50752'], 'bench': [['43761']], 'hand': ['50752']}, {'active': ['46779', '46780']}))
        self.assertEqual(detect_problems(match.history), ())
        obs = agent_observation(match._state, 0)
        original = choose(obs, 'lucario', 'deck', 12)
        self.assertEqual(original.selected.action.kind, 'attack')
        index = next(i for i, c in enumerate(original.candidates) if c.action.kind == 'end_turn')
        deliberately_weak = Decision(index, original.candidates)
        match._commit_actions((deliberately_weak.selected.action,), deliberately_weak)
        categories = {p.category for p in detect_problems(match.history)}
        self.assertTrue({'win', 'knockout', 'attack_delay'} <= categories)

    def test_intervention_branch_and_ai_resume_replay(self):
        match, _ = run_ai_match(SNAPSHOT, ('rayquaza', 'dragapult'), seed=42, step_limit=22)
        original = match.history.branch.snapshots
        position = next(i for i, e in enumerate(match.history.path) if e.state.phase == 'main' and i < len(original)-1)
        match.seek(position)
        match.intervene()
        self.assertIsNotNone(match.intervention_actor)
        view = match.view()
        self.assertIsNone(view['players'][1-match.intervention_actor]['hand'])
        match.submit(0, view['generation'])
        self.assertTrue(match.history.current.intervention)
        self.assertEqual(match.history.branches['main'].snapshots, original)
        match.return_to_ai()
        match.ai_step()
        self.assertEqual(match.history.current.operator, 'ai')
        branches = compare_branches(match.history, 'main', match.history.branch_id)
        self.assertEqual(branches['shared_step'], match.history.path[position].state.step)
        self.assertEqual(branches['branches'][1]['intervention_actions'], 1)
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory)/'intervention.ptcgreplay.json'
            match.save_replay(file)
            restored = ManualMatch.from_replay(file)
            self.assertEqual(restored.history.current.hash, match.history.current.hash)
            self.assertTrue(any(e.intervention for e in restored.history.path))

    def test_gui_problem_browser_and_intervention(self):
        from PySide6.QtWidgets import QApplication
        from poketcgsim.ui.desktop import MatchWindow
        from poketcgsim.ui.analysis_dialog import ProblemBrowser
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        app = QApplication.instance() or QApplication([])
        window = MatchWindow(SNAPSHOT)
        window.images.online = False
        match, _ = run_ai_match(SNAPSHOT, ('rayquaza', 'dragapult'), seed=42, policy='baseline')
        window.session = match
        window.show()
        match.set_full_info(True)
        window.render()
        self.assertTrue(window.problem_button.isVisible())
        dialog = ProblemBrowser(window)
        self.assertGreater(dialog.listing.count(), 0)
        dialog.listing.setCurrentRow(0)
        dialog.jump()
        self.assertEqual(match.history.position, dialog.problems[0].position)
        window.seek_replay(dialog.problems[0].position-1)
        window.intervene_or_resume()
        self.assertIsNotNone(match.intervention_actor)
        self.assertFalse(window.problem_button.isVisible())
        window.intervene_or_resume()
        window.stop_play()
        self.assertTrue(match.spectator)
        window.close()
        app.processEvents()
