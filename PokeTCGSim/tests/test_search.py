import json
import os
from dataclasses import replace
from pathlib import Path
from random import Random
import tempfile
import unittest
from unittest.mock import patch

from poketcgsim.agents.search import config
from poketcgsim.agents.search.adapter import observe_search
from poketcgsim.agents.search.core import Budget, Exhausted, information_key
from poketcgsim.agents.search.policy import choose
from poketcgsim.agents.versions import CURRENT, available_versions, choose_version, observe_version
from poketcgsim.replay.snapshot import state_hash
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.ui.session import ManualMatch
from test_s5 import SNAPSHOT, scenario
from test_s4_batch import batch_fixture


class SearchTests(unittest.TestCase):
    def position(self):
        return scenario(('dragapult', 'rayquaza'), (
            {'active': ['46662'], 'bench': [['46779', '46780']], 'hand': ['50609', '48307', '48656']},
            {'active': ['50396']}))._state

    def test_privacy_determinism_and_source_immutability_all_modes(self):
        state = self.position()
        board = state.players[1]
        # Move an unknown card between opponent hand and deck, permute prizes,
        # own unseen deck and live future RNG while preserving all observations.
        changed = state.board(1, replace(board, hand=board.deck[:1], deck=tuple(reversed(board.deck[1:])), prizes=tuple(reversed(board.prizes))))
        # Original fixture's opponent has no hand; preserve that count as well.
        state = state.board(1, replace(board, hand=board.deck[-1:], deck=board.deck[:-1]))
        changed = changed.board(0, replace(changed.players[0], deck=tuple(reversed(changed.players[0].deck))))
        changed = replace(changed, rng=Random(987).getstate())
        before = state_hash(state)
        for mode in ('beam', 'ismcts', 'hybrid'):
            settings = config.SearchConfig(mode=mode, samples=2, iterations=8, steps=64, rollout=8)
            left, right = observe_search(state, 0, ()), observe_search(changed, 0, ())
            self.assertEqual(information_key(left), information_key(right))
            decision = choose(left, 'dragapult', 12, settings)
            self.assertEqual(decision, choose(right, 'dragapult', 12, settings))
            self.assertIn(decision.selected.action, left['actions'])
            self.assertLessEqual(decision.search['transitions'], settings.steps)
        self.assertEqual(before, state_hash(state))

    def test_beam_plans_attachment_then_attack_and_stops_at_turn(self):
        state = scenario(('water', 'rayquaza'), ({'active': ['46705', '48932'], 'hand': ['47905']}, {'active': ['50396']}))._state
        decision = choose(observe_search(state, 0, ()), 'water', 5,
                          config.SearchConfig(width=8, depth=6, samples=2, steps=100))
        self.assertEqual(decision.selected.action.kind, 'attach')
        plans = [r['plan'] for r in decision.search['candidates']]
        self.assertTrue(any(p[:2] == ['attach', 'attack'] for p in plans), plans)
        self.assertTrue(all('end_turn' not in p[:-1] for p in plans))

    def test_beam_unknown_draw_boundary(self):
        state = self.position()
        decision = choose(observe_search(state, 0, ()), 'dragapult', 12,
                          config.SearchConfig(width=8, depth=8, samples=4, steps=512))
        for candidate in decision.search['candidates']:
            plan = candidate['plan']
            if 'scouting_orders' in plan:
                self.assertEqual(plan.index('scouting_orders'), len(plan)-1)

    def test_public_immediate_win_all_search_modes(self):
        state = scenario(('water', 'rayquaza'), ({'active': ['46705', '48932'], 'energy': ['47905']},
                                               {'active': ['50396'], 'damage': 300}))._state
        from poketcgsim.rules.engine import apply_action, legal_actions
        for mode in ('beam', 'ismcts', 'hybrid'):
            decision = choose(observe_search(state, 0, ()), 'water', 7,
                              config.SearchConfig(mode=mode, samples=2, iterations=12, steps=100, rollout=8))
            after, _ = apply_action(state, decision.selected.action)
            self.assertEqual(decision.selected.action.kind, 'attack')
            for _ in range(4):
                if after.phase != 'prize':
                    break
                after, _ = apply_action(after, legal_actions(after)[0])
            self.assertEqual((after.phase, after.winner), ('finished', 0))

    def test_partial_cipher_selection_preserves_both_known_top_cards(self):
        from poketcgsim.agents.search.core import Entry, initial_knowledge, observe
        from poketcgsim.rules.engine import apply_action, legal_actions
        state = batch_fixture('cipher_search')._state
        first = legal_actions(state)[0]
        state, _ = apply_action(state, first)
        root = observe_search(state, state.current, ())
        sampled = root['_search_sample'](4)
        second = legal_actions(sampled)[0]
        after, events = apply_action(sampled, second)
        observation = observe(after, (Entry(after, second, events),), state.current, initial_knowledge(root))
        self.assertEqual(observation['known_top'], (after.definition(first.card).id, after.definition(second.card).id))

    def test_setup_search_selection_and_forced_prize_fallback(self):
        prepared = PreparedDecks(SNAPSHOT, ('rayquaza', 'dragapult'))
        states = [prepared.start(('rayquaza', 'dragapult'), 42, 0), batch_fixture('poffin_search')._state]
        for state in states:
            for mode in ('beam', 'ismcts'):
                obs = observe_search(state, state.current, ())
                decision = choose(obs, 'dragapult', 3, config.SearchConfig(mode=mode, steps=32, iterations=4, rollout=4))
                self.assertIn(decision.selected.action, obs['actions'])
        state = replace(self.position(), phase='prize', pending=(1,), resume_player=0)
        obs = observe_search(state, 0, ())
        decision = choose(obs, 'dragapult', 3, config.SearchConfig())
        self.assertEqual(decision.search['transitions'], 0)
        self.assertTrue(decision.search['fallback'])

    def test_step_time_budget_and_partial_iteration_fallback(self):
        obs = observe_search(self.position(), 0, ())
        decision = choose(obs, 'dragapult', 3, config.SearchConfig(steps=1, samples=2))
        self.assertTrue(decision.search['fallback'])
        self.assertEqual(decision.search['transitions'], 1)
        with patch('poketcgsim.agents.search.core.perf_counter', side_effect=(0, 1)):
            budget = Budget(config.SearchConfig(milliseconds=1))
            with self.assertRaises(Exhausted):
                budget.check()
            self.assertEqual(budget.stop, 'time')

    def test_ismcts_opponent_information_sets_and_incomplete_distinction(self):
        state = scenario(('water', 'rayquaza'), ({'active': ['46705', '48932'], 'energy': ['47905']}, {'active': ['50396']}))._state
        decision = choose(observe_search(state, 0, ()), 'water', 18,
                          config.SearchConfig(mode='ismcts', width=2, depth=6, iterations=16, rollout=10, steps=200))
        report = decision.search
        self.assertGreater(report['information_sets'], 1)
        self.assertEqual(report['iterations'], report['finished']+report['incomplete'])
        self.assertGreater(report['incomplete'], 0)
        self.assertTrue(all(r['win_rate'] is None for r in report['candidates'] if not r['finished']))
        from poketcgsim.ui.desktop import search_report_text
        text = search_report_text(decision)
        self.assertIn('未完了', text)
        self.assertIn('勝率ではありません', text)

    def test_config_validation_retention_tamper_and_replay(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(config, 'DIRECTORY', Path(folder)):
            for settings in (config.SearchConfig(steps=48, samples=2),
                             config.SearchConfig(mode='ismcts', milliseconds=10, iterations=100, steps=1000)):
                version = config.register(settings)
                self.assertEqual(config.load(version), settings)
                self.assertIn(version, available_versions())
                match = ManualMatch(SNAPSHOT, ('rayquaza', 'dragapult'), 42, controllers=('ai', 'ai'), policy=version)
                if settings.milliseconds:
                    match = scenario(('dragapult', 'rayquaza'), (
                        {'active': ['46662'], 'bench': [['46779', '46780']], 'hand': ['50609', '48307', '48656']},
                        {'active': ['50396']}))
                    match.controllers, match.policy = ('ai', 'ai'), version
                    match._reset_history()
                for _ in range(10):
                    match.ai_step()
                path = Path(folder)/'search.ptcgreplay.json'
                match.save_replay(path)
                restored = ManualMatch.from_replay(path)
                self.assertEqual(restored.history.current.hash, match.history.current.hash)
                self.assertEqual(restored.history.ai_version, version)
                raw = json.loads(path.read_text(encoding='utf-8'))
                record = next(s for s in raw['snapshots'].values() if s.get('decision'))
                record['decision']['search']['transitions'] = settings.steps+1
                path.write_text(json.dumps(raw), encoding='utf-8')
                with self.assertRaises(ValueError):
                    ManualMatch.from_replay(path)
            path = Path(folder)/f'{version}.json'
            raw = json.loads(path.read_text())
            raw['config']['depth'] += 1
            path.write_text(json.dumps(raw))
            with self.assertRaises(ValueError):
                config.load(version)
        for settings in (config.SearchConfig(width=True), config.SearchConfig(samples=0), config.SearchConfig(milliseconds=-1), config.SearchConfig(mode='bad')):
            with self.assertRaises(ValueError):
                settings.validate()

    def test_headless_gui_match_and_report(self):
        version = next(iter(config.defaults()))
        decks = ('rayquaza', 'dragapult')
        prepared = PreparedDecks(SNAPSHOT, decks)
        result = run_headless(prepared, decks, (version, version), 81, 0, step_limit=14)
        match = ManualMatch(SNAPSHOT, decks, 81, controllers=('ai', 'ai'), policy=version)
        for _ in range(14):
            match.ai_step()
        self.assertEqual(result['state_hash'], match.history.current.hash)
        self.assertGreater(result['search_seconds'], 0)
        self.assertGreater(sum(result['search_transitions']), 0)

    def test_gui_levels_and_inspector(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from poketcgsim.ui.desktop import MatchWindow
        app = QApplication.instance() or QApplication([])
        window = MatchWindow(SNAPSHOT)
        window.images.online = False
        labels = [window.ai_policy.itemText(i) for i in range(window.ai_policy.count())]
        for level in range(1, 6):
            self.assertTrue(any(f'Level {level}:' in label for label in labels))
        from poketcgsim.ui.batch_window import BatchWindow
        window.batch_window = BatchWindow(SNAPSHOT, window)
        with tempfile.TemporaryDirectory() as folder, patch.object(config, 'DIRECTORY', Path(folder)):
            dialog, controls = window.search_config_dialog()
            controls['width'].setValue(7)
            controls['milliseconds'].setValue(15)
            window.apply_search_controls(controls)
            saved = config.load(window.ai_policy.currentData())
            self.assertEqual((saved.width, saved.milliseconds), (7, 15))
            self.assertGreaterEqual(window.batch_window.version_a.findData(window.ai_policy.currentData()), 0)
            dialog.show()
            app.processEvents()
            Path('test-results').mkdir(exist_ok=True)
            dialog.grab().save('test-results/s10-budget-settings.png')
            dialog.close()
        window.resize(1440, 900)
        window.show()
        app.processEvents()
        Path('test-results').mkdir(exist_ok=True)
        window.grab().save('test-results/s10-levels-1440.png')
        window.resize(1280, 720)
        app.processEvents()
        self.assertEqual((window.width(), window.height()), (1280, 720))
        window.grab().save('test-results/s10-levels-1280.png')
        window.batch_window.close()
        window.close()
        app.processEvents()

    def test_search_batch_parallel_resume_and_retained_identity(self):
        from poketcgsim.simulation.batch import BatchConfig, run_batch, identity, compatible_identity
        version = next(iter(config.defaults()))
        settings = BatchConfig(4, (('rayquaza', 'dragapult'),), (version, CURRENT), seed=46109, step_limit=12)
        with tempfile.TemporaryDirectory() as folder:
            one, two = Path(folder)/'one.sqlite3', Path(folder)/'two.sqlite3'
            run_batch(SNAPSHOT, settings, one, workers=1)
            partial = run_batch(SNAPSHOT, settings, two, workers=2, chunk_size=1, invocation_limit=2)
            self.assertEqual(partial['processed'], 2)
            complete = run_batch(SNAPSHOT, settings, two, workers=2, chunk_size=1)
            self.assertEqual(complete['processed'], 4)
            self.assertGreater(complete['search_seconds'], 0)
            from test_s8 import results, signature
            self.assertEqual(signature(results(one)), signature(results(two)))
        retained = identity(SNAPSHOT, BatchConfig(2, (('rayquaza', 'dragapult'),)))
        sources = json.loads(Path('PokeTCGSim/src/poketcgsim/simulation/s8_compatibility.json').read_text())
        self.assertTrue(compatible_identity({**retained, 'sources': sources['s9']}, retained))

    def test_s9_evaluator_can_be_reused_without_modifying_retained_profile(self):
        from poketcgsim.agents import evaluation
        with tempfile.TemporaryDirectory() as folder, patch.object(evaluation, 'DIRECTORY', Path(folder)):
            parameters = evaluation.default_parameters()
            parameters['common']['readiness'] = 125
            version = evaluation.register_parameters(parameters)
            before = evaluation.load_version(version)
            settings = config.SearchConfig(evaluator=version, steps=32, samples=2)
            decision = choose(observe_search(self.position(), 0, ()), 'dragapult', 9, settings)
            self.assertIn(decision.selected.action, observe_search(self.position(), 0, ())['actions'])
            self.assertEqual(evaluation.load_version(version), before)
            from poketcgsim.simulation.batch import identity, BatchConfig, compatible_identity
            retained = identity(SNAPSHOT, BatchConfig(2, (('rayquaza', 'dragapult'),), (version, CURRENT)))
            legacy = json.loads(Path('PokeTCGSim/src/poketcgsim/simulation/s8_compatibility.json').read_text())['s9']
            old_sources = {**retained['sources'], **legacy}
            self.assertTrue(compatible_identity({**retained, 'sources': old_sources}, retained))
            self.assertFalse(compatible_identity({**retained, 'sources': {**old_sources, 'agents/evaluation.py': 'tampered'}}, retained))
            evaluation.cached_parameters.cache_clear()

    def test_gui_search_worker_responsive_cancel_and_commit(self):
        from threading import Event
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from poketcgsim.ui.desktop import MatchWindow
        from poketcgsim.rules.engine import apply_action
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        app = QApplication.instance() or QApplication([])
        version = next(iter(config.defaults()))
        session = ManualMatch(SNAPSHOT, ('rayquaza', 'dragapult'), 42, controllers=('ai', 'ai'), policy=version)
        before = session._state
        decision = choose_version(version, observe_version(version, before, before.current, session.history.path),
                                  'rayquaza', 'deck', session.ai_seed)
        expected, _ = apply_action(before, decision.selected.action)
        window = MatchWindow(SNAPSHOT)
        window.images.online = False
        window.session = session
        entered, released = Event(), Event()
        ticks = []
        def blocked(*args):
            entered.set()
            released.wait(3)
            return decision
        with patch('poketcgsim.ui.search_worker.choose_version', side_effect=blocked):
            window.run_ai_step()
            worker = window.search_worker
            self.assertTrue(entered.wait(1))
            QTimer.singleShot(0, lambda: ticks.append(True))
            app.processEvents()
            self.assertEqual(ticks, [True])
            self.assertIs(session._state, before)
            window.stop_play()
            released.set()
            self.assertTrue(worker.wait(3000))
            app.processEvents()
            self.assertIsNone(window.search_worker)
            self.assertIs(session._state, before)
            entered.clear()
            released.clear()
            window.run_ai_step()
            worker = window.search_worker
            self.assertTrue(entered.wait(1))
            session.seek(0)
            released.set()
            self.assertTrue(worker.wait(3000))
            app.processEvents()
            self.assertIsNone(window.search_worker)
            self.assertEqual(session.history.position, 0)
            self.assertIs(session._state, before)
            session.resume()
        window.run_ai_step()
        worker = window.search_worker
        self.assertTrue(worker.wait(10000))
        app.processEvents()
        self.assertEqual(state_hash(session._state), state_hash(expected))
        self.assertIsNone(window.search_worker)
        window.close()
        app.processEvents()


if __name__ == '__main__':
    unittest.main()
