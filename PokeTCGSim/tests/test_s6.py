import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from random import Random

from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.policy import choose, AI_VERSION
from poketcgsim.replay.history import ReplayHistory, ReplayCompatibilityError
from poketcgsim.replay.snapshot import validate_state
from poketcgsim.simulation.ai_match import run_ai_match, run_ai_validation
from poketcgsim.ui.session import ManualMatch
from test_s5 import SNAPSHOT, scenario


def select(match, policy='deck'):
    observation = agent_observation(match._state, match.current, match.history.path)
    decision = choose(observation, match.deck_records[match.current]['deck_id'], policy, 1000045)
    return observation, decision


class AgentTests(unittest.TestCase):
    def test_hidden_zones_and_engine_rng_do_not_change_decision(self):
        match = scenario(('water', 'lucario'), ({'active': ['46705'], 'energy': ['47905'], 'bench': [['49653']], 'hand': ['50847']},
                                               {'active': ['43761'], 'hand': ['50752']}))
        state = match._state
        own, other = state.players
        observed, decision = select(match)
        alternate = state.board(0, replace(own, deck=tuple(reversed(own.deck)), prizes=tuple(reversed(own.prizes))))
        alternate = alternate.board(1, replace(other, hand=other.deck[:1], deck=other.hand+other.deck[1:], prizes=tuple(reversed(other.prizes))))
        alternate = replace(alternate, rng=Random(777).getstate())
        validate_state(alternate)
        new = agent_observation(alternate, 0)
        self.assertEqual(observed, new)
        self.assertEqual(decision, choose(new, 'water', 'deck', 1000045))
        self.assertIsNone(new['players'][1]['hand'])
        self.assertNotIn('deck', new['players'][0])
        self.assertNotIn('prizes', new['players'][1])
        self.assertNotIn('rng', new)
        self.assertFalse(set(alternate.players[1].hand) & set(new['visible_definitions']))

    def test_hidden_setup_pokemon_does_not_expose_ability_effect(self):
        match = scenario(('rayquaza', 'water'), ({'active': ['48998']}, {'active': ['49653']}))
        state = replace(match._state, phase='setup_bench', turn=0, current=1)
        other = state.players[0]
        replacement = next(c for c in other.deck if state.definition(c).id == 'official:48543')
        changed = state.board(0, replace(other, active=replace(other.active, stack=(replacement,)),
                                        deck=tuple(c for c in other.deck if c != replacement)+other.active.stack))
        first = agent_observation(state, 1)
        second = agent_observation(changed, 1)
        self.assertEqual(first, second)
        self.assertFalse(first['ability_enabled'])
        self.assertIsNone(first['players'][0]['active'])

    def test_five_deck_specific_choices(self):
        water = scenario(('water', 'lucario'), ({'active': ['46705', '46706'], 'energy': ['47905'], 'bench': [['49653']], 'hand': ['50847']},
                                               {'active': ['43761']}))
        self.assertIn(select(water)[1].selected.action.kind, ('retreat', 'switch'))
        slowking = scenario(('slowking', 'lucario'), ({'active': ['45977', '45978'], 'energy': ['48307', '48307'], 'hand': ['46826']},
                                                      {'active': ['43761'], 'bench': [['45893']]}))
        self.assertEqual(select(slowking)[1].selected.action.kind, 'cipher')
        lucario = scenario(('lucario', 'dragapult'), ({'active': ['43761', '50912'], 'energy': ['50752', '50752'], 'bench': [['45893', '46726']]},
                                                       {'active': ['46779', '46780', '48656'], 'damage': 50, 'bench': [['46779']]}))
        self.assertEqual(select(lucario)[1].selected.action.kind, 'bomb')
        rayquaza = scenario(('rayquaza', 'dragapult'), ({'active': ['50396'], 'bench': [['48543']], 'hand': ['46442']},
                                                         {'active': ['46779']}))
        self.assertEqual(select(rayquaza)[1].selected.action.kind, 'cyan')
        dragapult = scenario(('dragapult', 'lucario'), ({'active': ['46779'], 'bench': [['46779', '46780']]},
                                                         {'active': ['43761']}))
        self.assertEqual(select(dragapult)[1].selected.action.kind, 'scouting_orders')
        for match in (water, slowking, lucario, rayquaza, dragapult):
            observation, decision = select(match)
            self.assertIn(decision.selected.action, observation['actions'])
            self.assertEqual(decision.selected.score, max(c.score for c in decision.candidates))

    def test_all_ten_matchups_both_first_players(self):
        result = run_ai_validation(SNAPSHOT)
        self.assertEqual(result['completed'], 20)
        self.assertEqual(result['incomplete'], 0)
        self.assertEqual(len({tuple(r['decks']) for r in result['runs']}), 10)

    def test_reproducibility_and_limit(self):
        match, result = run_ai_match(SNAPSHOT, ('rayquaza', 'dragapult'), seed=42)
        second, other = run_ai_match(SNAPSHOT, ('rayquaza', 'dragapult'), seed=42)
        self.assertEqual(result['state_hash'], other['state_hash'])
        self.assertEqual([e.decision for e in match.history.path], [e.decision for e in second.history.path])
        for policy in ('common', 'random'):
            _, incomplete = run_ai_match(SNAPSHOT, ('water', 'lucario'), policy=policy, step_limit=1)
            self.assertFalse(incomplete['completed'])
            self.assertIsNone(incomplete['winner'])
            self.assertEqual(incomplete['reason'], 'step_limit')
        from unittest.mock import patch
        with patch.object(ManualMatch, 'ai_step', side_effect=ValueError('test failure')):
            _, failed = run_ai_match(SNAPSHOT, ('water', 'lucario'))
        self.assertFalse(failed['completed'])
        self.assertEqual(failed['reason'], 'error')
        self.assertIsNone(failed['winner'])

    def test_ai_replay_restores_and_recomputes_decisions(self):
        match, _ = run_ai_match(SNAPSHOT, ('lucario', 'dragapult'), step_limit=20)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'ai.ptcgreplay.json'
            match.save_replay(path)
            loaded = ManualMatch.from_replay(path)
            self.assertEqual(loaded.history.current, match.history.current)
            self.assertEqual(loaded.history.ai_config, match.history.ai_config)
            self.assertEqual(loaded.controllers, ('ai', 'ai'))
            self.assertFalse(loaded.full_info)
            loaded.seek(5)
            loaded.resume()
            loaded.ai_step()
            self.assertEqual(loaded.history.branch_id, 'main')
            self.assertEqual(loaded.history.current.hash, match.history.path[6].hash)
            document = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(document['ai_version'], AI_VERSION)
            node = next(record for record in document['snapshots'].values() if record['decision'])
            candidate = node['decision']['candidates'][0]
            candidate['factors'][0]['value'] += 1
            candidate['score'] += 1
            path.write_text(json.dumps(document), encoding='utf-8')
            with self.assertRaises(ValueError):
                ReplayHistory.load(path)
            document['ai_version'] = 'future-version'
            path.write_text(json.dumps(document), encoding='utf-8')
            with self.assertRaises(ReplayCompatibilityError):
                ReplayHistory.load(path)

    def test_s5_replay_compatibility(self):
        match = ManualMatch(SNAPSHOT, ('water', 'lucario'), 42)
        match.acknowledge()
        match.submit(0, match.view()['generation'])
        document = match.history.document()
        document.update(schema_version='s5-replay-1', engine_version='0.1.0-s5')
        document.pop('full_info_seen')
        for record in document['snapshots'].values():
            record.pop('decision')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'legacy.ptcgreplay.json'
            path.write_text(json.dumps(document), encoding='utf-8')
            loaded = ManualMatch.from_replay(path)
            self.assertEqual(loaded.history.current.hash, match.history.current.hash)
            self.assertEqual(loaded.controllers, ('human', 'human'))

    def test_spectator_toggle_and_practice_visibility(self):
        match = ManualMatch(SNAPSHOT, ('water', 'lucario'), 42, controllers=('ai', 'ai'))
        self.assertTrue(all(b['hand'] is None for b in match.view()['players']))
        self.assertFalse(match.view()['actions'])
        match.set_full_info(True)
        self.assertEqual(len(match.view()['players'][1]['hand']), 7)
        self.assertEqual(len(match.view()['players'][0]['deck']), 53)
        match.ai_step()
        self.assertIsNotNone(match.view()['ai_decision'])
        self.assertIsNotNone(match.decision_context())
        match.set_full_info(False)
        self.assertIsNone(match.view()['ai_decision'])
        self.assertIsNone(match.decision_context())
        self.assertTrue(match.view()['full_info_seen'])
        practice = ManualMatch(SNAPSHOT, ('water', 'lucario'), 42, first=1, controllers=('human', 'ai'))
        self.assertEqual(practice.view()['viewer'], 0)
        self.assertEqual(len(practice.view()['players'][0]['hand']), 7)
        self.assertIsNone(practice.view()['players'][1]['hand'])
        self.assertFalse(practice.view()['actions'])
        with self.assertRaises(ValueError):
            practice.set_full_info(True)
        practice.ai_step()
        self.assertIsNone(practice.view()['ai_decision'])


