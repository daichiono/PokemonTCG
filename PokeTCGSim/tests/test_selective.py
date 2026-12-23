from dataclasses import replace
from copy import deepcopy
from random import Random
import unittest
from unittest.mock import patch
from poketcgsim.agents.selective.config import SelectiveConfig,register,load
from poketcgsim.agents.selective.policy import choose,from_document
from poketcgsim.agents.selective.adapter import observe_selective
from poketcgsim.agents.selective.comparator import gate
from poketcgsim.agents.ablation.policy import choose as baseline,load as load_aux
from poketcgsim.agents.search.core import information_key
from poketcgsim.rules.engine import legal_actions,apply_action
from poketcgsim.replay.snapshot import state_hash
from test_s5 import scenario

class SelectiveTests(unittest.TestCase):
    def state(self):
        return scenario(('lucario','rayquaza'),({'active':['43761'],'energy':['50752'],
            'hand':['50912','50752']},{'active':['50396'],'damage':200}))._state
    def decision(self,state=None,mode='tactical',**kw):
        s=state or self.state();return choose(observe_selective(s,s.current,()),'lucario',101,SelectiveConfig(mode=mode,milliseconds=0,**kw))
    def B(self,obs):return baseline(obs,'lucario','deck',101,load_aux(SelectiveConfig().evaluator))
    def test_disabled_and_shadow_preserve_baseline_candidate_order_and_choice(self):
        obs=observe_selective(self.state(),0,());b=self.B(obs)
        for mode in ('disabled','shadow_strict','shadow_tactical'):
            d=choose(obs,'lucario',101,SelectiveConfig(mode=mode,milliseconds=0))
            self.assertEqual(d.selected_index,b.selected_index);self.assertEqual(d.candidates,b.candidates)
    def test_existing_winning_route_is_not_overridden_for_a_different_order(self):
        d=self.decision();r=d.selective
        self.assertFalse(r['overridden']);self.assertTrue(r['triggered']);self.assertIsNotNone(r['baseline_route'])
        self.assertTrue(all(x['win'] for x in r['baseline_route']['results']))
        self.assertEqual(r['reason'],'baseline_certified_win')
    def test_baseline_and_alternative_paths_are_legal_and_terminal_wins(self):
        d=self.decision()
        from poketcgsim.domain.game import Action
        for key in ('baseline_route','alternative_route'):
            state=self.state()
            for raw in d.selective[key]['path']:
                a=Action(raw['actor'],raw['kind'],raw['target'],raw['card'],tuple(raw['payment']))
                self.assertIn(a,legal_actions(state));state,_=apply_action(state,a)
            self.assertEqual(state.winner,0)
    def test_node_budget_and_missing_sampler_keep_B(self):
        obs=observe_selective(self.state(),0,());b=self.B(obs)
        d=choose(obs,'lucario',101,SelectiveConfig(steps=1,milliseconds=0));self.assertEqual((d.selected_index,d.candidates),(b.selected_index,b.candidates));self.assertLessEqual(d.selective['nodes'],1)
        obs.pop('_search_sample');d=choose(obs,'lucario',101,SelectiveConfig());self.assertEqual((d.selected_index,d.candidates),(b.selected_index,b.candidates));self.assertEqual(d.selective['reason'],'sampler_unavailable')
    def test_clock_stop_keeps_B_even_with_partial_candidates(self):
        obs=observe_selective(self.state(),0,());b=self.B(obs)
        with patch('poketcgsim.agents.search.core.perf_counter',return_value=1e20):d=choose(obs,'lucario',101,SelectiveConfig())
        self.assertEqual((d.selected_index,d.candidates),(b.selected_index,b.candidates));self.assertEqual(d.selective['reason'],'time_safety');self.assertFalse(d.selective['approved'])
    def test_hidden_zone_permutation_rng_and_input_immutability(self):
        s=self.state();board=s.players[1];changed=s.board(1,replace(board,deck=tuple(reversed(board.deck)),prizes=tuple(reversed(board.prizes))))
        changed=replace(changed,rng=Random(999).getstate());before=state_hash(s)
        a=self.decision(s);b=self.decision(changed)
        self.assertEqual(information_key(observe_selective(s,0,())),information_key(observe_selective(changed,0,())))
        self.assertEqual({k:v for k,v in a.selective.items() if k!='seconds'},{k:v for k,v in b.selective.items() if k!='seconds'})
        self.assertEqual(before,state_hash(s))
    def test_replay_metadata_and_immutable_profile(self):
        config=SelectiveConfig(mode='tactical',milliseconds=0);version=register(config);self.assertEqual(load(version),config)
        obs=observe_selective(self.state(),0,());d=choose(obs,'lucario',101,config)
        self.assertEqual(d,from_document(d.document()));obs['_selective_replay']=d.selective
        again=choose(obs,'lucario',101,config)
        self.assertEqual({k:v for k,v in d.selective.items() if k!='seconds'},{k:v for k,v in again.selective.items() if k!='seconds'})
    def test_strict_gate_ignores_attack_and_resource_only_proposals(self):
        r=self.decision().selective['baseline_route']['results'][0];b={**r,'win':False,'attacked':False}
        a={**b,'attacked':True};self.assertEqual(gate(b,a,'strict'),(False,'strict_scope'))
        self.assertEqual(gate(b,a,'tactical'),(True,'ATTACK_NOW'))
    def test_gate_rejects_excess_consumption_and_accepts_certified_win_loss_avoidance(self):
        r=self.decision().selective['baseline_route']['results'][0];b={**r,'win':False,'attacked':False}
        a={**b,'attacked':True,'energy_delta':b['energy_delta']-3};self.assertEqual(gate(b,a,'tactical'),(False,'excess_resource_cost'))
        self.assertEqual(gate(b,{**a,'win':True},'strict'),(True,'WIN_NOW'))
        self.assertEqual(gate({**b,'loss':True},b,'strict'),(True,'AVOID_CRITICAL_LOSS'))
    def test_ordinary_draw_and_protective_retreat_remain_B(self):
        s=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50609'],'damage':270,'bench':[['48543']]},{'active':['43263'],'energy':['50752','50752','50752']}))._state
        obs=observe_selective(s,0,());d=choose(obs,'rayquaza',101,SelectiveConfig(mode='tactical',milliseconds=0))
        self.assertEqual(d.selected.action.kind,'retreat');self.assertFalse(d.selective['overridden'])
    def test_plan_loss_returns_to_B_without_forcing_previous_goal(self):
        obs=observe_selective(self.state(),0,());obs['_selective_previous']={'overridden':True,'alternative_route':{'path':[]}}
        d=choose(obs,'lucario',101,SelectiveConfig(mode='disabled',milliseconds=0));self.assertTrue(d.selective['returned_to_B']);self.assertEqual((d.selected_index,d.candidates),(self.B(obs).selected_index,self.B(obs).candidates))
    def test_private_display_explicitly_distinguishes_shadow(self):
        from poketcgsim.ui.selective_text import report_text
        text=report_text(self.decision(mode='shadow_tactical').selective)
        self.assertIn('実際はBを実行',text);self.assertIn('既存AI B',text)

    def test_disabled_five_deck_games_and_shadow_game_have_same_state_as_B(self):
        from poketcgsim.simulation.headless import PreparedDecks,run_headless
        from test_s5 import SNAPSHOT
        decks=('water','slowking','lucario','rayquaza','dragapult');prepared=PreparedDecks(SNAPSHOT,decks)
        disabled=register(SelectiveConfig(mode='disabled'));shadow=register(SelectiveConfig(mode='shadow_tactical'))
        for index,deck in enumerate(decks):
            opponent='rayquaza' if deck=='water' else 'water';pair=(deck,opponent);seed=1344210+index
            reference=run_headless(prepared,pair,(SelectiveConfig().evaluator,'s6-heuristic-2'),seed,index%2)
            result=run_headless(prepared,pair,(disabled,'s6-heuristic-2'),seed,index%2)
            self.assertTrue(result['completed']);self.assertEqual(result['state_hash'],reference['state_hash'])
            if index==0:
                shadow_result=run_headless(prepared,pair,(shadow,'s6-heuristic-2'),seed,index%2)
                self.assertEqual(shadow_result['state_hash'],reference['state_hash'])

    def test_gui_redaction_replay_and_batch_meter_integration(self):
        from poketcgsim.ui.session import ManualMatch
        from poketcgsim.replay.history import ReplayHistory
        from test_s5 import SNAPSHOT
        import sys
        from pathlib import Path
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
        from s11_selective_metrics import SelectiveMeter
        version=register(SelectiveConfig(mode='tactical',milliseconds=0))
        match=ManualMatch(SNAPSHOT,('water','rayquaza'),1344215,controllers=('ai','ai'),policy=version)
        for _ in range(10):
            if match.can_ai_step:match.ai_step()
        self.assertIsNone(match.view()['ai_decision']);self.assertIsNone(match.decision_context())
        match.set_full_info(True);self.assertIsNotNone(match.view()['ai_decision'].selective)
        restored=ReplayHistory.from_document(match.history.document());self.assertEqual(restored.current.hash,match.history.current.hash)
        state=self.state();obs=observe_selective(state,0,());d=self.decision(state);after,events=apply_action(state,d.selected.action)
        meter=SelectiveMeter(0,'lucario',101);meter.inspect(state,d,obs,after,events)
        self.assertEqual(meter.s['decisions'],1);self.assertEqual(len(meter.times),1)

    def test_unknown_continuation_keeps_B_and_invalidated_intention_is_logged(self):
        s=scenario(('lucario','rayquaza'),({'active':['43263'],'energy':['50752'],'bench':[['43761','50912']],'hand':['50752']},{'active':['50396']}))._state
        d=choose(observe_selective(s,0,()),'lucario',101,SelectiveConfig(mode='tactical',milliseconds=0))
        self.assertFalse(d.selective['overridden']);self.assertIn(d.selective['reason'],('baseline_incomparable','no_clear_benefit','no_comparable_alternative'))
        obs=observe_selective(self.state(),0,());obs['_selective_previous']={'overridden':True,'alternative_route':{'path':[{}, {'kind':'invalid'}]}}
        d=choose(obs,'lucario',101,SelectiveConfig(mode='disabled'));self.assertTrue(d.selective['previous_plan_invalidated'])

    def test_gate_never_trades_baseline_certified_win_for_nonwinning_attack(self):
        r=self.decision().selective['baseline_route']['results'][0]
        b={**r,'win':True,'attacked':False};a={**r,'win':False,'attacked':True,'prizes_taken':0}
        self.assertEqual(gate(b,a,'tactical'),(False,'baseline_certified_win'))
        self.assertEqual(gate(b,{**a,'win':True},'tactical'),(False,'baseline_certified_win'))

    def test_attack_override_cannot_reduce_already_verified_prizes(self):
        r=self.decision().selective['baseline_route']['results'][0]
        b={**r,'win':False,'attacked':False,'prizes_taken':2};a={**r,'win':False,'attacked':True,'prizes_taken':0}
        self.assertEqual(gate(b,a,'tactical'),(False,'worse_prizes_taken'))

if __name__=='__main__':unittest.main()
