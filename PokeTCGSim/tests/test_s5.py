import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from random import Random

from poketcgsim.domain.game import Board, Pokemon
from poketcgsim.replay.history import ReplayHistory, ReplayCompatibilityError, ReplayCancelled
from poketcgsim.replay.snapshot import state_hash, validate_state
from poketcgsim.rules.engine import legal_actions
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.ui.session import ManualMatch
from test_s4_batch import batch_fixture

SNAPSHOT = load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')


def submit(match, kind, target=None):
    if match.needs_handoff:
        match.acknowledge()
    view = match.view()
    index = next(i for i, action in enumerate(view['actions']) if action.kind == kind and (target is None or action.target == target))
    return match.submit(index, view['generation'])


def scenario(decks, boards, seed=42):
    """Deterministic decision boundaries using the actual confirmed cards."""
    match = ManualMatch(SNAPSHOT, decks, seed)
    state = match._state
    for owner, spec in enumerate(boards):
        original = state.players[owner]
        remaining = list(original.hand+original.deck)

        def take(number):
            card = next(c for c in remaining if state.definition(c).id == 'official:'+number)
            remaining.remove(card)
            return card

        active = Pokemon(tuple(take(n) for n in spec['active']), tuple(take(n) for n in spec.get('energy', ())),
                         damage=spec.get('damage', 0))
        bench = tuple(Pokemon(tuple(take(n) for n in stack)) for stack in spec.get('bench', ()))
        hand = tuple(take(n) for n in spec.get('hand', ()))
        top = tuple(take(n) for n in spec.get('top', ()))
        state = state.board(owner, Board(top+tuple(remaining[6:]), hand=hand, prizes=tuple(remaining[:6]), active=active, bench=bench))
    match._state = replace(state, phase='main', turn=3, current=0)
    validate_state(match._state)
    match._reset_history()
    match.acknowledge()
    return match


