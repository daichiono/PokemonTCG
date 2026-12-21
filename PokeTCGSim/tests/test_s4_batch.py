import os
import unittest
from dataclasses import replace

from poketcgsim.domain.game import Board, Pokemon
from poketcgsim.replay.snapshot import validate_state
from poketcgsim.rules.engine import apply_action
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.ui.session import ManualMatch


def batch_fixture(effect):
    """Set up controlled zones from real, unchanged deck recipes."""
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')
    decks = ('rayquaza', 'lucario') if effect in ('golden_flame', 'retreat') else ('lucario', 'dragapult')
    if effect == 'poffin_search':
        decks = ('dragapult', 'lucario')
    match = ManualMatch(snapshot, decks, 81)
    state = match._state
    for owner, board in enumerate(state.players):
        cards = list(board.hand + board.deck)

        def take(predicate):
            card = next(c for c in cards if predicate(state.definition(c)))
            cards.remove(card)
            return card

        active_id = None
        if owner == 0 and effect in ('golden_flame', 'retreat'):
            active_id = 'official:48543'
        elif owner == 0 and effect == 'revive_duskull':
            active_id = 'official:45893'
        elif owner == 0 and effect == 'gypso_energy':
            active_id = 'official:43761'
        active = take(lambda d: d.kind == 'basic' and (active_id is None or d.id == active_id))
        stack = (active,)
        bench, hand, discard, attached = (), (), (), ()
        if owner == 0 and effect in ('golden_flame', 'retreat'):
            bench = (Pokemon((take(lambda d: d.id == 'official:48543'),)),)
            energy = tuple(take(lambda d: d.kind == 'energy' and d.energy_type == 'fire' and d.basic_energy) for _ in range(3))
            if effect == 'golden_flame':
                hand = energy
            else:
                attached = energy
        elif owner == 0 and effect == 'ultra_ball':
            hand = (take(lambda d: d.id == 'official:50843'),) + tuple(take(lambda d: d.kind == 'energy') for _ in range(3))
        elif owner == 0 and effect == 'revive_duskull':
            discard = tuple(take(lambda d: d.id == active_id) for _ in range(3))
        elif owner == 0 and effect == 'gypso_energy':
            stack += (take(lambda d: d.id == 'official:50912'),)
            discard = tuple(take(lambda d: d.kind == 'energy' and d.energy_type == 'steel' and d.basic_energy) for _ in range(3))
        # Assign prizes from the tail, so known candidate cards are retained in the deck.
        state = state.board(owner, Board(tuple(cards[:-6]), hand=hand, prizes=tuple(cards[-6:]), discard=discard,
                                          active=Pokemon(stack, attached=attached), bench=bench))
    phase = 'main' if effect in ('golden_flame', 'ultra_ball', 'retreat') else effect
    pending = (3,) if effect == 'revive_duskull' else (2,) if effect in ('poffin_search', 'gypso_energy') else ()
    source = state.players[0].active.stack[0] if effect == 'gypso_energy' else None
    match._state = replace(state, current=0, turn=3, phase=phase, pending=pending, ability_source=source)
    validate_state(match._state)
    match._reset_history()
    match.acknowledge()
    return match


