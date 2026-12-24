from contextlib import redirect_stdout,redirect_stderr
from copy import deepcopy
from datetime import datetime,timezone,timedelta
import io
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from poketcgsim.cli import main
from poketcgsim.imitation.data import audit,inventory,read_grants,readiness,temporal_split,FAMILIES
from poketcgsim.imitation.candidate import candidate_plan,feature_preview,choose
from poketcgsim.imitation.artifacts import export
from poketcgsim.teaching.records import TeachingStore,create_physical_missing,encoded,digest
from poketcgsim.coaching.service import mark_exposed,history_context
from poketcgsim.replay.snapshot import state_hash
from test_s5 import scenario


class ImitationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.ledger=self.root/'exposure.ptcgcoach.sqlite3'
        self.patcher=patch('poketcgsim.coaching.service.EXPOSURE_PATH',self.ledger)
        self.patcher.start();self.addCleanup(self.patcher.stop)

    def recorded(self):
        match=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50609'],'hand':['50610']},{'active':['43761']}))
        path=self.root/(uuid4().hex+'.ptcgteach.sqlite3')
        match.start_teaching(path,(0,),consent=True)
        view=match.view();index=next(i for i,a in enumerate(view['actions']) if a.kind=='end_turn')
        match.submit(index,view['generation'])
        return match,TeachingStore(path)

    def grant(self,store,**overrides):
        metadata,_=store.metadata()
        row={'session_id':metadata['session_id'],'actor':0,'source':'human_unassisted','scope':'imitation-research',
             'granted':True,'at':datetime.now(timezone.utc).isoformat(),**overrides}
        path=self.root/(uuid4().hex+'.ptcgimit.json')
        path.write_text(json.dumps({'schema':'s14c-training-consent-1','grants':[row]}),encoding='utf-8')
        return path

    def test_empty_inventory_blocks_learning_and_candidate_is_untrained(self):
        result=audit([],permitted=True)
        self.assertFalse(result.summary['data_gate']['passed']);self.assertEqual(result.summary['eligible_choices'],0)
        plan=candidate_plan(result)
        self.assertEqual(plan['status'],'untrained');self.assertIsNone(plan['parameters'])
        self.assertFalse(plan['inference_enabled']);self.assertFalse(plan['registered_in_live_AI'])
        with self.assertRaises(ValueError):choose(None)

    def test_inventory_includes_gitignored_teacher_files_but_excludes_cache_worktrees(self):
        real=self.root/'data/teaching';real.mkdir(parents=True)
        (real/'human.ptcgteach.sqlite3').touch()
        for cache in ('.git','.wrangler','node_modules','test-results'):
            folder=self.root/cache;folder.mkdir();(folder/'fixture.ptcgteach.sqlite3').touch()
        (real/'export.ptcgteach.json').touch()
        self.assertEqual(inventory(self.root),((real/'human.ptcgteach.sqlite3').resolve(),))
        with self.assertRaises(ValueError):inventory(self.root/'missing')

    def test_private_read_permission_is_required(self):
        _,store=self.recorded()
        with patch('poketcgsim.imitation.data.snapshot_rows',side_effect=AssertionError('must not read')):
            result=audit([store.path])
        self.assertEqual(result.summary['observed_records'],0)
        self.assertIn('private_read_permission_missing',result.summary['data_gate']['reasons'])

    def test_capture_consent_is_not_learning_consent(self):
        _,store=self.recorded();result=audit([store.path],permitted=True)
        self.assertEqual(result.summary['verified_meaningful_human_choices'],1)
        self.assertEqual(result.summary['eligible_choices'],0)
        self.assertEqual(result.summary['excluded']['human_provenance_and_learning_consent_missing'],1)

    def test_explicit_research_grant_and_readonly_snapshot_leave_source_bytes_unchanged(self):
        _,store=self.recorded();grant=self.grant(store)
        before=store.path.read_bytes();consent_before=grant.read_bytes()
        result=audit([store.path],permitted=True,consent_manifest=grant)
        self.assertEqual(result.summary['eligible_choices'],1)
        self.assertEqual(result.summary['eligible_groups'],1)
        self.assertEqual(store.path.read_bytes(),before);self.assertEqual(grant.read_bytes(),consent_before)
        self.assertNotIn('official:',json.dumps(result.summary))
        self.assertNotIn('observation',result.summary);self.assertFalse(result.summary['learning_executed'])

    def test_grant_scope_provenance_revocation_and_duplicates(self):
        _,store=self.recorded()
        for key,value in (('source','synthetic_fixture'),('scope','capture_only'),('at',None),('actor',True)):
            with self.subTest(key=key),self.assertRaises(ValueError):read_grants(self.grant(store,**{key:value}))
        denied=self.grant(store,granted=False);self.assertEqual(read_grants(denied)[0],set())
        document=json.loads(denied.read_text());document['grants']*=2;denied.write_text(json.dumps(document))
        with self.assertRaises(ValueError):read_grants(denied)

    def test_learning_grant_does_not_override_revoked_capture_consent(self):
        _,store=self.recorded();grant=self.grant(store);store.revoke()
        result=audit([store.path],permitted=True,consent_manifest=grant)
        self.assertEqual(result.summary['eligible_choices'],0)
        self.assertEqual(result.summary['excluded']['collection_consent_revoked'],1)

    def test_physical_missing_is_not_a_human_training_sample(self):
        store=create_physical_missing(self.root/'physical.ptcgteach.sqlite3',consent=True)
        result=audit([store.path],permitted=True,consent_manifest=self.grant(store))
        self.assertEqual(result.summary['eligible_choices'],0)
        self.assertEqual(result.summary['excluded']['not_reconstructed_unassisted_human'],1)

    def test_uncertain_corrected_and_excluded_reviews_never_replace_human_choice(self):
        for label,reason in (('self_review','uncertain'),('corrected','misclick'),('exclude','missing_context')):
            _,store=self.recorded();before=store.rows()[0]
            store.review(before['decision_id'],label,reason)
            result=audit([store.path],permitted=True,consent_manifest=self.grant(store))
            self.assertEqual(result.summary['eligible_choices'],0);self.assertEqual(store.rows()[0],before)

    def test_identical_files_sessions_and_repeated_choices_are_deduplicated(self):
        _,store=self.recorded();copy=self.root/'copy.ptcgteach.sqlite3';shutil.copyfile(store.path,copy)
        result=audit([store.path,copy,store.path],permitted=True,consent_manifest=self.grant(store))
        self.assertEqual(result.summary['files_found'],2)
        self.assertEqual(result.summary['eligible_choices'],1)
        self.assertEqual(result.summary['excluded']['duplicate_repeated_choice'],1)

    def test_conflicting_choices_at_the_same_boundary_are_quarantined_together(self):
        match,store=self.recorded()
        match.seek(0);match.resume();match.acknowledge()
        view=match.view();index=next(i for i,a in enumerate(view['actions']) if a.kind=='attach')
        match.submit(index,view['generation'])
        result=audit([store.path],permitted=True,consent_manifest=self.grant(store))
        self.assertEqual(result.summary['eligible_choices'],0)
        self.assertEqual(result.summary['excluded']['conflicting_repeated_choice'],2)

    def test_temporal_split_keeps_whole_groups_and_later_games_held_out(self):
        groups={f'game-{i:02}':i for i in range(30)}
        result=temporal_split(groups)
        self.assertEqual(tuple(len(result[k]) for k in ('train','validation','holdout')),(20,5,5))
        self.assertEqual(result['holdout'],[f'game-{i:02}' for i in range(25,30)])
        self.assertEqual(len(set(sum(result.values(),[]))),30)
        self.assertEqual(result,temporal_split(dict(reversed(list(groups.items())))))
        self.assertTrue(all(not v for v in temporal_split({'one-game':0}).values()))

    def test_readiness_thresholds_are_not_a_training_command(self):
        summary={'eligible_choices':1000,'eligible_groups':30,'invalid_files':0,'read_permitted':True,'temporal_overlap':False,
                 'family_groups':{f:6 for f in FAMILIES},'split_family_groups':{s:{f:1 for f in FAMILIES} for s in ('train','validation','holdout')},
                 'splits':{'train':{'groups':20,'choices':600},'validation':{'groups':5,'choices':200},'holdout':{'groups':5,'choices':200}}}
        self.assertTrue(readiness(summary)['passed'])
        summary['temporal_overlap']=True;self.assertFalse(readiness(summary)['passed'])
        summary['temporal_overlap']=False;summary['split_family_groups']['train']['water']=0
        self.assertFalse(readiness(summary)['passed'])
        with self.assertRaises(ValueError):choose(summary)

    def test_coaching_cutoff_keeps_pre_feedback_and_rejects_post_feedback(self):
        _,store=self.recorded();metadata,_=store.metadata()
        mark_exposed(metadata['split_group'],0,'review')
        row=deepcopy(store.rows()[0]);row['decision_id']=uuid4().hex
        row['selected_at']=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat();store.append([row])
        result=audit([store.path],permitted=True,consent_manifest=self.grant(store))
        self.assertEqual(result.summary['eligible_choices'],1)
        self.assertEqual(result.summary['excluded']['coaching_exposed'],1)

    def test_invalid_file_does_not_contribute_partially_parsed_choices(self):
        _,store=self.recorded();row=deepcopy(store.rows()[0]);row['decision_id']=uuid4().hex;row['selected_at']=None
        store.append([row]);before=store.path.read_bytes()
        result=audit([store.path],permitted=True,consent_manifest=self.grant(store))
        self.assertEqual(result.summary['invalid_files'],1)
        self.assertEqual(result.summary['eligible_choices'],0)
        self.assertEqual(result.summary['verified_meaningful_human_choices'],0)
        self.assertEqual(store.path.read_bytes(),before)

    def test_source_version_or_corruption_is_blocked(self):
        _,store=self.recorded()
        with store.connect() as db:db.execute("UPDATE decisions SET hash='bad'")
        result=audit([store.path],permitted=True,consent_manifest=self.grant(store))
        self.assertEqual(result.summary['invalid_files'],1)
        self.assertFalse(result.summary['data_gate']['passed'])

    def test_feature_boundary_is_permitted_observation_and_existing_C_only(self):
        match,_=self.recorded();context=history_context(match.history,1,0);before=deepcopy(context['observation'])
        state_before=state_hash(match._state)
        features=feature_preview(context['observation'],context['deck_id'])
        self.assertFalse(features['fitted']);self.assertEqual(features['legal_count'],len(before['actions']))
        self.assertTrue(features['vectors'][features['base_selected_index']]['safety_eligible'])
        self.assertEqual(context['observation'],before);self.assertEqual(state_hash(match._state),state_before)
        hidden=deepcopy(before);hidden['players'][1]['hand']=['private']
        with self.assertRaises(ValueError):feature_preview(hidden,'rayquaza')

    def test_candidate_is_content_addressed_and_not_supported_by_formal_dispatch(self):
        from poketcgsim.agents.versions import is_supported,CURRENT
        result=audit([],permitted=True);a=candidate_plan(result);b=candidate_plan(result)
        self.assertEqual(a,b);self.assertFalse(is_supported(a['candidate_id']))
        self.assertEqual(CURRENT,'s6-heuristic-2');self.assertIsNone(a['parameters'])

    def test_feature_safety_contract_keeps_existing_win_and_fatal_risk_priority(self):
        from poketcgsim.agents.policy import Decision,Evaluation,Factor
        from poketcgsim.coaching.core import restore_observation
        match,_=self.recorded();context=history_context(match.history,1,0)
        actions=restore_observation(context['observation'])['actions']
        for first,second,mask in (((Factor('base',0),),(Factor('win',500),),(False,True)),
                                   ((Factor('risk',-500),),(Factor('base',0),),(False,True))):
            decision=Decision(1,(Evaluation(actions[0],first),Evaluation(actions[1],second)))
            with patch('poketcgsim.imitation.candidate.base_decision',return_value=decision),patch('poketcgsim.imitation.candidate.choose_version',return_value=decision):
                result=feature_preview(context['observation'],'rayquaza')
            self.assertEqual(tuple(v['safety_eligible'] for v in result['vectors']),mask)
        with self.assertRaises(ValueError):choose(context['observation'])

    def test_explicit_artifact_is_separate_atomic_and_never_overwritten(self):
        plan=candidate_plan(audit([],permitted=True));path=self.root/'plan.ptcgimit.json'
        export(path,plan);self.assertEqual(json.loads(path.read_text(encoding='utf-8')),plan)
        with self.assertRaises(FileExistsError):export(path,plan)
        with self.assertRaises(ValueError):export(self.root/'wrong.ptcgteach.json',plan)

    def test_CLI_inventory_audit_plan_never_fit_or_write_teacher_files(self):
        _,store=self.recorded();before=store.path.read_bytes()
        for command in ('imitation-inventory','imitation-audit','imitation-plan'):
            with redirect_stdout(io.StringIO()) as out:self.assertEqual(main([command,'--root',str(self.root)]),0)
            result=json.loads(out.getvalue())
            if command=='imitation-inventory':self.assertEqual(result['files_found'],1)
            elif command=='imitation-audit':self.assertFalse(result['learning_executed'])
            else:self.assertEqual(result['status'],'untrained')
        self.assertEqual(store.path.read_bytes(),before)

    def test_invalid_coaching_history_fails_closed(self):
        _,store=self.recorded()
        with sqlite3.connect(self.ledger) as db:db.execute('PRAGMA user_version=99')
        db.close()
        result=audit([store.path],permitted=True,consent_manifest=self.grant(store))
        self.assertEqual(result.summary['invalid_files'],1);self.assertEqual(result.summary['eligible_choices'],0)

    def test_audit_is_order_invariant_and_signatures_change_with_research_consent(self):
        _,store=self.recorded();copy=self.root/'copy.ptcgteach.sqlite3';shutil.copyfile(store.path,copy)
        grant=self.grant(store)
        a=audit([store.path,copy],permitted=True,consent_manifest=grant)
        b=audit([copy,store.path],permitted=True,consent_manifest=grant)
        self.assertEqual(a,b)
        self.assertNotEqual(a.summary['dataset_signature'],audit([copy,store.path],permitted=True).summary['dataset_signature'])