class ReplayHistoryTests(unittest.TestCase):
    def test_branch_preserves_original_and_roundtrip_cli(self):
        match = batch_fixture('cipher_search')
        gen = match.view()['generation']
        first = match.batch_preview(gen)['choices'][0]
        second = match.batch_preview(gen, (first,))['choices'][0]
        match.submit_batch(gen, (first, second))
        original = match.history.path
        original_hash = original[-1].hash
        self.assertEqual(len(original), 3)

        match.seek(1)
        self.assertEqual(match._state, original[1].state)
        self.assertEqual(state_hash(match._state), original[1].hash)
        self.assertTrue(match.view()['replay'])
        self.assertTrue(all(board['hand'] is None for board in match.view()['players']))
        self.assertFalse(match.view()['actions'])
        self.assertNotIn(first.card, match.view()['visible_definitions'])
        with self.assertRaises(ValueError):
            match.submit(0, gen)
        match.resume()
        self.assertTrue(match.view()['handoff'])
        match.acknowledge()
        view = match.view()
        alternate = next(a for a in view['actions'] if a.card != second.card)
        match.submit(view['actions'].index(alternate), view['generation'])
        branch_id = match.history.branch_id
        self.assertNotEqual(branch_id, 'main')
        self.assertEqual(match.history.branch.parent_branch_id, 'main')
        self.assertEqual(match.history.branch.fork_step, original[1].state.step)
        self.assertEqual(match._state.players[0].deck[:2], (first.card, alternate.card))
        self.assertEqual(match.history.nodes[match.history.branches['main'].snapshots[-1]].hash, original_hash)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'branch.ptcgreplay.json'
            match.save_replay(path)
            loaded = ManualMatch.from_replay(path)
            self.assertEqual(loaded.history.branch_id, branch_id)
            self.assertEqual(loaded.history.position, 2)
            self.assertEqual(loaded._state, match._state)
            loaded.switch_branch('main')
            self.assertEqual(loaded.history.current.hash, original_hash)
            self.assertEqual(loaded.history.path, original)
            from poketcgsim.cli import main
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(['replay-check', str(path)]), 0)
            self.assertTrue(json.loads(output.getvalue())['verified'])
            loaded.switch_branch(branch_id)
            loaded.delete_branch(branch_id)
            self.assertEqual(loaded.history.branch_id, 'main')
            self.assertEqual(loaded.history.position, 1)
            self.assertNotIn(branch_id, loaded.history.branches)
            with self.assertRaises(ValueError):
                loaded.delete_branch('main')

    def test_same_action_reuses_original_and_public_setup_hides_both_hands(self):
        match = ManualMatch(SNAPSHOT, ('rayquaza', 'lucario'), 42)
        match.acknowledge()
        view = match.view()
        first = view['actions'][0]
        match.submit(0, view['generation'])
        entry = match.history.current
        match.seek(0)
        replay = match.view()
        self.assertFalse(replay['visible_definitions'])
        self.assertFalse(replay['actions'])
        self.assertTrue(all(b['hand'] is None and b['active'] is None for b in replay['players']))
        match.resume()
        match.acknowledge()
        view = match.view()
        match.submit(view['actions'].index(first), view['generation'])
        self.assertEqual(match.history.branch_id, 'main')
        self.assertEqual(match.history.current, entry)
        self.assertEqual(len(match.history.nodes), 2)
        match.seek(0)
        match.fork()
        explicit = match.history.branch_id
        match.fork()
        with self.assertRaises(ValueError):
            match.delete_branch(explicit)

    def test_rejects_version_mismatch_and_tampered_events(self):
        match = batch_fixture('golden_flame')
        submit(match, 'golden_flame')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'replay.ptcgreplay.json'
            match.save_replay(path)
            original = json.loads(path.read_text(encoding='utf-8'))
            document = json.loads(json.dumps(original))
            document['engine_version'] = 'incompatible'
            path.write_text(json.dumps(document), encoding='utf-8')
            with self.assertRaises(ReplayCompatibilityError) as caught:
                ReplayHistory.load(path)
            self.assertTrue(caught.exception.public_lines)
            document = json.loads(json.dumps(original))
            node = next(v for v in document['snapshots'].values() if v['action'])
            node['events'][0]['value'] += 1
            path.write_text(json.dumps(document), encoding='utf-8')
            with self.assertRaises(ValueError):
                ReplayHistory.load(path)

    def test_cancelled_save_keeps_existing_file(self):
        match = batch_fixture('golden_flame')
        submit(match, 'golden_flame')
        self.assertTrue(any('エネルギー付属 1枚' in line for line in match.view()['logs']))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'replay.ptcgreplay.json'
            match.save_replay(path)
            original = path.read_bytes()
            with self.assertRaises(ReplayCancelled):
                match.save_replay(path, lambda: True)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(Path(folder).iterdir()), [path])
            with self.assertRaises(ReplayCancelled):
                ManualMatch.from_replay(path, lambda: True)

    def test_replay_coin_bomb_copy_suppression_and_pending(self):
        cases = []
        hammer = scenario(('dragapult', 'lucario'), ({'active': ['46779'], 'hand': ['50442']},
                                                       {'active': ['43761'], 'energy': ['50752']}))
        submit(hammer, 'hammer')
        self.assertTrue(any(e.kind == 'coin' for e in hammer.history.current.events))
        if hammer._state.phase == 'hammer_target':
            submit(hammer, 'hammer_target')
        cases.append(hammer)

        bomb = scenario(('lucario', 'dragapult'), ({'active': ['45893', '46726'], 'bench': [['43761']]},
                                                      {'active': ['46779'], 'damage': 20, 'bench': [['46779']]}))
        submit(bomb, 'bomb', bomb._state.players[1].active.stack[0])
        self.assertEqual(bomb._state.phase, 'bomb_prize')
        for _ in range(4):
            submit(bomb, bomb._state.phase)
        self.assertEqual(bomb._state.phase, 'main')
        self.assertEqual(bomb._state.turn, 3)
        cases.append(bomb)

        copy = scenario(('slowking', 'lucario'), ({'active': ['45977', '45978'], 'energy': ['48307', '48307'],
                                                  'top': ['46402'], 'bench': [['43400']]},
                                                 {'active': ['43761'], 'bench': [['45893']]}))
        submit(copy, 'attack')
        self.assertEqual(copy._state.phase, 'inspiration_choice')
        submit(copy, 'copy_attack', '1')
        self.assertEqual(copy._state.phase, 'bomb_prize')
        cases.append(copy)

        suppression = scenario(('rayquaza', 'dragapult'), ({'active': ['48543'], 'hand': ['50411-left', '50411-right']},
                                                              {'active': ['46779', '46780']}))
        submit(suppression, 'stadium_play')
        submit(suppression, 'end_turn')
        self.assertFalse(any(a.kind == 'scouting_orders' for a in legal_actions(suppression._state)))
        cases.append(suppression)

        with tempfile.TemporaryDirectory() as folder:
            for index, match in enumerate(cases):
                path = Path(folder)/f'{index}.ptcgreplay.json'
                match.save_replay(path)
                loaded = ManualMatch.from_replay(path)
                self.assertEqual(loaded.history.path, match.history.path)
                for position, entry in enumerate(match.history.path):
                    loaded.seek(position)
                    self.assertEqual(state_hash(loaded._state), entry.hash)

    def test_completed_match_matches_engine_runner(self):
        from poketcgsim.simulation.smoke import run_smoke
        match = ManualMatch(SNAPSHOT, ('water', 'lucario'), 42)
        initial = match._state
        rng = Random(81)
        for _ in range(1000):
            if match.needs_handoff:
                match.acknowledge()
            view = match.view()
            if view['phase'] == 'finished':
                break
            options = view['actions']
            priority = ('attack', 'evolve', 'rare_candy', 'attach', 'bench')
            choices = next((tuple(a for a in options if a.kind == kind) for kind in priority if any(a.kind == kind for a in options)), options)
            action = rng.choice(choices)
            match.submit(options.index(action), view['generation'])
        self.assertEqual(match._state.phase, 'finished')
        expected = run_smoke(initial, 81)
        self.assertEqual(match.history.current.hash, expected['state_hash'])
        self.assertEqual(match._state.winner, expected['winner'])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'finished.ptcgreplay.json'
            match.save_replay(path)
            loaded = ManualMatch.from_replay(path)
            self.assertEqual(loaded.history.current.hash, expected['state_hash'])