class BatchControllerTests(unittest.TestCase):
    def test_golden_flame_select_two_distinct_energies_in_one_action(self):
        match = batch_fixture('golden_flame')
        before = match._state
        generation = match.view()['generation']
        golden = next(a for a in match.view()['actions'] if a.kind == 'golden_flame')
        preview = match.batch_preview(generation, payment_action=golden)
        self.assertEqual(len(preview['choices']), 3)
        self.assertFalse(preview['can_commit'])
        first, second, third = preview['choices']
        with self.assertRaises(ValueError):
            match.submit_batch(generation, (first, first), golden)
        self.assertEqual(match._state, before)
        self.assertTrue(match.batch_preview(generation, (first,), golden)['can_commit'])
        preview = match.batch_preview(generation, (first, second), golden)
        self.assertTrue(preview['can_commit'])
        self.assertFalse(preview['choices'])
        with self.assertRaises(ValueError):
            match.submit_batch(generation, (first, second, third), golden)
        self.assertEqual(match._state, before)
        result = match.submit_batch(generation, (first, second), golden)
        self.assertEqual(result['generation'], generation+1)
        self.assertEqual(set(match._state.players[0].bench[0].attached), {first.payment[0], second.payment[0]})
        self.assertEqual(len(match._state.players[0].hand), 1)
        validate_state(match._state)

    def test_poffin_batch_matches_sequential_engine_and_rejects_stale(self):
        match = batch_fixture('poffin_search')
        before = match._state
        generation = match.view()['generation']
        first = match.batch_preview(generation)['choices'][0]
        preview = match.batch_preview(generation, (first,))
        self.assertNotIn(first, preview['choices'])
        second = preview['choices'][0]
        self.assertFalse(match.batch_preview(generation, (first, second))['choices'])
        self.assertEqual(match._state, before)
        with self.assertRaises(ValueError):
            match.submit_batch(generation, (first, first))
        self.assertEqual(match._state, before)
        expected, _ = apply_action(before, first)
        expected, _ = apply_action(expected, second)
        result = match.submit_batch(generation, (first, second))
        self.assertEqual(match._state, expected)
        self.assertEqual(result['phase'], 'main')
        self.assertEqual(len(result['players'][0]['bench']), 2)
        self.assertEqual(result['generation'], generation+2)
        with self.assertRaises(ValueError):
            match.submit_batch(generation, ())

    def test_trash_revival_and_optional_stop(self):
        match = batch_fixture('revive_duskull')
        generation = match.view()['generation']
        initial = match.batch_preview(generation)
        self.assertEqual(len(initial['choices']), 3)
        first, second, _ = initial['choices']
        result = match.submit_batch(generation, (first, second))
        self.assertTrue(result['handoff'])
        self.assertNotIn('players', result)
        self.assertEqual(len(match._state.players[0].bench), 2)
        self.assertEqual(len(match._state.players[0].discard), 1)
        validate_state(match._state)

    def test_gypso_two_discard_energies(self):
        match = batch_fixture('gypso_energy')
        generation = match.view()['generation']
        first, second, _ = match.batch_preview(generation)['choices']
        match.submit_batch(generation, (first, second))
        self.assertEqual(match._state.phase, 'main')
        self.assertEqual(match._state.players[0].active.attached, (first.card, second.card))
        self.assertEqual(len(match._state.players[0].discard), 1)
        validate_state(match._state)

    def test_ultra_ball_and_retreat_exact_payment(self):
        for effect in ('ultra_ball', 'retreat'):
            with self.subTest(effect=effect):
                match = batch_fixture(effect)
                generation = match.view()['generation']
                action = next(a for a in match.view()['actions'] if a.kind == effect)
                first, second, _ = match.batch_preview(generation, payment_action=action)['choices']
                self.assertFalse(match.batch_preview(generation, (first,), action)['can_commit'])
                with self.assertRaises(ValueError):
                    match.submit_batch(generation, (first,), action)
                match.submit_batch(generation, (first, second), action)
                board = match._state.players[0]
                self.assertTrue({first.payment[0], second.payment[0]} <= set(board.discard))
                self.assertEqual(match._state.phase, 'ultra_search' if effect == 'ultra_ball' else 'main')
                validate_state(match._state)

    def test_mandatory_ordered_search_cannot_commit_early(self):
        match = batch_fixture('cipher_search')
        before = match._state
        generation = match.view()['generation']
        first = match.batch_preview(generation)['choices'][0]
        self.assertFalse(match.batch_preview(generation, (first,))['can_commit'])
        with self.assertRaises(ValueError):
            match.submit_batch(generation, (first,))
        self.assertEqual(match._state, before)
        second = match.batch_preview(generation, (first,))['choices'][0]
        match.submit_batch(generation, (first, second))
        self.assertEqual(match._state.players[0].deck[:2], (first.card, second.card))


