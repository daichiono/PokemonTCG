from dataclasses import replace
from copy import deepcopy
from pathlib import Path
from random import Random
import sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from s11_deck_cases import fixtures
from poketcgsim.agents.deck_planner.config import DeckConfig,register,load
from poketcgsim.agents.deck_planner.policy import choose,from_document
from poketcgsim.agents.deck_planner.adapter import observe_deck_planner
from poketcgsim.agents.deck_planner.plans import generate,DECKS
from poketcgsim.agents.selective.policy import choose as parent_choose
from poketcgsim.agents.selective.config import SelectiveConfig,load as load_parent
from poketcgsim.agents.search.core import information_key
from poketcgsim.domain.game import Action
from poketcgsim.rules.engine import legal_actions,apply_action
from poketcgsim.replay.snapshot import state_hash
from test_s5 import scenario,SNAPSHOT

class DeckPlannerTests(unittest.TestCase):
    def decision(self,label,**kw):
        _,deck,state=next(x for x in fixtures() if x[0]==label)
        return choose(observe_deck_planner(state,state.current,()),deck,101,DeckConfig(milliseconds=0,**kw))
    def execute(self,state,raws):
        for raw in raws:
            a=Action(raw['actor'],raw['kind'],raw['target'],raw['card'],tuple(raw['payment']))
            self.assertIn(a,legal_actions(state));state,_=apply_action(state,a)
        return state
    def test_five_independent_plugins_describe_observed_prerequisites(self):
        kinds=set()
        for _,deck,state in fixtures():
            plans=generate(observe_deck_planner(state,state.current,()),deck)
            self.assertTrue(plans);self.assertTrue(plans[0].prerequisites);kinds.add(plans[0].kind)
        self.assertEqual(len(kinds),5)
    def test_known_transform_copy_bomb_acceleration_counters_have_actual_winning_legal_routes(self):
        for label,deck,state in fixtures():
            d=self.decision(label);route=d.selective['baseline_route'] or d.selective['alternative_route']
            self.assertIsNotNone(route,label);self.assertTrue(all(r['win'] for r in route['results']),label)
            self.assertEqual(self.execute(state,route['path']).winner,0,label)
    def test_blind_prize_continuation_never_uses_newly_acquired_cards(self):
        label,deck,state=fixtures()[2];d=self.decision(label);route=d.selective['alternative_route'];root=observe_deck_planner(state,0,())
        self.assertEqual(d.selective['reason'],'baseline_first_action_retained')
        seen_prize=False
        for raw in route['path']:
            if raw['kind']=='bomb_prize':seen_prize=True
            if seen_prize:
                for c in (raw['card'],*raw['payment']):
                    if c and ':' in c:self.assertIn(c,root['visible_definitions'])
        self.assertTrue(seen_prize);self.assertEqual(self.execute(state,route['path']).winner,0)
    def test_prize_identities_cannot_change_certificate_or_known_suffix(self):
        _,deck,state=fixtures()[2];b=state.players[0]
        changed=state.board(0,replace(b,deck=b.prizes+ b.deck[len(b.prizes):],prizes=b.deck[:len(b.prizes)]))
        obs=observe_deck_planner(state,0,());other=observe_deck_planner(changed,0,())
        self.assertEqual(information_key(obs),information_key(other))
        obs['_search_sample']=lambda seed:state;other['_search_sample']=lambda seed:changed
        left=choose(obs,deck,101,DeckConfig(milliseconds=0));right=choose(other,deck,101,DeckConfig(milliseconds=0))
        for r in (left,right):self.assertTrue(all(x['win'] for x in r.selective['alternative_route']['results']))
        self.assertEqual(left.selective['alternative_route']['path'],right.selective['alternative_route']['path'])
        self.assertEqual(self.execute(changed,right.selective['alternative_route']['path']).winner,0)
    def test_transform_shuffle_order_and_future_rng_are_not_required_for_win(self):
        _,deck,state=fixtures()[0];changed=replace(state,rng=Random(991).getstate())
        b=changed.players[0];changed=changed.board(0,replace(b,deck=tuple(reversed(b.deck))))
        root=observe_deck_planner(state,0,());other=observe_deck_planner(changed,0,())
        self.assertEqual(information_key(root),information_key(other))
        d=self.decision('water-known-transform');self.assertEqual(self.execute(changed,d.selective['baseline_route']['path']).winner,0)
    def test_unknown_copy_top_does_not_become_a_guaranteed_copy_win(self):
        s=scenario(('slowking','rayquaza'),({'active':['45977','45978'],'energy':['48307','48307']},{'active':['50396'],'damage':200}))._state
        d=choose(observe_deck_planner(s,0,()),'slowking',101,DeckConfig(milliseconds=0))
        self.assertFalse(d.selective['overridden']);self.assertTrue(d.deckplan['plans'][0]['conditional'])
    def test_unknown_hand_opponent_and_rng_invariance_and_original_state_unchanged(self):
        _,deck,state=fixtures()[2];b=state.players[1];changed=state.board(1,replace(b,deck=tuple(reversed(b.deck)),prizes=tuple(reversed(b.prizes))))
        changed=replace(changed,rng=Random(445).getstate());before=state_hash(state)
        a=choose(observe_deck_planner(state,0,()),deck,101,DeckConfig(milliseconds=0));b=choose(observe_deck_planner(changed,0,()),deck,101,DeckConfig(milliseconds=0))
        self.assertEqual({k:v for k,v in a.selective.items() if k!='seconds'},{k:v for k,v in b.selective.items() if k!='seconds'})
        self.assertEqual(before,state_hash(state))
    def test_plugins_off_preserves_frozen_D1_decision_and_diagnostics(self):
        for _,deck,state in fixtures():
            obs=observe_deck_planner(state,state.current,());a=choose(obs,deck,101,DeckConfig(plugins=False,milliseconds=0));b=parent_choose(obs,deck,101,SelectiveConfig(milliseconds=0))
            self.assertEqual((a.selected_index,a.candidates),(b.selected_index,b.candidates))
            self.assertEqual({k:v for k,v in a.selective.items() if k!='seconds'},{k:v for k,v in b.selective.items() if k!='seconds'})
    def test_budget_and_clock_failure_keep_baseline(self):
        d=self.decision('lucario-bomb-before-attack',steps=1)
        self.assertFalse(d.selective['overridden']);self.assertLessEqual(d.selective['nodes'],1)
        _,deck,state=fixtures()[2];obs=observe_deck_planner(state,0,())
        with patch('poketcgsim.agents.search.core.perf_counter',return_value=1e20):d=choose(obs,deck,101,DeckConfig())
        self.assertEqual(d.selective['reason'],'time_safety');self.assertFalse(d.selective['overridden'])
        obs['_selective_replay']=d.selective;again=choose(obs,deck,101,DeckConfig())
        self.assertEqual({k:v for k,v in d.selective.items() if k!='seconds'},{k:v for k,v in again.selective.items() if k!='seconds'})
    def test_stored_profiles_parser_and_replay_preserve_deck_metadata(self):
        from poketcgsim.ui.session import ManualMatch
        from poketcgsim.replay.history import ReplayHistory
        v=register(DeckConfig(milliseconds=0));self.assertEqual(load(v),DeckConfig(milliseconds=0))
        self.assertEqual(load_parent('s11jb-77eeb97c720bfdb4'),SelectiveConfig())
        m=ManualMatch(SNAPSHOT,('water','rayquaza'),1644200,controllers=('ai','ai'),policy=v)
        for _ in range(10):
            if m.can_ai_step:m.ai_step()
        self.assertIsNone(m.view()['ai_decision']);m.set_full_info(True);self.assertIsNotNone(m.view()['ai_decision'].deckplan)
        restored=ReplayHistory.from_document(m.history.document());self.assertEqual(restored.current.hash,m.history.current.hash)
        d=self.decision('slowking-known-academy');self.assertEqual(d.deckplan,from_document(d.document()).deckplan)
    def test_shadow_preserves_B_while_recording_deck_routes(self):
        d=self.decision('lucario-bomb-before-attack',mode='shadow_strict')
        self.assertFalse(d.selective['overridden']);self.assertEqual(d.selective['final_action'],d.selective['baseline_action'])
    def test_d1_guard_stays_strict_when_attack_only_benefits_exist(self):
        from poketcgsim.agents.selective.comparator import gate
        r=self.decision('rayquaza-known-acceleration').selective['baseline_route']['results'][0]
        base={**r,'win':False,'attacked':False};alt={**base,'attacked':True}
        self.assertEqual(gate(base,alt,'strict'),(False,'strict_scope'))

    def test_plugins_off_five_deck_full_games_equal_parent_in_node_mode(self):
        from poketcgsim.simulation.headless import PreparedDecks,run_headless
        from poketcgsim.agents.selective.config import register as register_parent
        parent=register_parent(SelectiveConfig(milliseconds=0));off=register(DeckConfig(plugins=False,milliseconds=0))
        prepared=PreparedDecks(SNAPSHOT,DECKS)
        for i,deck in enumerate(DECKS):
            pair=(deck,'rayquaza' if deck=='water' else 'water');seed=1644201+i
            a=run_headless(prepared,pair,(parent,'s6-heuristic-2'),seed,i%2,timeout_seconds=30)
            b=run_headless(prepared,pair,(off,'s6-heuristic-2'),seed,i%2,timeout_seconds=30)
            self.assertTrue(a['completed']);self.assertTrue(b['completed']);self.assertEqual(a['state_hash'],b['state_hash'])

    def test_compatibility_enumerates_dispatch_only_and_rejects_deck_code_tamper(self):
        from poketcgsim.simulation.batch import identity,compatible_identity,BatchConfig
        import json
        cfg=BatchConfig(2,(('water','rayquaza'),),('s11jb-77eeb97c720bfdb4','s6-heuristic-2'),1644206)
        current=identity(SNAPSHOT,cfg);old=deepcopy(current)
        transition=json.loads((Path(__file__).resolve().parents[1]/'src/poketcgsim/simulation/s11j2_dispatch_compatibility.json').read_text(encoding='utf-8'))
        old['sources'].update(transition['old']);self.assertTrue(compatible_identity(old,current))
        old['sources']['agents/selective/comparator.py']='tampered';self.assertFalse(compatible_identity(old,current))
        v=register(DeckConfig());current=identity(SNAPSHOT,replace(cfg,versions=(v,'s6-heuristic-2')))
        old=deepcopy(current);old['sources']['agents/deck_planner/search.py']='tampered';self.assertFalse(compatible_identity(old,current))

if __name__=='__main__':unittest.main()
