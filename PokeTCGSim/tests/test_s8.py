import json
import os
from contextlib import closing
from itertools import combinations
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from poketcgsim.agents.versions import CURRENT, BASELINE
from poketcgsim.simulation.ai_match import run_ai_match
from poketcgsim.simulation.batch import (BatchConfig, run_batch, read_batch_config, read_batch_summary,
                                        export_batch, run_lock)
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.storage.official_decks import ROSTER
from test_s5 import SNAPSHOT


def results(path):
    with closing(sqlite3.connect(path)) as db:
        return [json.loads(row[0]) for row in db.execute('SELECT report FROM results ORDER BY id')]


def signature(rows):
    return [(r['id'], r['decks'], r['seed'], r['first'], r['state_hash'], r['winner'], r['reason'], r['steps']) for r in rows]


class HeadlessTests(unittest.TestCase):
    def test_same_gui_and_headless_all_ten_matchups(self):
        prepared = PreparedDecks(SNAPSHOT, ROSTER)
        for version, policy in ((CURRENT, 'deck'), (BASELINE, 'baseline')):
            for decks in combinations(ROSTER, 2):
                for first in (0, 1):
                    with self.subTest(version=version, decks=decks, first=first):
                        _, gui = run_ai_match(SNAPSHOT, decks, seed=42, first=first, policy=policy)
                        headless = run_headless(prepared, decks, (version, version), 42, first)
                        self.assertEqual((headless['state_hash'], headless['winner'], headless['steps'], headless['reason']),
                                         (gui['state_hash'], gui['winner'], gui['steps'], gui['reason']))

    def test_timeout_step_limit_draw_and_optional_public_log(self):
        prepared = PreparedDecks(SNAPSHOT, ('slowking', 'dragapult'))
        decks = ('slowking', 'dragapult')
        limited = run_headless(prepared, decks, (CURRENT, CURRENT), 42, 0, step_limit=1, log_actions=True)
        self.assertEqual(limited['reason'], 'step_limit')
        self.assertFalse(limited['completed'])
        self.assertIsNone(limited['winner'])
        self.assertEqual(len(limited['action_log']), 1)
        self.assertNotIn('card', limited['action_log'][0])
        timeout = run_headless(prepared, decks, (CURRENT, CURRENT), 42, 0, timeout_seconds=1e-9)
        self.assertEqual(timeout['reason'], 'timeout')
        draw = run_headless(prepared, decks, (BASELINE, BASELINE), 43, 0)
        self.assertTrue(draw['completed'])
        self.assertIsNone(draw['winner'])


