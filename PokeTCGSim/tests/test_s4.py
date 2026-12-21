import os
import tempfile
import unittest
from pathlib import Path

from poketcgsim.storage.snapshot import load_snapshot, DEFAULT_SCHEMAS
from poketcgsim.ui.session import ManualMatch, is_payment_batch
from poketcgsim.assets.cards import CardImages

SNAPSHOT = DEFAULT_SCHEMAS.parent / "seed/dashboard.json"


class ManualSessionTests(unittest.TestCase):
    def test_official_image_references_cover_current_decks(self):
        import json
        from poketcgsim.storage.official_decks import ROSTER
        from poketcgsim.simulation.official_match import compile_deck
        from poketcgsim.assets.cards import PRINTING_ID
        snapshot = load_snapshot(SNAPSHOT)
        links = json.loads((DEFAULT_SCHEMAS.parent / 'rules/official-image-links.json').read_text(encoding='utf-8'))
        ids = {PRINTING_ID.fullmatch(card)[1] for deck in ROSTER for card in compile_deck(snapshot.deck(deck))}
        self.assertEqual(set(links), ids)
        self.assertEqual(len(links), 81)
        self.assertTrue(all(url.startswith('https://www.pokemon-card.com/assets/images/card_images/large/') for url in links.values()))

    def test_complete_hotseat_match_through_public_controller(self):
        from random import Random
        match = ManualMatch(load_snapshot(SNAPSHOT), ("water", "lucario"), 42)
        rng = Random(81)
        for _ in range(1000):
            view = match.view()
            if view["handoff"]:
                match.acknowledge()
                view = match.view()
            if view["phase"] == "finished":
                self.assertIsNotNone(view["reason"])
                self.assertFalse(view["actions"])
                return
            self.assertIsNone(view["players"][1-view["viewer"]]["hand"])
            options = view["actions"]
            priority = ("attack", "evolve", "rare_candy", "attach", "bench")
            choices = next((tuple(i for i,a in enumerate(options) if a.kind == kind)
                            for kind in priority if any(a.kind == kind for a in options)), tuple(range(len(options))))
            match.submit(rng.choice(choices), view["generation"])
        self.fail("match did not finish")

    def test_hotseat_hides_private_data_and_rejects_stale_action(self):
        session = ManualMatch(load_snapshot(SNAPSHOT), ("water", "lucario"), 42)
        self.assertTrue(session.view()["handoff"])
        self.assertNotIn("players", session.view())
        with self.assertRaises(ValueError):
            session.submit(0, 0)
        session.acknowledge()
        view = session.view()
        self.assertEqual(view["viewer"], 0)
        self.assertIsNone(view["players"][1]["hand"])
        self.assertNotIn("deck", view["players"][1])
        self.assertNotIn("prizes", view["players"][1])
        before = view["generation"]
        session.submit(0, before)
        with self.assertRaises(ValueError):
            session.submit(0, before)
        view = session.view()
        index = next(i for i,a in enumerate(view["actions"]) if a.kind == "setup_done")
        session.submit(index, view["generation"])
        handoff = session.view()
        self.assertTrue(handoff["handoff"])
        self.assertNotIn("players", handoff)
        self.assertNotIn("actions", handoff)
        session.acknowledge()
        view = session.view()
        self.assertEqual(view["viewer"], 1)
        self.assertIsNone(view["players"][0]["hand"])
        self.assertIsNone(view["players"][0]["active"])
        self.assertNotIn("rng", view)

    def test_asset_resolution_only_local_printings(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder)/"50411-left.png"
            file.write_bytes(b"fixture")
            images = CardImages(folder)
            self.assertEqual(images.path("official:50411-left"), file)
            self.assertIsNone(images.path("official:50411-right"))
            self.assertIsNone(images.path("official:../../other"))
            self.assertEqual(images.official_url("official:50411-left"), "https://www.pokemon-card.com/card-search/details.php/card/50411/")


class DesktopTests(unittest.TestCase):
    def test_desktop_handoff_play_and_image(self):
        try:
            from PySide6.QtWidgets import QApplication
            from PySide6.QtGui import QPixmap
            from PySide6.QtCore import Qt
        except ImportError:
            self.skipTest("GUI optional dependency absent")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from poketcgsim.ui.desktop import MatchWindow
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            # Original neutral test image exercises the image code path.
            for card in ("49653", "43761"):
                pix = QPixmap(100, 140)
                pix.fill(Qt.GlobalColor.darkCyan)
                self.assertTrue(pix.save(str(Path(folder)/(card+".png"))))
            window = MatchWindow(load_snapshot(SNAPSHOT), folder)
            window.images.online = False
            window.show()
            window.start_match()
            self.assertFalse(window.body.isVisible())
            window.acknowledge()
            self.assertTrue(window.body.isVisible())
            for _ in range(24):
                view = window.view_state
                if view["handoff"]:
                    self.assertFalse(window.body.isVisible())
                    self.assertEqual(window.action_list.count(), 0)
                    window.acknowledge()
                    continue
                if view["phase"] == "main":
                    break
                actions = view["actions"]
                kind = {"setup_active":"setup_active", "setup_bench":"setup_done", "bonus":"bonus"}[view["phase"]]
                index = next(i for i,a in enumerate(actions) if a.kind == kind)
                window.action_list.setCurrentRow(index)
                window.commit()
                app.processEvents()
            self.assertEqual(window.view_state["phase"], "main")
            view = window.view_state
            player = view["viewer"]
            active = view["players"][player]["active"]
            window.show_detail(active.stack[-1], active)
            self.assertTrue(window.source.isEnabled())
            self.assertIn("にげる", window.detail.toPlainText())
            for i in range(window.action_list.count()):
                action_index = window.action_list.item(i).data(Qt.UserRole)
                self.assertTrue(window.matches_card(view['actions'][action_index]))
            window.clear_card_selection()
            grouped = {(a.kind, a.card, a.target) if is_payment_batch(a) else a for a in view['actions']}
            self.assertEqual(window.action_list.count(), len(grouped))
            definition = view["visible_definitions"][active.stack[-1]]
            if definition.id == "official:49653":
                self.assertIsNotNone(window.detail_image.pixmap())
                self.assertFalse(window.detail_image.pixmap().isNull())
            self.assertIsNone(view["players"][1-player]["hand"])
            self.assertTrue(window.action_list.count())
            window.resize(1280, 720)
            app.processEvents()
            self.assertEqual(window.size().width(), 1280)
            window.close()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()
