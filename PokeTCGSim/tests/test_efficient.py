from dataclasses import replace
from copy import deepcopy
from pathlib import Path
from random import Random
import sys,unittest,tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from test_s5 import scenario,SNAPSHOT
from s11_deck_cases import fixtures
from poketcgsim.agents.efficient.config import EfficientConfig,register,load
from poketcgsim.agents.efficient.policy import choose,from_document
from poketcgsim.agents.efficient.search import PREFILTER
from poketcgsim.agents.selective.config import SelectiveConfig
from poketcgsim.agents.selective.policy import choose as reference
from poketcgsim.agents.selective.adapter import observe_selective
from poketcgsim.agents.search.core import information_key
from poketcgsim.domain.game import Action
from poketcgsim.rules.engine import apply_action,legal_actions
from poketcgsim.replay.snapshot import state_hash

def winning():return scenario(('lucario','rayquaza'),({'active':['43761'],'energy':['50752'],'hand':['50912','50752']},{'active':['50396'],'damage':200}))._state

class EfficientTests(unittest.TestCase):
    def test_baseline_certified_win_skips_alternative_launch_and_keeps_legal_winner(self):
        state=winning();root=observe_selective(state,0,());a=choose(root,'lucario',101,EfficientConfig(milliseconds=0));b=reference(root,'lucario',101,SelectiveConfig(milliseconds=0))
        self.assertEqual(a.selected.action,b.selected.action);self.assertTrue(a.efficiency['baseline_certified_early']);self.assertFalse(a.efficiency['alternative_launched'])
        self.assertLess(a.selective['nodes'],b.selective['nodes'])
        for raw in a.selective['baseline_route']['path']:
            action=Action(raw['actor'],raw['kind'],raw['target'],raw['card'],tuple(raw['payment']));self.assertIn(action,legal_actions(state));state,_=apply_action(state,action)
        self.assertEqual(state.winner,0)
    def test_memoized_observations_preserve_choice_and_reduce_rebuilds(self):
        state=winning();root=observe_selective(state,0,())
        a=choose(root,'lucario',101,EfficientConfig(milliseconds=0,early_certified=False,boundary_prefilter=False))
        b=choose(root,'lucario',101,EfficientConfig(milliseconds=0,early_certified=False,boundary_prefilter=False,cache_views=False))
        self.assertEqual((a.selected_index,a.candidates),(b.selected_index,b.candidates));self.assertEqual(a.selective['nodes'],b.selective['nodes'])
        self.assertGreater(a.efficiency['view_cache_hits'],0);self.assertLess(a.efficiency['views_built'],b.efficiency['views_built'])
    def test_unknown_zone_rng_invariance_no_input_mutation_or_cross_decision_cache(self):
        state=winning();other=state.players[1];changed=state.board(1,replace(other,deck=tuple(reversed(other.deck)),prizes=tuple(reversed(other.prizes))))
        changed=replace(changed,rng=Random(934).getstate());root=observe_selective(state,0,());before=information_key(root);original=state_hash(state)
        a=choose(root,'lucario',101,EfficientConfig(milliseconds=0));b=choose(observe_selective(changed,0,()),'lucario',101,EfficientConfig(milliseconds=0))
        self.assertEqual(a.selected.action,b.selected.action);self.assertEqual(a.selective['baseline_route'],b.selective['baseline_route'])
        self.assertEqual({k:v for k,v in a.efficiency.items() if k!='baseline_seconds'},{k:v for k,v in b.efficiency.items() if k!='baseline_seconds'})
        self.assertEqual(before,information_key(root));self.assertEqual(original,state_hash(state))
    def test_five_existing_deck_cases_keep_parent_choice_and_safety(self):
        for _,deck,state in fixtures():
            root=observe_selective(state,state.current,());a=choose(root,deck,101,EfficientConfig(milliseconds=0));b=reference(root,deck,101,SelectiveConfig(milliseconds=0))
            self.assertEqual(a.selected.action,b.selected.action,deck)
            self.assertLessEqual(a.selective['nodes'],256)
    def test_hand_only_boundary_filter_excludes_red_card_and_preserves_shuffle_cut(self):
        self.assertEqual(PREFILTER,frozenset(('lillie','judge','unfair_stamp')))
        state=scenario(('lucario','rayquaza'),({'active':['43761'],'energy':['50752'],'hand':['50912','50752','50855']},{'active':['50396'],'damage':120}))._state
        root=observe_selective(state,0,());a=choose(root,'lucario',101,EfficientConfig(milliseconds=0,early_certified=False));b=choose(root,'lucario',101,EfficientConfig(milliseconds=0,early_certified=False,boundary_prefilter=False))
        self.assertEqual(a.selected.action,b.selected.action);self.assertGreater(a.efficiency.get('boundary_prefiltered',0),0)
    def test_disabled_and_missing_sampler_keep_unchanged_B(self):
        root=observe_selective(winning(),0,());a=choose(root,'lucario',101,EfficientConfig(mode='disabled'));b=reference(root,'lucario',101,SelectiveConfig(mode='disabled'))
        self.assertEqual((a.selected_index,a.candidates),(b.selected_index,b.candidates))
        root.pop('_search_sample');self.assertEqual(choose(root,'lucario',101,EfficientConfig()).selective['reason'],'sampler_unavailable')
    def test_clock_and_node_stop_never_adopt_partial_search(self):
        root=observe_selective(winning(),0,())
        with patch('poketcgsim.agents.search.core.perf_counter',return_value=1e20):a=choose(root,'lucario',101,EfficientConfig())
        self.assertFalse(a.selective['overridden']);self.assertTrue(a.efficiency['partial_stats_unavailable'])
        b=choose(root,'lucario',101,EfficientConfig(steps=1,milliseconds=0));self.assertFalse(b.selective['overridden'])
    def test_previous_action_comparison_does_not_serialize_all_legal_actions(self):
        root=observe_selective(winning(),0,());root['_selective_previous']={'overridden':True,'alternative_route':{'path':[{}, {'kind':'invalid'}]}}
        self.assertTrue(choose(root,'lucario',101,EfficientConfig(mode='disabled')).selective['previous_plan_invalidated'])
    def test_profile_parser_and_saved_triggered_replay(self):
        from poketcgsim.ui.session import ManualMatch
        from poketcgsim.replay.history import ReplayHistory
        config=EfficientConfig(milliseconds=0);version=register(config);self.assertEqual(load(version),config)
        match=ManualMatch(SNAPSHOT,('lucario','rayquaza'),2244200,controllers=('ai','ai'),policy=version)
        match._state=winning();match._reset_history();match.ai_step();decision=match.history.current.decision
        self.assertEqual(from_document(decision.document()).efficiency,decision.efficiency)
        self.assertIsNone(match.view()['ai_decision']);match.set_full_info(True);self.assertIsNotNone(match.view()['ai_decision'].efficiency)
        restored=ReplayHistory.from_document(match.history.document());self.assertEqual(restored.current.hash,match.history.current.hash)
    def test_old_dispatch_legacy_combination_and_new_tamper_rejection(self):
        import json
        from poketcgsim.simulation.batch import BatchConfig,identity,compatible_identity
        from poketcgsim.agents.search.config import defaults
        import poketcgsim.simulation.batch as module
        cfg=BatchConfig(2,(('rayquaza','lucario'),),('s6-heuristic-2',next(iter(defaults()))),2244201);current=identity(SNAPSHOT,cfg);old=deepcopy(current)
        legacy=json.loads(Path(module.__file__).with_name('s8_compatibility.json').read_text(encoding='utf-8'));old['sources']['agents/versions.py']=legacy['s10']['agents/versions.py']
        self.assertTrue(compatible_identity(old,current))
        v=register(EfficientConfig());current=identity(SNAPSHOT,replace(cfg,versions=(v,'s6-heuristic-2')));old=deepcopy(current);old['sources']['agents/efficient/search.py']='tampered'
        self.assertFalse(compatible_identity(old,current))
    def test_native_GUI_report_is_private_and_readable(self):
        from PySide6.QtWidgets import QApplication,QDialog,QLabel
        from poketcgsim.ui.desktop import MatchWindow
        from poketcgsim.ui.session import ManualMatch
        app=QApplication.instance() or QApplication([]);v=register(EfficientConfig(milliseconds=0));m=ManualMatch(SNAPSHOT,('lucario','rayquaza'),2244200,controllers=('ai','ai'),policy=v);m._state=winning();m._reset_history();m.ai_step();seen=[]
        def inspect(dialog):
            dialog.show();app.processEvents();seen.append(any('許可観測構築' in label.text() for label in dialog.findChildren(QLabel)));dialog.close();return 0
        with tempfile.TemporaryDirectory() as temp:
            window=MatchWindow(SNAPSHOT,temp);window.images.online=False;window.session=m;window.view_state=m.view()
            try:
                with patch.object(QDialog,'exec',inspect):
                    window.show_ai_decision();self.assertFalse(seen);m.set_full_info(True);window.view_state=m.view()
                    for w,h in ((1280,720),(1440,900)):window.resize(w,h);window.show_ai_decision()
                self.assertEqual(seen,[True,True])
            finally:window.close()

if __name__=='__main__':unittest.main()
