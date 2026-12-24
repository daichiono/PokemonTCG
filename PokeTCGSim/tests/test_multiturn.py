from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from random import Random
from types import SimpleNamespace
import sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from test_s5 import scenario,SNAPSHOT
from s11_deck_cases import prizes
from poketcgsim.agents.multiturn.adapter import observe_multiturn
from poketcgsim.agents.multiturn.config import MultiConfig,register,load
from poketcgsim.agents.multiturn.policy import choose,from_document
from poketcgsim.agents.multiturn.search import rollout,gate,RESPONSES
from poketcgsim.agents.selective.config import SelectiveConfig
from poketcgsim.agents.selective.policy import choose as parent_choose
from poketcgsim.agents.search.core import Budget
from poketcgsim.domain.game import Action
from poketcgsim.rules.engine import legal_actions,apply_action
from poketcgsim.replay.snapshot import state_hash

def fixture():
    state=scenario(('lucario','rayquaza'),({'active':['43761','50912'],'energy':['50752','50752'],'top':['50752']},
        {'active':['50396'],'top':['50609']}))._state
    return prizes(state,3)

class MultiTurnTests(unittest.TestCase):
    def test_two_own_turns_and_real_opponent_response_execute_legally(self):
        state=fixture();root=observe_multiturn(state,0,());first=next(a for a in root['actions'] if a.kind=='attack')
        line=rollout(root,state,first,'lucario',1944200,RESPONSES[0],MultiConfig(milliseconds=0),Budget(SimpleNamespace(steps=1024,milliseconds=0)))
        self.assertGreater(line['opponent_actions'],0);self.assertIn(5,line['own_turns']);self.assertTrue(line['result']['complete']);self.assertTrue(line['result']['win'])
        replay=state
        for step in line['path']:
            raw=step['action'];action=Action(raw['actor'],raw['kind'],raw['target'],raw['card'],tuple(raw['payment']))
            self.assertEqual(state_hash(replay),step['before']);self.assertIn(action,legal_actions(replay));replay,_=apply_action(replay,action)
            self.assertEqual(state_hash(replay),step['after'])
        self.assertEqual(replay.winner,0)
    def test_opponent_attack_can_end_plan_in_actual_loss(self):
        state=scenario(('lucario','rayquaza'),({'active':['43761','50912'],'energy':['50752','50752'],'damage':320},
            {'active':['50396'],'energy':['50609','50609','50610'],'top':['50609']}))._state
        other=state.players[1];state=state.board(1,replace(other,deck=other.deck+other.prizes[3:],prizes=other.prizes[:3]))
        root=observe_multiturn(state,0,());first=next(a for a in root['actions'] if a.kind=='end_turn')
        line=rollout(root,state,first,'lucario',1944200,RESPONSES[0],MultiConfig(milliseconds=0),Budget(SimpleNamespace(steps=1024,milliseconds=0)))
        self.assertTrue(line['result']['loss']);self.assertTrue(line['result']['terminal']);self.assertGreater(line['opponent_actions'],0)
    def test_gate_needs_all_conditions_and_preserves_wins_prizes_resources(self):
        result={'complete':True,'win':False,'loss':False,'prizes_taken':0,'prizes_given':0,'ready':1,'followup_ready':0,'field_count':1,'energy':2}
        base=[{'sample':i//2,'response':RESPONSES[i%2],'result':deepcopy(result)} for i in range(4)];alt=deepcopy(base)
        for a in alt:a['result']['prizes_taken']=1
        self.assertTrue(gate(base,alt,4)[0]);self.assertFalse(gate(base[:3],alt[:3],4)[0])
        for key,value in [('complete',False),('loss',True),('prizes_given',1),('energy',1)]:
            bad=deepcopy(alt);bad[0]['result'][key]=value;self.assertFalse(gate(base,bad,4)[0],key)
        won=deepcopy(base);won[0]['result']['win']=True;self.assertFalse(gate(won,alt,4)[0])
        bad=deepcopy(alt);bad[0]['result']['prizes_taken']=0;self.assertFalse(gate(base,bad,4)[0])
    def test_unknown_live_order_and_rng_do_not_change_comparison(self):
        state=fixture();other=state.players[1];changed=state.board(1,replace(other,deck=tuple(reversed(other.deck)),prizes=tuple(reversed(other.prizes))))
        changed=replace(changed,rng=Random(992).getstate());config=MultiConfig(milliseconds=0)
        before=state_hash(state);a=choose(observe_multiturn(state,0,()),'lucario',1944200,config);b=choose(observe_multiturn(changed,0,()),'lucario',1944200,config)
        self.assertEqual(a.selected.action,b.selected.action)
        self.assertEqual({k:v for k,v in a.multiturn.items() if k!='seconds'},{k:v for k,v in b.multiturn.items() if k!='seconds'})
        self.assertEqual(state_hash(state),before);self.assertFalse(a.multiturn['guaranteed_win'])
    def test_disabled_is_exact_parent_and_node_incomplete_is_fallback(self):
        state=fixture();root=observe_multiturn(state,0,());parent=parent_choose(root,'lucario',1944200,SelectiveConfig())
        off=choose(root,'lucario',1944200,MultiConfig(mode='disabled'))
        self.assertEqual((off.selected_index,off.candidates),(parent.selected_index,parent.candidates))
        tiny=choose(root,'lucario',1944200,MultiConfig(rollout=1,milliseconds=0));self.assertEqual(tiny.selected.action,parent.selected.action);self.assertFalse(tiny.multiturn['overridden'])
        self.assertEqual(tiny.multiturn['reason'],'incomplete_horizon')
        with self.assertRaises(ValueError):MultiConfig(steps=1).validate()
    def test_config_id_parser_and_replay_nodes(self):
        config=MultiConfig(milliseconds=0);version=register(config);self.assertEqual(load(version),config)
        state=fixture();root=observe_multiturn(state,0,());decision=choose(root,'lucario',1944200,config)
        self.assertEqual(from_document(decision.document()).multiturn,decision.multiturn)
        root['_selective_replay']=decision.selective;root['_multiturn_replay']=decision.multiturn
        again=choose(root,'lucario',1944200,config)
        self.assertEqual({k:v for k,v in decision.multiturn.items() if k!='seconds'},{k:v for k,v in again.multiturn.items() if k!='seconds'})
        root['_multiturn_replay']={**decision.multiturn,'new_nodes':1025}
        with self.assertRaises(ValueError):choose(root,'lucario',1944200,config)
    def test_all_future_policies_only_receive_their_own_observation(self):
        from poketcgsim.agents.multiturn import search
        state=fixture();root=observe_multiturn(state,0,());first=next(a for a in root['actions'] if a.kind=='attack');actors=[];original=search.choose_A
        def checked(obs,deck,policy,seed):
            actors.append(obs['player']);self.assertIsNone(obs['players'][1-obs['player']]['hand']);self.assertNotIn('rng',obs)
            return original(obs,deck,policy,seed)
        with patch.object(search,'choose_A',checked):rollout(root,state,first,'lucario',1944200,RESPONSES[0],MultiConfig(milliseconds=0),Budget(SimpleNamespace(steps=1024,milliseconds=0)))
        self.assertIn(1,actors)

    def test_full_engine_paired_improvement_executes_only_first_action_and_shadow_retains_parent(self):
        from poketcgsim.agents.multiturn import policy
        state=fixture();root=observe_multiturn(state,0,());root['_search_sample']=lambda seed:state
        parent=parent_choose(root,'lucario',1944200,SelectiveConfig());index=next(i for i,c in enumerate(parent.candidates) if c.action.kind=='end_turn')
        parent=replace(parent,selected_index=index,selective={**parent.selective,'reason':'ordinary_baseline_decision','baseline_route':None,'overridden':False})
        with patch.object(policy,'choose_parent',return_value=parent):
            active=choose(root,'lucario',1944200,MultiConfig(milliseconds=0));shadow=choose(root,'lucario',1944200,MultiConfig(mode='shadow',milliseconds=0))
        self.assertTrue(active.multiturn['overridden']);self.assertEqual(active.multiturn['paired_conditions'],4)
        self.assertNotEqual(active.selected.action.kind,'end_turn');self.assertFalse(active.multiturn['guaranteed_win'])
        self.assertEqual(shadow.selected.action.kind,'end_turn');self.assertTrue(shadow.multiturn['approved']);self.assertFalse(shadow.multiturn['overridden'])
        after,_=apply_action(state,active.selected.action);self.assertEqual(after.turn,3);self.assertEqual(after.step,state.step+1)
    def test_D1_certified_win_does_not_even_sample_alternatives(self):
        from poketcgsim.agents.multiturn import policy
        state=fixture();root=observe_multiturn(state,0,());parent=parent_choose(root,'lucario',1944200,SelectiveConfig())
        parent=replace(parent,selective={**parent.selective,'baseline_route':{'results':[{'win':True}]}})
        root['_search_sample']=lambda seed:(_ for _ in ()).throw(AssertionError('certified win must be protected'))
        with patch.object(policy,'choose_parent',return_value=parent):decision=choose(root,'lucario',1944200,MultiConfig(milliseconds=0))
        self.assertEqual(decision.selected.action,parent.selected.action);self.assertEqual(decision.multiturn['new_nodes'],0)

    def test_saved_live_and_clock_stop_replay_and_private_gate(self):
        from poketcgsim.ui.session import ManualMatch
        from poketcgsim.replay.history import ReplayHistory
        from poketcgsim.agents.multiturn import policy
        from time import perf_counter
        for clock_stop in (False,True):
            version=register(MultiConfig(milliseconds=0 if not clock_stop else 300))
            match=ManualMatch(SNAPSHOT,('lucario','rayquaza'),1944200,controllers=('ai','ai'),policy=version)
            match._state=fixture();match._reset_history()
            if clock_stop:
                with patch.object(policy,'perf_counter',lambda:perf_counter()-2):match.ai_step()
                self.assertEqual(match.history.current.decision.multiturn['reason'],'time_safety')
            else:match.ai_step()
            self.assertIsNone(match.view()['ai_decision']);match.set_full_info(True)
            self.assertIsNotNone(match.view()['ai_decision'].multiturn)
            restored=ReplayHistory.from_document(match.history.document());self.assertEqual(restored.current.hash,match.history.current.hash)
    def test_batch_identity_keeps_old_DBs_but_rejects_new_source_tamper(self):
        import json
        from poketcgsim.simulation.batch import BatchConfig,identity,compatible_identity
        version=register(MultiConfig());cfg=BatchConfig(1,(('lucario','rayquaza'),),(version,'s6-heuristic-2'),1944201)
        current=identity(SNAPSHOT,cfg);self.assertIn('agents/multiturn/search.py',current['sources'])
        bad=deepcopy(current);bad['sources']['agents/multiturn/search.py']='tampered';self.assertFalse(compatible_identity(bad,current))
        oldcfg=replace(cfg,versions=('s11j2-ecfcecae0526fc2f','s6-heuristic-2'))
        retained=identity(SNAPSHOT,oldcfg);prior=deepcopy(retained)
        transition=json.loads((Path(__file__).resolve().parents[1]/'src/poketcgsim/simulation/s11j3_dispatch_compatibility.json').read_text(encoding='utf-8'))
        prior['sources'].update(transition['old']);self.assertTrue(compatible_identity(prior,retained))

    def test_partial_clock_stop_replays_the_same_completed_pairs_and_paths(self):
        from poketcgsim.agents.search.core import Exhausted
        state=fixture();root=observe_multiturn(state,0,());original=Budget.check
        def limited(budget):
            if budget.config.steps>256 and budget.transitions>=17:
                budget.stop='time';raise Exhausted
            return original(budget)
        with patch.object(Budget,'check',limited):decision=choose(root,'lucario',1944200,MultiConfig())
        self.assertEqual(decision.multiturn['reason'],'time_safety');self.assertEqual(decision.multiturn['new_nodes'],17)
        root['_selective_replay']=decision.selective;root['_multiturn_replay']=decision.multiturn
        replayed=choose(root,'lucario',1944200,MultiConfig())
        self.assertEqual({k:v for k,v in decision.multiturn.items() if k!='seconds'},{k:v for k,v in replayed.multiturn.items() if k!='seconds'})

    def test_replanning_after_actual_response_and_gui_text_distinguish_guarantees(self):
        from poketcgsim.ui.multiturn_text import report_text
        state=fixture();root=observe_multiturn(state,0,());first=choose(root,'lucario',1944200,MultiConfig(milliseconds=0))
        root['_multiturn_previous']={**first.multiturn,'root_turn':1}
        second=choose(root,'lucario',1944200,MultiConfig(milliseconds=0))
        self.assertEqual(second.multiturn['replan'],'replanned_after_response')
        self.assertIn('勝利保証ではありません',report_text(second.multiturn));self.assertIn('先頭1手だけ',report_text(second.multiturn))

    def test_private_GUI_multiturn_dialog_at_both_desktop_sizes(self):
        import tempfile
        from PySide6.QtWidgets import QApplication,QDialog,QPlainTextEdit
        from poketcgsim.ui.session import ManualMatch
        from poketcgsim.ui.desktop import MatchWindow
        app=QApplication.instance() or QApplication([]);version=register(MultiConfig(milliseconds=0))
        match=ManualMatch(SNAPSHOT,('lucario','rayquaza'),1944200,controllers=('ai','ai'),policy=version)
        match._state=fixture();match._reset_history();match.ai_step();seen=[]
        def inspect(dialog):
            dialog.show();app.processEvents();texts=dialog.findChild(QPlainTextEdit).toPlainText();seen.append(texts)
            self.assertIn('相手の行動',texts);self.assertIn('勝利保証ではありません',texts)
            dialog.close();return 0
        with tempfile.TemporaryDirectory() as temp:
            window=MatchWindow(SNAPSHOT,temp);window.images.online=False;window.session=match;window.view_state=match.view()
            try:
                with patch.object(QDialog,'exec',inspect):
                    window.show_multiturn_plan();self.assertEqual(seen,[])
                    match.set_full_info(True);window.view_state=match.view()
                    for width,height in ((1280,720),(1440,900)):
                        window.resize(width,height);window.show();app.processEvents();window.show_multiturn_plan()
                self.assertEqual(len(seen),2)
            finally:window.close()

if __name__=='__main__':unittest.main()
