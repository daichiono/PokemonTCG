from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from random import Random
import tempfile
import unittest
from unittest.mock import patch

from poketcgsim.agents.ablation.policy import settings, register
from poketcgsim.agents.planner.config import PlannerConfig, register as register_planner, load
from poketcgsim.agents.planner.adapter import observe_planner, PlannerEntry
from poketcgsim.agents.planner.policy import choose
from poketcgsim.agents.planner.goals import generate, inverse, NAMES
from poketcgsim.agents.planner.execution import first_action
from poketcgsim.agents.policy import Heuristic
from poketcgsim.agents.search.core import information_key
from poketcgsim.agents.tactical.policy import version_for
from poketcgsim.replay.history import ReplayHistory
from poketcgsim.replay.snapshot import state_hash
from poketcgsim.rules.engine import apply_action, legal_actions
from test_s5 import scenario, SNAPSHOT
from poketcgsim.ui.session import ManualMatch


class PlannerTests(unittest.TestCase):
    def setUp(self):
        # Configurable functional-test evaluator, independent of study B selection.
        self.aux=register(settings('s6-heuristic-2',100))
        self.config=PlannerConfig(self.aux,milliseconds=0)

    def plan(self,state,deck='water',config=None,entries=()):
        return choose(observe_planner(state,state.current,entries),deck,101,config or self.config)

    def water(self,damage=0,evolve=False):
        return scenario(('water','rayquaza'),
            ({'active':['46705'] if evolve else ['46705','48932'],
              'hand':['48932','47905'] if evolve else ['47905']},
             {'active':['50396'],'damage':damage}))._state

    def lucario(self):
        return scenario(('lucario','rayquaza'),({'active':['43761'],'energy':['50752'],
            'hand':['50912','50752']},{'active':['50396'],'damage':200}))._state

    def test_inverse_and_multiaction_route_uses_real_legal_order(self):
        state=self.lucario(); original=state; before=state_hash(state)
        d=self.plan(state,'lucario')
        self.assertFalse(d.planner['fallback'])
        self.assertEqual(d.planner['goal']['kind'],'WIN_NOW')
        kinds=[a['kind'] for a in d.planner['plan']]
        self.assertIn('evolve',kinds); self.assertIn('attach',kinds); self.assertIn('attack',kinds)
        from poketcgsim.domain.game import Action
        for raw in d.planner['plan']:
            action=Action(raw['actor'],raw['kind'],raw['target'],raw['card'],tuple(raw['payment']))
            self.assertIn(action,legal_actions(state)); state,_=apply_action(state,action)
        self.assertEqual(state.winner,0)
        self.assertEqual(before,state_hash(original))

    def test_no_hidden_order_hand_prizes_or_rng_influences_plan(self):
        state=self.water(); board=state.players[1]
        state=state.board(1,replace(board,hand=board.deck[-1:],deck=board.deck[:-1]))
        board=state.players[1]
        changed=state.board(1,replace(board,hand=board.deck[:1],deck=board.deck[1:]+board.hand,prizes=tuple(reversed(board.prizes))))
        changed=changed.board(0,replace(changed.players[0],deck=tuple(reversed(changed.players[0].deck))))
        changed=replace(changed,rng=Random(999).getstate())
        a,b=observe_planner(state,0,()),observe_planner(changed,0,())
        self.assertEqual(information_key(a),information_key(b))
        before=state_hash(state); left=self.plan(state); right=self.plan(changed)
        self.assertEqual(left,right)
        self.assertEqual({k:v for k,v in left.planner.items() if k!='seconds'},
                         {k:v for k,v in right.planner.items() if k!='seconds'})
        self.assertEqual(before,state_hash(state))

    def test_goal_is_maintained_across_attach_and_attack(self):
        state=self.water(); obs=observe_planner(state,0,()); first=choose(obs,'water',101,self.config)
        self.assertEqual([a['kind'] for a in first.planner['plan']],['attach','attack'])
        after,events=apply_action(state,first.selected.action)
        second=self.plan(after,entries=(PlannerEntry(after,first.selected.action,events,first),))
        self.assertEqual(second.planner['goal']['key'],first.planner['goal']['key'])
        self.assertFalse(second.planner['goal_changed'])
        self.assertEqual(second.selected.action.kind,'attack')

    def test_unknown_draw_is_conditional_and_not_a_certified_win(self):
        state=scenario(('dragapult','rayquaza'),({'active':['46779','46780']},{'active':['50396']}))._state
        d=self.plan(state,'dragapult')
        kinds=[a['kind'] for a in d.planner['plan']]
        if 'scouting_orders' in kinds:
            self.assertEqual(kinds[-1],'scouting_orders'); self.assertTrue(d.planner['conditional'])
            self.assertFalse(d.planner['goal_achieved_in_model'])
        self.assertLessEqual(d.planner['nodes'],512)

    def test_missing_sampler_and_node_bound_fallback_are_legal(self):
        state=self.water(); obs=observe_planner(state,0,()); obs.pop('_search_sample')
        d=choose(obs,'water',101,self.config)
        self.assertTrue(d.planner['fallback']); self.assertEqual(d.planner['failure'],'sampler_unavailable')
        tiny=self.plan(state,config=replace(self.config,steps=1))
        self.assertLessEqual(tiny.planner['nodes'],1); self.assertTrue(tiny.planner['fallback'])
        self.assertIn(tiny.selected.action,legal_actions(state))
        with self.assertRaises(ValueError): first_action((),obs)

    def test_ability_win_and_fatal_bomb_guard(self):
        match=scenario(('lucario','rayquaza'),({'active':['43761','50912'],'bench':[['45893','46726']]},
            {'active':['50396'],'damage':250}))
        state=match._state
        d=self.plan(state,'lucario')
        self.assertEqual(d.selected.action.kind,'bomb'); self.assertEqual(d.planner['goal']['kind'],'WIN_NOW')
        enemy=state.players[1]
        dangerous=state.board(1,replace(enemy,prizes=enemy.prizes[:1],deck=enemy.deck+enemy.prizes[1:],active=replace(enemy.active,damage=0)))
        d=self.plan(dangerous,'lucario')
        self.assertNotEqual(d.selected.action.kind,'bomb')

    def test_public_protection_can_outrank_attack_and_no_fixed_goal_order(self):
        state=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50609'],
            'damage':270,'bench':[['48543']]},{'active':['43263'],'energy':['50752','50752','50752']}))._state
        d=self.plan(state,'rayquaza')
        self.assertEqual(d.selected.action.kind,'retreat')
        self.assertEqual(d.planner['goal']['kind'],'PROTECT_ATTACKER')

    def test_goal_schema_and_inverse_reports_known_resources_only(self):
        obs=observe_planner(self.lucario(),0,()); e=Heuristic(obs,'lucario','deck')
        goals=generate(obs,'lucario'); self.assertEqual(set(NAMES),{g.kind for g in goals}|{'DEVELOP_FOLLOWUP','PROTECT_ATTACKER'})
        pre=inverse(e,e.active)
        self.assertTrue(pre['evolution_required']); self.assertEqual(pre['missing_colors'],{'steel':1})
        self.assertTrue(pre['evolution_timing_legal'])
        self.assertTrue(all(c in obs['visible_definitions'] for c in pre['known_evolution_cards']))

    def test_replay_and_tampered_plan_rejected(self):
        version=register_planner(replace(self.config,steps=32))
        match=ManualMatch(SNAPSHOT,('water','rayquaza'),1054000,controllers=('ai','ai'),policy=version)
        for _ in range(18):
            if match.can_ai_step: match.ai_step()
        document=match.history.document()
        restored=ReplayHistory.from_document(document)
        self.assertEqual(restored.current.hash,match.history.current.hash)
        changed=deepcopy(document)
        node=next(n for n in changed['snapshots'].values() if n.get('decision') and n['decision']['planner']['plan'])
        node['decision']['planner']['plan'][0]['kind']='end_turn'
        with self.assertRaises(ValueError): ReplayHistory.from_document(changed)

    def test_retained_h_ids_and_profile_tampering(self):
        self.assertEqual(version_for('s6-heuristic-2'),'s11h-c2ce41363bbef6d3')
        self.assertEqual(version_for('s9-8ba8620b63aa239f'),'s11h-0c28ed62c244fd61')
        version=register_planner(self.config)
        self.assertEqual(load(version),self.config)

    def test_goal_changed_after_conditional_observation(self):
        state=self.water(); root=observe_planner(state,0,())
        first=choose(root,'water',101,self.config)
        # A conditional acquisition has resolved, but the expected energy is
        # unavailable. Replan from the actual permitted hand, never a suffix.
        board=state.players[0]; state=state.board(0,replace(board,hand=(),discard=board.discard+board.hand))
        root=observe_planner(state,0,()); previous=deepcopy(first.planner)
        previous['conditional']=True; previous['conditional_from_action']=0; root['_planner_previous']=previous
        d=choose(root,'water',101,self.config)
        self.assertIn('conditional',d.planner['change_reason'])
        self.assertNotEqual(d.planner.get('goal'),previous['goal'])
        self.assertIn(d.selected.action,legal_actions(state))

    def test_no_development_credit_for_only_switching_positions(self):
        state=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50609'],
            'bench':[['48543']]},{'active':['43761']}))._state
        root=observe_planner(state,0,()); goals=generate(root,'rayquaza')
        action=next(a for a in legal_actions(state) if a.kind=='retreat')
        after,events=apply_action(state,action); leaf=observe_planner(after,0,())
        from poketcgsim.agents.planner.goals import achieved
        self.assertFalse(any(achieved(g,root,leaf,'rayquaza',events,(action,)) for g in goals if g.kind=='DEVELOP_ATTACKER'))

    def test_old_i2_db_identity_accepts_only_enumerated_dispatch_change(self):
        import sqlite3
        from contextlib import closing
        from poketcgsim.simulation.batch import config_from_document,identity,compatible_identity
        p=Path(__file__).resolve().parents[1]/'data/training_runs/s11-i2-multiplier-ga/g0-train/parent-0-o0-s0.ptcgbatch.sqlite3'
        if not p.exists(): self.skipTest('Local private I2 DB not present')
        with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            stored=json.loads(db.execute("select value from meta where key='identity'").fetchone()[0])
        cfg=config_from_document(stored); current=identity(SNAPSHOT,cfg)
        # S12 changes card effects: a real old DB must not resume under them.
        self.assertNotEqual(stored['card_effect_revision'],current['card_effect_revision'])
        self.assertFalse(compatible_identity(stored,current))
        # Separately retain the original same-rule dispatch compatibility check.
        same_rules=deepcopy(current)
        same_rules['card_effect_revision']=stored['card_effect_revision']
        self.assertTrue(compatible_identity(stored,same_rules))
        changed=deepcopy(stored); changed['sources']['agents/ablation/policy.py']='tampered'
        self.assertFalse(compatible_identity(changed,same_rules))

    def test_planner_profile_and_identity_source_mismatch_rejected(self):
        from poketcgsim.agents import evaluation
        from poketcgsim.simulation.batch import BatchConfig,identity,compatible_identity
        with tempfile.TemporaryDirectory() as folder,patch.object(evaluation,'DIRECTORY',Path(folder)):
            aux=register(settings('s6-heuristic-2',100)); cfg=PlannerConfig(aux,steps=32)
            version=register_planner(cfg); path=Path(folder)/f'{version}.json'
            ident=identity(SNAPSHOT,BatchConfig(1,(('water','rayquaza'),),(version,'s6-heuristic-2'),1054002))
            changed=deepcopy(ident); changed['sources']['agents/planner/policy.py']='tampered'
            self.assertFalse(compatible_identity(changed,ident))
            doc=json.loads(path.read_text(encoding='utf-8')); doc['config']['steps']+=1
            path.write_text(json.dumps(doc),encoding='utf-8')
            with self.assertRaises(ValueError): load(version)

    def test_time_safety_replay_and_depth_include_forced_prizes(self):
        state=self.lucario(); root=observe_planner(state,0,())
        with patch('poketcgsim.agents.planner.policy.perf_counter',return_value=0),patch('poketcgsim.agents.search.core.perf_counter',return_value=1):
            d=choose(root,'lucario',101,replace(self.config,milliseconds=500))
        self.assertTrue(d.planner['fallback']); self.assertEqual(d.planner['failure'],'time_safety')
        again=observe_planner(state,0,()); again['_planner_replay']=d.planner
        replay=choose(again,'lucario',101,replace(self.config,milliseconds=500))
        self.assertEqual(replay,d)
        self.assertEqual({k:v for k,v in d.planner.items() if k!='seconds'},
            {k:v for k,v in replay.planner.items() if k!='seconds'})
        limited=self.plan(state,'lucario',replace(self.config,depth=3))
        self.assertLessEqual(len(limited.planner['plan']),3)

    def test_private_planner_display_and_public_view_redaction(self):
        from poketcgsim.ui.planner_text import report_text
        version=register_planner(replace(self.config,steps=32))
        match=ManualMatch(SNAPSHOT,('water','rayquaza'),1054003,controllers=('ai','ai'),policy=version)
        for _ in range(12):
            if match.can_ai_step: match.ai_step()
        self.assertIsNone(match.view()['ai_decision'])
        self.assertIsNone(match.decision_context())
        match.set_full_info(True)
        decision=match.view()['ai_decision']; context=match.decision_context()
        self.assertIsNotNone(decision); self.assertIsNotNone(context)
        text=report_text(decision.planner,context,{})
        for label in ('現在の目標','不足・前提条件','予定行動','フォールバック','探索ノード','判断時間'):
            self.assertIn(label,text)

    def test_actual_goal_meter_separates_model_prediction_from_execution(self):
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
        from s11_planner_metrics import PlannerMeter
        state=self.water(); root=observe_planner(state,0,()); d=choose(root,'water',101,self.config)
        self.assertEqual(d.planner['goal']['kind'],'ATTACK_NOW')
        meter=PlannerMeter(0,'water',101)
        after,events=apply_action(state,d.selected.action)
        meter.inspect(state,d,root,after,events)
        self.assertFalse(meter.success); self.assertFalse(meter.assisted)
        obs=observe_planner(after,0,(PlannerEntry(state,None,()),PlannerEntry(after,d.selected.action,events,d)))
        second=choose(obs,'water',101,self.config)
        final,events=apply_action(after,second.selected.action)
        meter.inspect(after,second,obs,final,events)
        self.assertEqual(meter.success['ATTACK_NOW'],1)

    def test_common_planner_finds_acceleration_and_attachment_win(self):
        state=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50610'],
            'bench':[['48543']],'hand':['50609','50609','50609']},
            {'active':['43761','50912'],'damage':80}))._state
        d=self.plan(state,'rayquaza')
        self.assertEqual(d.planner['goal']['kind'],'WIN_NOW')
        kinds=[a['kind'] for a in d.planner['plan']]
        self.assertIn('attach',kinds); self.assertIn('golden_flame',kinds); self.assertIn('attack',kinds)
        self.assertLessEqual(len(kinds),8)

    def test_five_deck_headless_completion_with_configurable_test_evaluator(self):
        from poketcgsim.simulation.headless import PreparedDecks,run_headless
        decks=('water','slowking','lucario','rayquaza','dragapult')
        prepared=PreparedDecks(SNAPSHOT,decks)
        version=register_planner(replace(self.config,milliseconds=500))
        for index,deck in enumerate(decks):
            opponent='rayquaza' if deck=='water' else 'water'
            r=run_headless(prepared,(deck,opponent),(version,'s6-heuristic-2'),1054010+index,index%2,timeout_seconds=30)
            self.assertTrue(r['completed'],(deck,r['reason'],r['error']))
            self.assertIsNone(r['error'])

    def test_coincident_particles_do_not_make_unknown_copy_top_certain(self):
        state=scenario(('slowking','rayquaza'),({'active':['45977','45978'],'energy':['48307','48307']},
            {'active':['50396'],'damage':200}))._state
        obs=observe_planner(state,0,()); sample=obs['_search_sample'](123)
        board=sample.players[0]
        card=next(c for c in board.deck if sample.definition(c).copy_only)
        sample=sample.board(0,replace(board,deck=(card,)+tuple(c for c in board.deck if c!=card)))
        obs['_search_sample']=lambda seed:sample
        d=choose(obs,'slowking',101,self.config)
        kinds=[a['kind'] for a in d.planner['plan']]
        self.assertNotIn('copy_attack',kinds)
        self.assertFalse(d.planner.get('goal',{}).get('kind')=='WIN_NOW')

    def test_partial_clock_stop_replay_keeps_canonical_fallback_metadata(self):
        from poketcgsim.agents.search.core import Budget,Exhausted
        version=register_planner(replace(self.config,milliseconds=500))
        match=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50610'],
            'bench':[['48543']],'hand':['50609','50609','50609']},{'active':['43761','50912'],'damage':80}))
        match.controllers=('ai','ai');match.policy=version;match._reset_history()
        original=Budget.check
        def clock_stop(budget):
            if budget.transitions>=4:
                budget.stop='time';raise Exhausted
            original(budget)
        obs=observe_planner(match._state,0,match.history.path)
        with patch.object(Budget,'check',clock_stop):
            d=choose(obs,'rayquaza',match.ai_seed,replace(self.config,milliseconds=500))
        self.assertEqual(d.planner['failure'],'time_safety');self.assertEqual(d.planner['nodes'],4)
        match._commit_actions((d.selected.action,),d)
        restored=ReplayHistory.from_document(match.history.document())
        self.assertEqual(restored.current.hash,match.history.current.hash)


if __name__=='__main__': unittest.main()