class BatchDesktopTests(unittest.TestCase):
    def test_cipher_order_labels_swap_and_commit(self):
        try:
            from PySide6.QtWidgets import QApplication
            from PySide6.QtCore import Qt
        except ImportError:
            self.skipTest('GUI optional dependency absent')
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from poketcgsim.ui.desktop import MatchWindow
        from poketcgsim.ui.batch_dialog import BatchDialog
        app = QApplication.instance() or QApplication([])
        window = MatchWindow(load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json'))
        window.images.online = False
        window.session = batch_fixture('cipher_search')
        window.show()
        window.render()
        dialog = BatchDialog(window)
        dialog.show()
        self.assertIn('一番上', dialog.status.text())
        dialog.candidates.item(0).setCheckState(Qt.Checked)
        self.assertIn('2枚目', dialog.status.text())
        dialog.candidates.item(0).setCheckState(Qt.Checked)
        first, second = dialog.selected
        self.assertIn('一番上', dialog.selection.item(0).text())
        self.assertIn('2枚目', dialog.selection.item(1).text())
        dialog.swap_order.click()
        self.assertEqual(dialog.selected, [second, first])
        self.assertIn(window.name(second.card), dialog.selection.item(0).text())
        window.session.submit_batch(dialog.generation, tuple(dialog.selected))
        self.assertEqual(window.session._state.players[0].deck[:2], (second.card, first.card))
        dialog.close()
        window.close()
        app.processEvents()

    def test_field_energy_thumbnails_count_and_overflow(self):
        try:
            from PySide6.QtWidgets import QApplication, QWidget, QPushButton
            from PySide6.QtCore import QTimer
        except ImportError:
            self.skipTest('GUI optional dependency absent')
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from poketcgsim.ui.desktop import MatchWindow
        app = QApplication.instance() or QApplication([])
        window = MatchWindow(load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json'))
        window.images.online = False
        window.session = batch_fixture('retreat')
        window.show()
        window.render()
        app.processEvents()
        active = window.session._state.players[0].active

        def field():
            return next(w for w in window.findChildren(QWidget, 'field_pokemon')
                        if w.isVisible() and w.property('pokemon_id') == active.stack[0])

        self.assertEqual(len(field().findChildren(QPushButton, 'energy_thumbnail')), 3)
        self.assertEqual(field().findChild(QPushButton, 'energy_count').text(), '3枚')
        state = window.session._state
        board = state.players[0]
        extras = tuple(c for c in board.deck if state.definition(c).kind == 'energy')[:3]
        window.session._state = state.board(0, replace(board, active=replace(active, attached=active.attached+extras),
                                                       deck=tuple(c for c in board.deck if c not in extras)))
        validate_state(window.session._state)
        window.session._reset_history()
        window.render()
        app.processEvents()
        self.assertEqual(len(field().findChildren(QPushButton, 'energy_thumbnail')), 3)
        self.assertEqual([b.text() for b in field().findChildren(QPushButton, 'energy_count')], ['6枚', '+3'])
        gallery_counts = []

        def inspect_gallery():
            dialog = app.activeModalWidget()
            gallery_counts.append(len(dialog.findChildren(QPushButton, 'card')))
            dialog.reject()

        QTimer.singleShot(0, inspect_gallery)
        field().findChild(QPushButton, 'energy_count').click()
        self.assertEqual(gallery_counts, [6])
        window.resize(1280, 720)
        app.processEvents()
        self.assertEqual(window.size().height(), 720)
        window.close()
        app.processEvents()

    def test_dialog_selection_cancel_undo_and_commit(self):
        try:
            from PySide6.QtWidgets import QApplication
            from PySide6.QtCore import Qt
            from PySide6.QtCore import QTimer
        except ImportError:
            self.skipTest('GUI optional dependency absent')
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from poketcgsim.ui.desktop import MatchWindow
        from poketcgsim.ui.batch_dialog import BatchDialog
        app = QApplication.instance() or QApplication([])
        window = MatchWindow(load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json'))
        window.images.online = False
        window.session = batch_fixture('golden_flame')
        window.show()
        window.render()
        golden = next(a for a in window.view_state['actions'] if a.kind == 'golden_flame')
        before = window.session._state
        dialog = BatchDialog(window, golden)
        dialog.show()
        dialog.candidates.item(0).setCheckState(Qt.Checked)
        dialog.candidates.setCurrentRow(0)
        dialog.add.click()
        self.assertEqual(dialog.selection.count(), 2)
        self.assertEqual(dialog.candidates.count(), 0)
        self.assertIn('エネルギー', dialog.detail.toPlainText())
        dialog.remove.click()
        self.assertEqual(dialog.selection.count(), 1)
        self.assertTrue(dialog.confirm.isEnabled())
        dialog.reject()
        self.assertEqual(window.session._state, before)
        dialog.deleteLater()
        golden_rows = [row for row in range(window.action_list.count())
                       if window.view_state['actions'][window.action_list.item(row).data(Qt.UserRole)].kind == 'golden_flame']
        self.assertEqual(len(golden_rows), 2)
        window.action_list.setCurrentRow(golden_rows[0])

        def select_gold():
            modal = app.activeModalWidget()
            modal.candidates.item(0).setCheckState(Qt.Checked)
            modal.candidates.item(0).setCheckState(Qt.Checked)
            modal.confirm.click()

        QTimer.singleShot(0, select_gold)
        window.execute.click()
        self.assertEqual(len(window.session._state.players[0].bench[0].attached), 2)
        window.session = batch_fixture('poffin_search')
        window.render()
        checks = []

        def select_search():
            dialog = app.activeModalWidget()
            for _ in range(2):
                dialog.candidates.item(0).setCheckState(Qt.Checked)
            checks.append((dialog.selection.count(), len(window.session._state.players[0].bench)))
            dialog.confirm.click()

        self.assertEqual(window.execute.text(), '複数選択を開く')
        QTimer.singleShot(0, select_search)
        window.execute.click()
        self.assertEqual(checks, [(2, 0)])
        self.assertEqual(len(window.session._state.players[0].bench), 2)
        window.close()
        app.processEvents()
