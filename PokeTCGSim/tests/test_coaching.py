import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout,redirect_stderr
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from unittest.mock import patch

from poketcgsim.cli import main
from poketcgsim.coaching.core import coach,report_text,CONDITIONAL_C,restore_observation
from poketcgsim.coaching.service import history_context,evaluate_context,prepare_teacher,export_report,exposed,group_for_history
from poketcgsim.agents.versions import CURRENT
from poketcgsim.replay.snapshot import state_hash
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS,load_snapshot
from poketcgsim.teaching.records import TeachingStore,create_physical_missing
from poketcgsim.ui.session import ManualMatch
from test_s4_batch import batch_fixture

SNAPSHOT=load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')


def play(match):
    if match.needs_handoff:match.acknowledge()
    view=match.view();match.submit(0,view['generation'])


class CoachingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.exposure=self.root/'exposure.ptcgcoach.sqlite3'
        self.patcher=patch('poketcgsim.coaching.service.EXPOSURE_PATH',self.exposure)
        self.patcher.start();self.addCleanup(self.patcher.stop)
        self.match=ManualMatch(SNAPSHOT,('water','lucario'),424242)

    def context(self):
        play(self.match)
        return history_context(self.match.history,1,self.match.history.path[1].action.actor)

    def test_A_and_C_reasons_alternatives_and_uncertainty_no_state_change(self):
        context=self.context();saved=deepcopy(context);before=state_hash(self.match._state)
        for reference in (CURRENT,CONDITIONAL_C):
            report=evaluate_context(context,reference=reference)
            self.assertEqual(report['selected']['action'],context['selected_action'])
            self.assertEqual(report['selected']['score'],sum(f['value'] for f in report['selected']['factors']))
            self.assertTrue(report['uncertainties']);self.assertEqual(report['confidence'],'uncalibrated')
            self.assertFalse(report['action_applied']);self.assertLessEqual(len(report['alternatives']),3)
            for item in report['alternatives']:
                self.assertIn(item['action'],context['observation']['actions'])
                self.assertNotEqual(item['action'],context['selected_action'])
            self.assertIn('勝率',report_text(report))
        self.assertEqual(context,saved);self.assertEqual(state_hash(self.match._state),before)

    def test_no_future_or_raw_private_data_crosses_evaluator(self):
        context=self.context()
        with patch('poketcgsim.coaching.core.choose_version',wraps=__import__('poketcgsim.agents.versions',fromlist=['choose_version']).choose_version) as chooser:
            report=evaluate_context(context)
        obs=chooser.call_args.args[1]
        self.assertIsNone(obs['players'][1-obs['player']]['hand'])
        for board in obs['players']:
            self.assertNotIn('deck',board);self.assertNotIn('prizes',board)
        self.assertNotIn('before_private',json.dumps(report));self.assertNotIn('observation',report)

    def test_future_state_and_hidden_order_do_not_change_feedback(self):
        context=self.context();baseline=evaluate_context(context)
        # Advance the real game after this human choice; only the original prefix is consulted.
        play(self.match)
        self.assertEqual(evaluate_context(history_context(self.match.history,1,context['actor'])),baseline)
        from poketcgsim.agents.observation import agent_observation
        before=self.match.history.path[0].state
        other=before.players[1-before.current]
        changed=before.board(1-before.current,replace(other,deck=tuple(reversed(other.deck)),prizes=tuple(reversed(other.prizes))))
        replacement={**context,'observation':__import__('poketcgsim.teaching.records',fromlist=['plain']).plain(agent_observation(changed,before.current))}
        self.assertEqual(evaluate_context(replacement),baseline)

    def test_reject_hidden_extra_fields_wrong_player_and_illegal_choice(self):
        context=self.context()
        for mutate in ('raw_state','other_hand','deck','player','action'):
            candidate=deepcopy(context)
            if mutate=='raw_state':candidate['observation']['state']={}
            elif mutate=='other_hand':candidate['observation']['players'][1-candidate['actor']]['hand']=['hidden']
            elif mutate=='deck':candidate['observation']['players'][0]['deck']=[]
            elif mutate=='player':candidate['observation']['player']=1-candidate['actor']
            else:candidate['selected_action']['kind']='nonexistent'
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):evaluate_context(candidate)

    def test_current_uncompleted_and_other_actor_rejected(self):
        with self.assertRaises(ValueError):history_context(self.match.history,0,0)
        context=self.context()
        with self.assertRaises(ValueError):history_context(self.match.history,2,context['actor'])
        with self.assertRaises(ValueError):history_context(self.match.history,1,1-context['actor'])

    def test_handoff_and_public_replay_cannot_open_private_coaching(self):
        with self.assertRaises(ValueError):self.match.coaching_positions()
        self.context()
        self.match.seek(0)
        with self.assertRaises(ValueError):self.match.coaching_positions()
        self.match.resume();self.match.acknowledge();self.match.history.full_info_seen=True
        with self.assertRaises(ValueError):self.match.coaching_positions()

    def test_AI_spectator_and_full_info_are_rejected(self):
        spectator=ManualMatch(SNAPSHOT,('water','lucario'),42,controllers=('ai','ai'))
        spectator.ai_step()
        with self.assertRaises(ValueError):spectator.coaching_positions()
        with self.assertRaises(ValueError):history_context(spectator.history,1,spectator.history.path[1].action.actor)

    def test_teacher_stops_before_feedback_and_bytes_remain_unchanged(self):
        path=self.root/'human.ptcgteach.sqlite3'
        self.match.start_teaching(path,(0,1),consent=True);play(self.match)
        before=path.read_bytes();positions=self.match.coaching_positions()
        context=self.match.prepare_coaching(positions[-1][0])
        self.assertIsNone(self.match.teacher_recorder)
        self.assertTrue(exposed(context['split_group']))
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(TeachingStore(path).verify()['replayed'],1)
        with self.assertRaises(ValueError):self.match.start_teaching(self.root/'new.ptcgteach.sqlite3',(0,1),consent=True)
        with self.assertRaises(ValueError):self.match.resume_teaching(path,consent=True)

    def test_branch_and_replay_reload_keep_exposure_without_replay_schema_change(self):
        self.context();self.match.prepare_coaching(1)
        from poketcgsim.replay.history import ReplayHistory
        document=self.match.history.document()
        self.assertNotIn('coaching',json.dumps(document))
        restored=ManualMatch.from_history(ReplayHistory.from_document(document))
        restored.fork();restored.resume()
        with self.assertRaises(ValueError):restored.start_teaching(self.root/'new.ptcgteach.sqlite3',(0,),consent=True)
        other=ManualMatch(SNAPSHOT,('water','lucario'),424243)
        other.start_teaching(self.root/'other.ptcgteach.sqlite3',(0,),consent=True)
        self.assertIsNotNone(other.teacher_recorder)

    def test_external_teacher_coaching_stops_active_capture_at_next_action(self):
        path=self.root/'human.ptcgteach.sqlite3'
        self.match.start_teaching(path,(0,1),consent=True);play(self.match)
        store=TeachingStore(path);row=store.rows()[0]
        prepare_teacher(path,row['decision_id'],row['actor'],permitted=True)
        play(self.match)
        self.assertIsNone(self.match.teacher_recorder);self.assertEqual(len(store.rows()),1)

    def test_teacher_review_permission_actor_and_consent(self):
        path=self.root/'human.ptcgteach.sqlite3'
        self.match.start_teaching(path,(0,1),consent=True);play(self.match)
        store=TeachingStore(path);row=store.rows()[0];before=path.read_bytes()
        with self.assertRaises(ValueError):prepare_teacher(path,row['decision_id'],row['actor'])
        with self.assertRaises(ValueError):prepare_teacher(path,row['decision_id'],1-row['actor'],permitted=True)
        self.assertFalse(self.exposure.exists())
        report=evaluate_context(prepare_teacher(path,row['decision_id'],row['actor'],permitted=True))
        self.assertEqual(report['origin'],'teaching-read-only-post-action');self.assertEqual(path.read_bytes(),before)
        store.revoke()
        with self.assertRaises(ValueError):prepare_teacher(path,row['decision_id'],row['actor'],permitted=True)

    def test_physical_missing_and_tainted_records_are_not_coached(self):
        path=self.root/'physical.ptcgteach.sqlite3';store=create_physical_missing(path,consent=True)
        with self.assertRaises(ValueError):prepare_teacher(path,store.rows()[0]['decision_id'],0,permitted=True)
        self.assertFalse(self.exposure.exists())

    def test_no_silent_reference_substitution(self):
        context=self.context()
        with self.assertRaises(ValueError):evaluate_context(context,reference='unknown')
        with patch('poketcgsim.coaching.core.choose_version',side_effect=ValueError('missing C')):
            with self.assertRaisesRegex(ValueError,'missing C'):evaluate_context(context)

    def test_exposure_write_failure_prevents_feedback_and_preserves_capture(self):
        path=self.root/'human.ptcgteach.sqlite3';self.match.start_teaching(path,(0,1),consent=True);play(self.match)
        with patch('poketcgsim.coaching.service.mark_exposed',side_effect=PermissionError):
            with self.assertRaises(PermissionError):self.match.prepare_coaching(1)
        self.assertIsNotNone(self.match.teacher_recorder)

    def test_explicit_export_local_only_no_overwrite_or_teacher_extension(self):
        report=evaluate_context(self.context());output=self.root/'review.ptcgcoach.json'
        export_report(output,report);self.assertEqual(json.loads(output.read_text(encoding='utf-8')),report)
        with self.assertRaises(FileExistsError):export_report(output,report)
        with self.assertRaises(ValueError):export_report(self.root/'wrong.ptcgteach.json',report)

    def test_cli_private_requires_permission_and_keeps_teacher_bytes(self):
        path=self.root/'human.ptcgteach.sqlite3';self.match.start_teaching(path,(0,1),consent=True);play(self.match)
        row=TeachingStore(path).rows()[0];before=sha256(path.read_bytes()).hexdigest()
        args=['coaching-review',str(path),row['decision_id'],'--actor',str(row['actor'])]
        with redirect_stderr(io.StringIO()):self.assertEqual(main(args),2)
        with redirect_stdout(io.StringIO()) as output:self.assertEqual(main(args+['--permit-private','--reference',CURRENT]),0)
        self.assertIn('不確実性',output.getvalue());self.assertEqual(sha256(path.read_bytes()).hexdigest(),before)

    def test_Qt_background_review_is_personal_and_does_not_apply_an_action(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from PySide6.QtTest import QTest
        from poketcgsim.ui.coaching_dialog import CoachingDialog
        app=QApplication.instance() or QApplication([])
        self.context();before=state_hash(self.match._state)
        dialog=CoachingDialog(self.match)
        self.assertIsNone(dialog.result)
        dialog.evaluate()
        for _ in range(200):
            app.processEvents()
            if dialog.worker is None:break
            QTest.qWait(10)
        self.assertIsNone(dialog.worker);self.assertIsNotNone(dialog.result)
        self.assertIn('不確実性',dialog.output.toPlainText())
        self.assertEqual(state_hash(self.match._state),before)
        dialog.close();app.processEvents()

    def test_batch_known_top_and_end_turn_owner_filter(self):
        match=batch_fixture('cipher_search')
        gen=match.view()['generation'];first=match.batch_preview(gen)['choices'][0]
        second=match.batch_preview(gen,(first,))['choices'][0]
        match.submit_batch(gen,(first,second))
        report=evaluate_context(history_context(match.history,2,0))
        self.assertEqual(report['selected']['action']['kind'],'cipher_search')
        self.assertEqual(report['step'],match.history.path[1].state.step)

    def test_real_tactical_energy_reason_and_actual_end_turn_is_preserved(self):
        from test_s5 import scenario
        match=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50609'],'hand':['50610']},{'active':['43761']}))
        view=match.view();index=next(i for i,a in enumerate(view['actions']) if a.kind=='end_turn')
        match.submit(index,view['generation'])
        report=evaluate_context(history_context(match.history,1,0))
        self.assertEqual(report['selected']['action']['kind'],'end_turn')
        self.assertEqual(match.history.path[1].action.kind,'end_turn')
        self.assertTrue(any(item['action']['kind']=='attach' for item in report['alternatives']))
        attach=next(item for item in report['alternatives'] if item['action']['kind']=='attach')
        self.assertTrue(any(f['code'] in ('post_energy','route_preservation','energy') and f['value']>0 for f in attach['factors']))

    def test_equal_priorities_and_single_option_are_explicit_not_confidence(self):
        from poketcgsim.agents.policy import Decision,Evaluation,Factor
        context=self.context();obs=restore_observation(context['observation'])
        fake=Decision(0,tuple(Evaluation(a,(Factor('base',10),)) for a in obs['actions']))
        with patch('poketcgsim.coaching.core.choose_version',return_value=fake):report=evaluate_context(context)
        if len(obs['actions'])>1:self.assertTrue(any('同点' in v for v in report['uncertainties']))
        context['observation']['actions']=[context['selected_action']]
        report=evaluate_context(context,reference=CURRENT)
        self.assertEqual(report['alternatives'],[])
        self.assertTrue(any('1件' in v for v in report['uncertainties']))