class ReplayDesktopTests(unittest.TestCase):
    def test_background_save_and_load_worker(self):
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest('GUI optional dependency absent')
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from poketcgsim.ui.desktop import MatchWindow
        from poketcgsim.ui.replay_worker import ReplayFileWorker
        import time
        app = QApplication.instance() or QApplication([])
        match = batch_fixture('golden_flame')
        submit(match, 'golden_flame')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'worker.ptcgreplay.json'
            worker = ReplayFileWorker('save', path, match)
            worker.start()
            self.assertTrue(worker.wait(10000))
            self.assertIsNone(worker.error)
            window = MatchWindow(SNAPSHOT)
            window.images.online = False
            window.show()
            window.run_replay_io('load', path)
            deadline = time.monotonic()+10
            while window.replay_worker is not None and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)
            self.assertIsNone(window.replay_worker)
            self.assertTrue(window.view_state['replay'])
            self.assertEqual(window.session.history.current.hash, match.history.current.hash)
            window.close()
            app.processEvents()

    def test_slider_navigation_playback_resume_and_branch(self):
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest('GUI optional dependency absent')
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from poketcgsim.ui.desktop import MatchWindow
        app = QApplication.instance() or QApplication([])
        window = MatchWindow(SNAPSHOT)
        window.images.online = False
        window.session = batch_fixture('cipher_search')
        generation = window.session.view()['generation']
        first = window.session.batch_preview(generation)['choices'][0]
        second = window.session.batch_preview(generation, (first,))['choices'][0]
        window.session.submit_batch(generation, (first, second))
        window.show()
        window.render()
        app.processEvents()
        self.assertEqual(window.timeline_position.text(), 'Step 2/2')
        window.previous_step.click()
        self.assertTrue(window.view_state['replay'])
        self.assertFalse(window.execute.isEnabled())
        self.assertEqual(window.timeline_position.text(), 'Step 1/2')
        window.toggle_play()
        window.play_step()
        self.assertEqual(window.timeline_position.text(), 'Step 2/2')
        self.assertFalse(window.play_timer.isActive())
        window.log.itemClicked.emit(window.log.item(0))
        self.assertEqual(window.timeline_position.text(), 'Step 0/2')
        window.fork_button.click()
        self.assertNotEqual(window.session.history.branch_id, 'main')
        window.resume_button.click()
        self.assertTrue(window.view_state['handoff'])
        window.acknowledge()
        self.assertFalse(window.view_state['replay'])
        self.assertEqual(window.view_state['phase'], 'cipher_search')
        window.resize(1280, 720)
        app.processEvents()
        self.assertEqual(window.size().height(), 720)
        window.close()
        app.processEvents()