class BatchTests(unittest.TestCase):
    def test_parallel_equivalence_and_first_balance(self):
        with tempfile.TemporaryDirectory() as directory:
            serial, parallel = Path(directory)/'serial.sqlite3', Path(directory)/'parallel.sqlite3'
            config = BatchConfig(12, (('rayquaza', 'dragapult'), ('water', 'lucario')), (CURRENT, BASELINE), 51)
            one = run_batch(SNAPSHOT, config, serial, workers=1, chunk_size=2)
            two = run_batch(SNAPSHOT, config, parallel, workers=2, chunk_size=2)
            self.assertEqual(signature(results(serial)), signature(results(parallel)))
            self.assertEqual(one['completed'], 12)
            self.assertEqual(two['completed'], 12)
            self.assertEqual(two['first_counts'], {0: 6, 1: 6})
            self.assertEqual(two['workers_used'], 2)
            self.assertEqual(two['status'], 'finished')
            self.assertGreater(two['matches_per_second'], 0)
            self.assertGreater(two['worker_cpu_seconds'], 0)
            self.assertIsNotNone(two['peak_worker_rss_bytes'])
            self.assertGreater(two['copy_benchmark']['seconds_per_copy'], 0)

    def test_100000_capacity_pause_stop_resume_and_no_duplicate(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'large.ptcgbatch.sqlite3'
            config = BatchConfig(100000, (('rayquaza', 'dragapult'),), seed=51)
            first = run_batch(SNAPSHOT, config, path, workers=1, invocation_limit=3, chunk_size=2)
            self.assertEqual(first['status'], 'paused')
            self.assertEqual(first['remaining'], 99997)
            self.assertEqual(read_batch_config(path), config)
            saved = signature(results(path))
            stopped = run_batch(SNAPSHOT, config, path, workers=2, stop_requested=lambda: 'stopped')
            self.assertEqual(stopped['status'], 'stopped')
            self.assertEqual(stopped['processed'], 3)
            resumed = run_batch(SNAPSHOT, config, path, workers=2, invocation_limit=3, chunk_size=1)
            self.assertEqual(resumed['processed'], 6)
            self.assertEqual(resumed['remaining'], 99994)
            self.assertEqual(signature(results(path))[:3], saved)
            self.assertEqual([r['id'] for r in results(path)], list(range(6)))
            self.assertEqual(read_batch_summary(path)['processed'], 6)
            with self.assertRaises(ValueError):
                run_batch(SNAPSHOT, BatchConfig(100000, config.pairs, seed=52), path, workers=1, invocation_limit=1)
            with run_lock(path):
                with self.assertRaises(ValueError):
                    run_batch(SNAPSHOT, config, path, workers=1, invocation_limit=1)
            exported = Path(directory)/'out.json'
            export_batch(path, exported)
            document = json.loads(exported.read_text(encoding='utf-8'))
            self.assertEqual(document['summary']['processed'], 6)
            self.assertEqual(len(document['results']), 6)
            with self.assertRaises(ValueError):
                export_batch(path, path)

    def test_outcome_distinctions_and_active_pause(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pair = (('slowking', 'dragapult'),)
            draw = run_batch(SNAPSHOT, BatchConfig(1, pair, (BASELINE, BASELINE), 43), root/'draw.sqlite3', workers=1)
            self.assertEqual(draw['outcomes']['draw'], 1)
            limit = run_batch(SNAPSHOT, BatchConfig(2, pair, step_limit=1), root/'limit.sqlite3', workers=1)
            self.assertEqual(limit['outcomes']['step_limit'], 2)
            timeout = run_batch(SNAPSHOT, BatchConfig(2, pair, timeout_seconds=1e-9), root/'timeout.sqlite3', workers=1)
            self.assertEqual(timeout['outcomes']['timeout'], 2)
            with patch('poketcgsim.simulation.batch.run_headless', side_effect=ValueError('fixture error')):
                error = run_batch(SNAPSHOT, BatchConfig(2, pair), root/'error.sqlite3', workers=1)
            self.assertEqual(error['outcomes']['error'], 2)
            stop = []
            def progress(summary):
                if summary['processed']:
                    stop.append(True)
            paused = run_batch(SNAPSHOT, BatchConfig(10, pair), root/'pause.sqlite3', workers=1, chunk_size=1,
                               stop_requested=lambda: 'paused' if stop else None, progress=progress)
            self.assertEqual(paused['status'], 'paused')
            self.assertGreater(paused['processed'], 0)
            self.assertLess(paused['processed'], 10)

    def test_qt_background_batch_keeps_main_game_responsive(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from poketcgsim.ui.desktop import MatchWindow
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        app = QApplication.instance() or QApplication([])
        window = MatchWindow(SNAPSHOT)
        window.images.online = False
        window.show()
        window.start_match()
        window.acknowledge()
        window.open_batch_window()
        batch = window.batch_window
        batch.workers.setValue(2)
        ticks = []
        timer = QTimer()
        timer.setInterval(10)
        timer.timeout.connect(lambda: ticks.append(True))
        timer.start()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'gui.ptcgbatch.sqlite3'
            batch.launch(path, BatchConfig(12, (('water', 'lucario'),)))
            step = window.session.history.current.state.step
            window.submit_action(0)
            self.assertEqual(window.session.history.current.state.step, step+1)
            deadline = time.monotonic()+30
            while batch.worker is not None and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(.01)
            self.assertIsNone(batch.worker)
            self.assertGreater(len(ticks), 2)
            self.assertIsNotNone(window.session)
            self.assertEqual(read_batch_summary(path)['processed'], 12)
            self.assertEqual(batch.progress_bar.value(), 100)
        timer.stop()
        batch.close()
        window.close()
        app.processEvents()
