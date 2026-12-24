from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from random import Random
import sys,unittest,tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from test_s5 import scenario,SNAPSHOT
from test_efficient import winning
from s11_deck_cases import prizes
from poketcgsim.agents.integrated.config import IntegratedConfig,register,load
from poketcgsim.agents.integrated.adapter import observe_integrated
from poketcgsim.agents.integrated.policy import choose,from_document
from poketcgsim.agents.efficient.policy import choose as parent_choose
from poketcgsim.agents.efficient.config import load as load_parent
from poketcgsim.rules.engine import apply_action
from poketcgsim.replay.snapshot import state_hash

def fixture():
    state=scenario(('lucario','rayquaza'),({'active':['43761','50912'],'energy':['50752','50752'],
        'bench':[['43761']],'hand':['50912'],'top':['50752']},{'active':['50396'],'top':['50609']}))._state
    return prizes(state,3)

class IntegratedTests(unittest.TestCase):
    def test_disabled_preserves_F_candidates_and_choice(self):
        state=fixture();root=observe_integrated(state,0,());cfg=IntegratedConfig(mode='disabled',milliseconds=0)
        a=choose(root,'lucario',2544200,cfg);b=parent_choose(root,'lucario',2544200,replace(load_parent(cfg.parent),milliseconds=0))
        self.assertEqual((a.selected_index,a.candidates),(b.selected_index,b.candidates));self.assertEqual(a.integration['new_nodes'],0)
    def test_F_certified_win_prevents_all_S10_calls(self):
        from poketcgsim.agents.integrated import policy
        root=observe_integrated(winning(),0,())
        with patch.object(policy,'propose',side_effect=AssertionError('must not search a protected F win')):a=choose(root,'lucario',2544200,IntegratedConfig(milliseconds=0))
        self.assertEqual(a.integration['reason'],'F_certified_or_critical_action_protected');self.assertFalse(a.integration['overridden'])
    def test_retained_beam_ismcts_and_hybrid_run_as_proposals(self):
        root=observe_integrated(fixture(),0,())
        for mode in ('beam','ismcts','hybrid'):
            a=choose(root,'lucario',2544200,IntegratedConfig(mode=mode,milliseconds=0))
            self.assertTrue(a.integration['triggered'],a.selective['reason']);self.assertIsNotNone(a.integration['proposal'])
            self.assertEqual(a.integration['proposal']['mode'],'ismcts' if mode=='hybrid' else mode)
            self.assertLessEqual(a.integration['proposal_nodes'],16);self.assertLessEqual(a.integration['new_nodes'],128)
            self.assertFalse(a.integration['guaranteed_win'])
    def test_node_interruption_is_normalized_and_never_overrides_F(self):
        root=observe_integrated(fixture(),0,());cfg=IntegratedConfig(extra_steps=1,milliseconds=0);a=choose(root,'lucario',2544200,cfg)
        self.assertEqual(a.integration['reason'],'stage_node_incomplete');self.assertEqual(a.integration['comparisons'],[])
        self.assertIsNone(a.integration['proposal']);self.assertFalse(a.integration['overridden']);self.assertEqual(a.integration['new_nodes'],1)
        root['_selective_replay']=a.selective;root['_integration_replay']=a.integration;b=choose(root,'lucario',2544200,cfg)
        self.assertEqual({k:v for k,v in a.integration.items() if k!='seconds'},{k:v for k,v in b.integration.items() if k!='seconds'})
    def test_completed_proposal_replay_does_not_turn_recorded_node_count_into_a_stop(self):
        from time import perf_counter
        from poketcgsim.agents.integrated.core import SharedBudget,propose
        root=observe_integrated(fixture(),0,())
        for mode in ('beam','ismcts'):
            cfg=IntegratedConfig(mode=mode,milliseconds=0);a={};budget=SharedBudget(cfg,perf_counter(),128,node_mode=True)
            action=propose(root,'lucario',2544200,cfg,budget,a)
            self.assertGreater(a['proposal_nodes'],0)
            b={};replay=SharedBudget(cfg,perf_counter(),a['proposal_nodes'],node_mode=True)
            again=propose(root,'lucario',2544200,cfg,replay,b,proposal_cap=a['proposal_nodes'])
            self.assertEqual(action,again);self.assertEqual(a,b)
    def test_unknown_live_order_rng_and_original_state_are_not_used(self):
        state=fixture();other=state.players[1];changed=state.board(1,replace(other,deck=tuple(reversed(other.deck)),prizes=tuple(reversed(other.prizes))))
        changed=replace(changed,rng=Random(418).getstate());before=state_hash(state);cfg=IntegratedConfig(milliseconds=0)
        a=choose(observe_integrated(state,0,()),'lucario',2544200,cfg);b=choose(observe_integrated(changed,0,()),'lucario',2544200,cfg)
        self.assertEqual(a.selected.action,b.selected.action);self.assertEqual({k:v for k,v in a.integration.items() if k!='seconds'},{k:v for k,v in b.integration.items() if k!='seconds'})
        self.assertEqual(before,state_hash(state))
    def test_paired_engine_gate_and_shadow_with_a_synthetic_inferior_parent_choice(self):
        from poketcgsim.agents.integrated import policy
        state=fixture();root=observe_integrated(state,0,());root['_search_sample']=lambda seed:state
        parent=parent_choose(root,'lucario',2544200,replace(load_parent(IntegratedConfig().parent),milliseconds=0))
        index=next(i for i,c in enumerate(parent.candidates) if c.action.kind=='end_turn')
        parent=replace(parent,selected_index=index,selective={**parent.selective,'reason':'baseline_incomparable','baseline_route':None,'overridden':False})
        def proposal(root,deck,seed,config,shared,report,proposal_cap=None):
            report['proposal']={'mode':'beam','candidates':[]};return next(a for a in root['actions'] if a.kind=='attack')
        cfg=IntegratedConfig(milliseconds=0,extra_steps=256,validation_rollout=32)
        with patch.object(policy,'parent_choose',return_value=parent),patch.object(policy,'propose',proposal):
            a=choose(root,'lucario',2544200,cfg);s=choose(root,'lucario',2544200,replace(cfg,shadow=True))
        self.assertTrue(a.integration['approved'],a.integration['reason']);self.assertTrue(a.integration['overridden']);self.assertEqual(a.integration['paired_conditions'],4)
        self.assertFalse(s.integration['overridden']);self.assertEqual(s.selected.action.kind,'end_turn')
        after,_=apply_action(state,a.selected.action);self.assertEqual(after.step,state.step+1);self.assertNotEqual(after.phase,'finished')
    def test_profile_saved_triggered_and_clock_stop_replays(self):
        from poketcgsim.ui.session import ManualMatch
        from poketcgsim.replay.history import ReplayHistory
        for clock in (False,True):
            cfg=IntegratedConfig(milliseconds=200 if clock else 0,mode='beam');version=register(cfg);self.assertEqual(load(version),cfg)
            match=ManualMatch(SNAPSHOT,('lucario','rayquaza'),2544200,controllers=('ai','ai'),policy=version);match._state=fixture();match._reset_history()
            if clock:
                with patch('poketcgsim.agents.integrated.core.perf_counter',return_value=1e20):match.ai_step()
                self.assertEqual(match.history.current.decision.integration['reason'],'stage_time_safety')
            else:match.ai_step()
            d=match.history.current.decision;self.assertEqual(from_document(d.document()).integration,d.integration)
            self.assertIsNone(match.view()['ai_decision']);match.set_full_info(True);self.assertIsNotNone(match.view()['ai_decision'].integration)
            restored=ReplayHistory.from_document(match.history.document());self.assertEqual(restored.current.hash,match.history.current.hash)
    def test_interrupted_saved_proposal_cannot_be_promoted_or_exceed_budget(self):
        root=observe_integrated(fixture(),0,());cfg=IntegratedConfig(milliseconds=0,extra_steps=1);d=choose(root,'lucario',2544200,cfg)
        root['_selective_replay']=d.selective;root['_integration_replay']={**d.integration,'overridden':True}
        with self.assertRaises(ValueError):choose(root,'lucario',2544200,cfg)
        root['_integration_replay']={**d.integration,'new_nodes':2}
        with self.assertRaises(ValueError):choose(root,'lucario',2544200,cfg)
    def test_source_metadata_old_legacy_dispatch_and_new_tamper(self):
        import json
        from poketcgsim.simulation.batch import BatchConfig,identity,compatible_identity
        from poketcgsim.agents.search.config import defaults
        import poketcgsim.simulation.batch as module
        cfg=BatchConfig(2,(('rayquaza','lucario'),),('s6-heuristic-2',next(iter(defaults()))),2544201);current=identity(SNAPSHOT,cfg);old=deepcopy(current)
        legacy=json.loads(Path(module.__file__).with_name('s8_compatibility.json').read_text(encoding='utf-8'));old['sources']['agents/versions.py']=legacy['s10']['agents/versions.py']
        self.assertTrue(compatible_identity(old,current));version=register(IntegratedConfig());current=identity(SNAPSHOT,replace(cfg,versions=(version,'s6-heuristic-2')))
        self.assertIn('agents/search/ismcts.py',current['sources']);self.assertIn('agents/efficient/search.py',current['sources'])
        bad=deepcopy(current);bad['sources']['agents/integrated/policy.py']='tampered';self.assertFalse(compatible_identity(bad,current))
    def test_private_native_GUI_and_replanning_label(self):
        from PySide6.QtWidgets import QApplication,QDialog,QPlainTextEdit
        from poketcgsim.ui.desktop import MatchWindow
        from poketcgsim.ui.session import ManualMatch
        app=QApplication.instance() or QApplication([]);version=register(IntegratedConfig(milliseconds=0));m=ManualMatch(SNAPSHOT,('lucario','rayquaza'),2544200,controllers=('ai','ai'),policy=version)
        m._state=fixture();m._reset_history();m.ai_step();seen=[]
        def inspect(dialog):
            dialog.show();app.processEvents();seen.append(dialog.findChild(QPlainTextEdit).toPlainText());dialog.close();return 0
        with tempfile.TemporaryDirectory() as folder:
            w=MatchWindow(SNAPSHOT,folder);w.images.online=False;w.session=m;w.view_state=m.view()
            try:
                with patch.object(QDialog,'exec',inspect):
                    w.show_integrated_plan();self.assertEqual(seen,[]);m.set_full_info(True);w.view_state=m.view()
                    for width,height in ((1280,720),(1440,900)):w.resize(width,height);w.show_integrated_plan()
                self.assertEqual(len(seen),2);self.assertTrue(all('勝利保証ではありません' in s for s in seen))
            finally:w.close()
        root=observe_integrated(fixture(),0,());root['_integration_previous']={'root_turn':1};d=choose(root,'lucario',2544200,IntegratedConfig(milliseconds=0))
        self.assertEqual(d.integration['replan'],'replanned_after_response')

if __name__=='__main__':unittest.main()
