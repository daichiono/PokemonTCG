from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from datetime import datetime,timezone

from poketcgsim.imitation.data import audit,THRESHOLDS
from poketcgsim.teaching.records import TeachingStore
from poketcgsim.ui.collection_support import CollectionSupportDialog,progress_text
from test_s5 import scenario,SNAPSHOT


class CollectionSupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.patcher=patch('poketcgsim.coaching.service.EXPOSURE_PATH',self.root/'exposure.ptcgcoach.sqlite3')
        self.patcher.start();self.addCleanup(self.patcher.stop)

    def record(self):
        match=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50609'],'hand':['50610']},{'active':['43761']}))
        path=self.root/'human.ptcgteach.sqlite3';match.start_teaching(path,(0,),consent=True)
        view=match.view();match.submit(next(i for i,a in enumerate(view['actions']) if a.kind=='end_turn'),view['generation'])
        return match,TeachingStore(path)

    def wait(self,dialog):
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            self.app.processEvents()
            if dialog.worker is None:return
            time.sleep(.01)
        self.fail('background collection audit did not finish')

    def test_collection_counts_do_not_require_or_imply_learning_consent(self):
        _,store=self.record();before=store.path.read_bytes()
        report=audit([store.path],permitted=True).summary
        self.assertEqual(report['collection']['meaningful_choices'],1)
        self.assertEqual(report['collection']['family_groups']['rayquaza'],1)
        self.assertEqual(report['eligible_choices'],0)
        self.assertFalse(report['data_gate']['passed'])
        self.assertEqual(store.path.read_bytes(),before)

    def test_gui_requires_read_permission_and_shows_shortages_in_background(self):
        match,store=self.record();before=store.path.read_bytes()
        dialog=CollectionSupportDialog(match);dialog.root=self.root;dialog.update_scope()
        self.assertFalse(dialog.refresh_button.isEnabled());self.assertIsNone(dialog.result)
        dialog.refresh();self.assertIsNone(dialog.worker)
        dialog.permission.setChecked(True);dialog.refresh();self.wait(dialog)
        self.assertEqual(dialog.result['collection']['groups'],1)
        self.assertEqual(dialog.table.item(2,1).text(),'1')
        self.assertEqual(dialog.table.item(2,2).text(),'0')
        self.assertEqual(dialog.table.item(2,4).text(),'3')
        self.assertIn('学習は実行しません',dialog.detail.toPlainText())
        self.assertEqual(store.path.read_bytes(),before)
        dialog.close();self.app.processEvents()

    def test_learning_consent_changes_eligible_count_but_not_collection_or_thresholds(self):
        match,store=self.record();metadata,_=store.metadata();thresholds=deepcopy(THRESHOLDS)
        grant=self.root/'consent.ptcgimit.json'
        grant.write_text(json.dumps({'schema':'s14c-training-consent-1','grants':[{'session_id':metadata['session_id'],'actor':0,'source':'human_unassisted','scope':'imitation-research','granted':True,'at':datetime.now(timezone.utc).isoformat()}]}),encoding='utf-8')
        dialog=CollectionSupportDialog(match);dialog.root=self.root;dialog.consent=grant;dialog.update_scope()
        dialog.permission.setChecked(True);dialog.refresh();self.wait(dialog)
        self.assertEqual(dialog.result['eligible_choices'],1)
        self.assertEqual(dialog.table.item(2,4).text(),'2')
        self.assertEqual(THRESHOLDS,thresholds)
        dialog.close();self.app.processEvents()

    def test_changed_scope_and_failed_update_do_not_show_stale_ready_results(self):
        dialog=CollectionSupportDialog();dialog.root=self.root;dialog.update_scope()
        dialog.permission.setChecked(True);dialog.refresh();self.wait(dialog)
        self.assertIsNotNone(dialog.result)
        dialog.root=self.root/'missing';dialog.update_scope()
        self.assertIsNone(dialog.result);self.assertIsNone(dialog.table.item(0,1))
        dialog.refresh();self.wait(dialog)
        self.assertIsNone(dialog.result);self.assertIn('集計できません',dialog.status.text())
        dialog.close();self.app.processEvents()

    def test_empty_scope_reports_zero_and_no_learning(self):
        report=audit([],permitted=True).summary
        text=progress_text(report)
        self.assertIn('原本 0件',text);self.assertIn('未達',text)
        self.assertEqual(report['collection']['groups'],0)
        self.assertFalse(report['learning_executed'])

    def test_end_guidance_is_persistent_nonmodal_and_only_for_recorded_matches(self):
        from dataclasses import replace
        from poketcgsim.ui.desktop import MatchWindow
        match,store=self.record();window=MatchWindow(SNAPSHOT);window.images.online=False;window.session=match
        match._state=replace(match._state,phase='finished',winner=0,reason='test')
        window.refresh_timeline()
        self.assertFalse(window.collection_end_panel.isHidden())
        self.assertIn(str(store.path),window.collection_end_text.text())
        self.assertIn('リプレイは別保存',window.collection_end_text.text())
        match.stop_teaching();window.refresh_timeline()
        self.assertFalse(window.collection_end_panel.isHidden())
        match.replay_mode=True;window.refresh_timeline();self.assertTrue(window.collection_end_panel.isHidden())
        match.replay_mode=False;match.last_teacher_path=None;window.refresh_timeline()
        self.assertTrue(window.collection_end_panel.isHidden())
        window.session=None;window.close();self.app.processEvents()

    def test_last_teacher_path_survives_stop_and_resume_without_replay_schema_change(self):
        match,store=self.record();self.assertEqual(match.last_teacher_path,store.path)
        match.stop_teaching();self.assertEqual(match.last_teacher_path,store.path)
        match.resume_teaching(store.path,consent=True);self.assertEqual(match.last_teacher_path,store.path)
        self.assertNotIn('last_teacher_path',json.dumps(match.history.document()))

    def test_open_teaching_without_match_can_close_safely(self):
        from poketcgsim.ui.desktop import MatchWindow
        window=MatchWindow(SNAPSHOT);window.images.online=False
        # Stub the modal boundary, not a Qt native class method/metaobject.
        with patch('poketcgsim.ui.teaching_dialog.TeachingDialog') as dialog:
            dialog.return_value.exec.return_value=0
            window.open_teaching()
        self.assertIsNone(window.session)
        window.close();self.app.processEvents()