class AiDesktopTests(unittest.TestCase):
    def test_review_log_and_field_attachments(self):
        from PySide6.QtWidgets import QApplication, QPushButton
        from PySide6.QtGui import QPixmap, QColor
        from poketcgsim.ui.desktop import MatchWindow
        from test_s5 import submit
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        app = QApplication.instance() or QApplication([])
        match = scenario(('rayquaza', 'dragapult'), ({'active': ['50396'], 'energy': ['50609'], 'bench': [['48543']],
            'hand': ['49354', '48300', '50411-left', '50411-right']}, {'active': ['46779']}))
        submit(match, 'attach_tool')
        submit(match, 'stadium_play')
        window = MatchWindow(SNAPSHOT)
        window.images.online = False
        combined = QPixmap(200, 140)
        combined.fill(QColor('red'))
        from PySide6.QtGui import QPainter
        painter = QPainter(combined)
        painter.fillRect(100, 0, 100, 140, QColor('blue'))
        painter.end()
        window.images.pixmaps['50411'] = combined
        self.assertEqual(window.images.pixmap('official:50411-left').toImage().pixelColor(0, 0), QColor('red'))
        self.assertEqual(window.images.pixmap('official:50411-right').toImage().pixelColor(0, 0), QColor('blue'))
        window.session = match
        window.show()
        window.render()
        self.assertEqual(len(window.findChildren(QPushButton, 'tool_thumbnail')), 1)
        action = next(a for a in window.view_state['actions'] if a.kind == 'energy_switch')
        action_label = window.action_text(action)
        self.assertIn('移動元：メガレックウザex', action_label)
        self.assertIn('移動先：ヒビキのホウオウex', action_label)
        submit(match, 'energy_switch')
        log = match.timeline()['steps'][-1]['label']
        self.assertIn('移動元：P1 バトル場 メガレックウザex', log)
        self.assertIn('移動先：P1 ベンチ1 ヒビキのホウオウex', log)
        attack = scenario(('lucario', 'dragapult'), ({'active': ['43761', '50912'], 'energy': ['50752', '50752']}, {'active': ['46779']}))
        submit(attack, 'attack')
        self.assertIn('ダンシングフィスト', attack.timeline()['steps'][-1]['label'])
        attack.seek(0)
        self.assertIn('ダンシングフィスト', attack.timeline()['steps'][-1]['label'])
        window.close()
        app.processEvents()

    def test_spectator_play_pause_step_full_info_and_practice(self):
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest('GUI optional dependency absent')
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from poketcgsim.ui.desktop import MatchWindow
        app = QApplication.instance() or QApplication([])
        window = MatchWindow(SNAPSHOT)
        window.images.online = False
        window.mode.setCurrentIndex(1)
        window.show()
        window.start_match()
        self.assertTrue(window.play_timer.isActive())
        window.stop_play()
        window.advance_step()
        self.assertEqual(window.session.history.current.state.step, 1)
        self.assertFalse(window.play_timer.isActive())
        self.assertFalse(window.view_state['actions'])
        window.full_info_toggle.setChecked(True)
        self.assertIsNotNone(window.view_state['ai_decision'])
        self.assertTrue(window.ai_decision_button.isVisible())
        self.assertTrue(window.all_zones_button.isVisible())
        window.full_info_toggle.setChecked(False)
        self.assertIsNone(window.view_state['ai_decision'])
        window.advance_turn()
        for _ in range(30):
            if not window.play_timer.isActive():
                break
            window.play_step()
        self.assertFalse(window.play_timer.isActive())
        self.assertEqual(window.session.history.current.state.turn, 1)
        window.session = ManualMatch(SNAPSHOT, ('water', 'lucario'), 42, first=1, controllers=('human', 'ai'))
        window.render()
        self.assertFalse(window.full_info_toggle.isVisible())
        self.assertEqual(window.view_state['viewer'], 0)
        self.assertIsNone(window.view_state['players'][1]['hand'])
        window.resize(1280, 720)
        app.processEvents()
        self.assertEqual(window.size().width(), 1280)
        self.assertEqual(window.size().height(), 720)
        window.close()
        app.processEvents()
