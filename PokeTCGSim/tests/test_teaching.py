import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from dataclasses import replace
from unittest.mock import patch

from poketcgsim.cli import main
from poketcgsim.replay.snapshot import state_hash
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.teaching.records import TeachingStore, HumanRecorder, create_physical_missing, plain
from poketcgsim.ui.session import ManualMatch
from test_s4_batch import batch_fixture

SNAPSHOT = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')


def play(match):
    if match.needs_handoff:match.acknowledge()
    view = match.view()
    match.submit(0, view['generation'])


class TeachingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'human.ptcgteach.sqlite3'
        self.match = ManualMatch(SNAPSHOT, ('water', 'lucario'), 424242)

    def start(self, actors=(0,1)):
        self.match.start_teaching(self.path, actors, consent=True)
        return self.match.teacher_recorder.store

    def test_opt_in_no_retroactive_and_durable_restart(self):
        play(self.match)
        self.assertIsNone(self.match.teacher_recorder)
        store=self.start();play(self.match)
        row=store.rows()[0]
        self.assertEqual(row['step'],1)
        self.assertEqual(row['selected_action'], row['legal_actions'][0])
        self.assertGreaterEqual(row['thinking_ms'],0)
        self.assertEqual(TeachingStore(self.path).verify()['replayed'],1)
        self.assertIsNone(row['observation']['players'][1-row['actor']]['hand'])

    def test_refuse_consent_ai_and_full_information(self):
        with self.assertRaises(ValueError):self.match.start_teaching(self.path,(0,),consent=False)
        self.assertFalse(self.path.exists())
        ai=ManualMatch(SNAPSHOT,('water','lucario'),42,controllers=('human','ai'))
        with self.assertRaises(ValueError):ai.start_teaching(self.path,(1,),consent=True)
        self.match.history.full_info_seen=True
        with self.assertRaises(ValueError):self.start()

    def test_actor_scope_ai_exclusion_and_stop(self):
        store=self.start((0,))
        for _ in range(6):play(self.match)
        self.assertTrue(store.rows())
        self.assertTrue(all(r['actor']==0 for r in store.rows()))
        count=len(store.rows());self.match.stop_teaching();play(self.match)
        self.assertEqual(len(store.rows()),count)
        other=Path(self.temp.name)/'ai.ptcgteach.sqlite3'
        ai=ManualMatch(SNAPSHOT,('water','lucario'),42,controllers=('ai','human'))
        ai.start_teaching(other,(1,),consent=True)
        ai.ai_step()
        self.assertEqual(TeachingStore(other).rows(),[])

    def test_branch_group_and_parent_are_preserved(self):
        store=self.start();play(self.match);play(self.match)
        group=store.metadata()[0]['split_group']
        self.match.seek(0);self.match.fork();self.match.resume();play(self.match)
        rows=store.rows()
        self.assertEqual(len(rows),3)
        self.assertNotEqual(rows[0]['branch_id'],rows[-1]['branch_id'])
        self.assertEqual(rows[-1]['parent_snapshot_id'],'initial')
        self.assertEqual(group,store.metadata()[0]['split_group'])
        self.assertEqual(store.verify()['replayed'],3)

    def test_batch_missing_duration_and_known_top_roundtrip(self):
        match=batch_fixture('cipher_search')
        match.start_teaching(self.path,(0,),consent=True)
        gen=match.view()['generation']
        first=match.batch_preview(gen)['choices'][0]
        second=match.batch_preview(gen,(first,))['choices'][0]
        match.submit_batch(gen,(first,second))
        store=TeachingStore(self.path)
        self.assertEqual(len(store.rows()),2)
        self.assertIsNone(store.rows()[1]['thinking_ms'])
        self.assertIn('individual_thinking_time',store.rows()[1]['missing'])
        self.assertEqual(store.verify()['replayed'],2)

    def test_public_private_exports_and_review_correction(self):
        store=self.start();play(self.match);row=store.rows()[0]
        store.review(row['decision_id'],'self_review','uncertain','low')
        store.review(row['decision_id'],'corrected','misclick',alternative=0)
        store.review(row['decision_id'],'exclude','missing_context')
        self.assertEqual(row,store.rows()[0])
        public=Path(self.temp.name)/'public.ptcgteach.json'
        teacher=Path(self.temp.name)/'teacher.ptcgteach.json'
        store.export(public)
        result=json.loads(public.read_text(encoding='utf-8'))
        self.assertNotIn('observation',result['decisions'][0])
        self.assertNotIn('legal_actions',result['decisions'][0])
        self.assertFalse(result['decisions'][0]['eligible_for_future_training'])
        self.assertNotIn('alternative_index',result['decisions'][0]['reviews'][1])
        with self.assertRaises(ValueError):store.export(teacher,teacher=True)
        store.export(teacher,teacher=True,permitted=True)
        private=json.loads(teacher.read_text(encoding='utf-8'))
        self.assertEqual(private['decisions'][0]['observation'],row['observation'])
        self.assertNotIn('before_private',teacher.read_text(encoding='utf-8'))
        with self.assertRaises(FileExistsError):store.export(public)

    def test_revoke_blocks_capture_and_teacher_export_delete_local_only(self):
        store=self.start();play(self.match)
        public=Path(self.temp.name)/'public.ptcgteach.json';store.export(public)
        store.revoke();play(self.match)
        self.assertIsNone(self.match.teacher_recorder)
        self.assertIn('保存失敗',self.match.teacher_error)
        with self.assertRaises(ValueError):store.export(Path(self.temp.name)/'private.ptcgteach.json',teacher=True,permitted=True)
        self.assertEqual(len(store.rows()),1)
        store.delete();self.assertFalse(self.path.exists());self.assertTrue(public.exists())

    def test_failed_save_is_atomic_and_game_survives(self):
        store=self.start();before=state_hash(self.match._state)
        with patch.object(store,'append',side_effect=sqlite3.OperationalError('locked')):
            play(self.match)
        self.assertNotEqual(state_hash(self.match._state),before)
        self.assertEqual(store.rows(),[])
        self.assertIsNone(self.match.teacher_recorder)
        self.assertIn('この操作は記録されていません',self.match.teacher_error)

    def test_real_transaction_rolls_back_whole_batch_and_deleted_file_stays_deleted(self):
        store=self.start();play(self.match)
        row=store.rows()[0]
        duplicate={**row,'decision_id':'another-decision'}
        with self.assertRaises(sqlite3.IntegrityError):store.append([duplicate,duplicate])
        self.assertEqual(len(store.rows()),1)
        store.delete();play(self.match)
        self.assertFalse(self.path.exists())
        self.assertIsNone(self.match.teacher_recorder)

    def test_never_overwrite_existing_and_export_fail_leaves_no_partial(self):
        self.path.write_bytes(b'protected')
        with self.assertRaises(FileExistsError):self.start()
        self.assertEqual(self.path.read_bytes(),b'protected')
        self.path.unlink();store=self.start();play(self.match)
        output=Path(self.temp.name)/'public.ptcgteach.json'
        with patch('poketcgsim.teaching.records.os.'+('rename' if os.name=='nt' else 'link'),side_effect=PermissionError):
            with self.assertRaises(PermissionError):store.export(output)
        self.assertFalse(output.exists())
        self.assertEqual(list(Path(self.temp.name).iterdir()),[self.path])

    def test_tamper_and_version_rejection_keep_archive(self):
        store=self.start();play(self.match)
        with store.connect() as db:db.execute("UPDATE decisions SET hash='wrong'")
        with self.assertRaises(ValueError):store.verify()
        self.assertTrue(self.path.exists())

    def test_resume_after_replay_restart_and_repeat_same_edge(self):
        store=self.start();play(self.match)
        document=self.match.history.document()
        self.match.stop_teaching()
        self.match.seek(0);self.match.resume()
        self.match.resume_teaching(self.path,consent=True);play(self.match)
        self.assertEqual(len(store.rows()),2)
        self.assertEqual(store.rows()[0]['snapshot_id'],store.rows()[1]['snapshot_id'])
        self.assertNotEqual(store.rows()[0]['decision_id'],store.rows()[1]['decision_id'])
        from poketcgsim.replay.history import ReplayHistory
        restored=ManualMatch.from_history(ReplayHistory.from_document(document));restored.resume()
        restored.resume_teaching(self.path,consent=True);play(restored)
        self.assertEqual(store.verify()['replayed'],3)
        different=ManualMatch(SNAPSHOT,('water','lucario'),999)
        with self.assertRaises(ValueError):different.resume_teaching(self.path,consent=True)
        restored.stop_teaching();store.revoke()
        with self.assertRaises(ValueError):restored.resume_teaching(self.path,consent=True)

    def test_version_change_refuses_private_export_but_keeps_public_summary(self):
        store=self.start();play(self.match)
        with patch('poketcgsim.teaching.records.fingerprint',return_value={'different':'version'}):
            with self.assertRaises(ValueError):store.verify()
            with self.assertRaises(ValueError):store.export(Path(self.temp.name)/'private.ptcgteach.json',teacher=True,permitted=True)
            store.export(Path(self.temp.name)/'public.ptcgteach.json')
        self.assertTrue(self.path.exists())

    def test_selected_action_forgery_rejected_even_with_updated_row_hash(self):
        from poketcgsim.teaching.records import encoded,digest
        store=self.start();play(self.match)
        row=store.rows()[0];row['selected_action']['kind']='end_turn'
        with store.connect() as db:
            db.execute('UPDATE decisions SET payload=?,hash=?',(encoded(row),digest(row)))
        with self.assertRaises(ValueError):store.verify()

    def test_selection_timestamp_precedes_engine_execution(self):
        store=self.start()
        recorder=self.match.teacher_recorder
        with patch.object(recorder,'submitted',return_value=('2026-12-24T00:00:00+00:00',123)):
            play(self.match)
        self.assertEqual(store.rows()[0]['selected_at'],'2026-12-24T00:00:00+00:00')
        self.assertEqual(store.rows()[0]['thinking_ms'],123)

    def test_future_hidden_information_does_not_change_observation(self):
        from poketcgsim.agents.observation import agent_observation
        self.match.acknowledge();state=self.match._state
        other=state.players[1-state.current]
        modified=state.board(1-state.current,replace(other,deck=tuple(reversed(other.deck)),prizes=tuple(reversed(other.prizes))))
        self.assertEqual(plain(agent_observation(state,state.current)),plain(agent_observation(modified,state.current)))

    def test_full_info_after_start_quarantines_and_no_retroactive_timing(self):
        store=self.start();self.match.history.full_info_seen=True
        play(self.match)
        self.assertEqual(store.rows()[0]['status'],'quarantined_full_information')
        self.assertEqual(store.verify()['quarantined'],1)

    def test_physical_missing_separate_never_eligible_and_cli(self):
        store=create_physical_missing(self.path,consent=True,actor=1,turn=3)
        self.assertEqual(store.verify()['source'],'physical_manual')
        self.assertEqual(store.verify()['replayed'],0)
        self.assertEqual(store.verify()['quarantined'],1)
        output=Path(self.temp.name)/'physical.ptcgteach.json'
        store.export(output,teacher=True,permitted=True)
        result=json.loads(output.read_text(encoding='utf-8'))
        self.assertFalse(result['decisions'][0]['eligible_for_future_training'])
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(main(['teaching-status',str(self.path)]),0)
        self.assertIn('physical_manual',stream.getvalue())
        with redirect_stderr(io.StringIO()):self.assertEqual(main(['teaching-delete',str(self.path)]),2)
        self.assertTrue(self.path.exists())

    def test_replay_schema_unchanged_and_collection_is_not_replay(self):
        store=self.start();play(self.match)
        from poketcgsim.replay.history import ReplayHistory
        document=self.match.history.document()
        self.assertNotIn('teacher',json.dumps(document))
        restored=ManualMatch.from_history(ReplayHistory.from_document(document))
        self.assertIsNone(restored.teacher_recorder)
        self.assertEqual(state_hash(restored._state),state_hash(self.match._state))
        self.assertEqual(store.verify()['replayed'],1)

    def test_qt_controls_construct_offscreen(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from poketcgsim.ui.teaching_dialog import TeachingDialog
        app=QApplication.instance() or QApplication([])
        dialog=TeachingDialog(self.match)
        self.assertTrue(all(not c.isChecked() for c in dialog.actors))
        self.assertIn('収集なし',dialog.status.text())
        dialog.close();app.processEvents()
        from poketcgsim.ui.desktop import MatchWindow
        window=MatchWindow(SNAPSHOT)
        window.images.online=False
        window.session=self.match
        self.match.acknowledge()
        self.start();window.render()
        self.assertEqual(window.teaching_status.text(),'教師記録中（ローカル）')
        self.match.stop_teaching();window.refresh_timeline()
        self.assertEqual(window.teaching_status.text(),'教師収集なし')
        window.session=None;window.close();app.processEvents()
