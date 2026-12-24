"""New card boundaries, replay, information access and unchanged family policies."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from test_s3 import scene, give, step
from poketcgsim.domain.game import Attack, Definition, Pokemon
from poketcgsim.rules.engine import start_game, legal_actions, apply_action, observe
from poketcgsim.replay.snapshot import save_state, load_state, validate_state
from poketcgsim.effects.catalog import trainer_definitions
from poketcgsim.effects.continuous import tool_attack_damage
from poketcgsim.agents.observation import KnownTopTracker
from poketcgsim.simulation.headless import PreparedDecks as SharedPrepared, run_headless as shared_run
from s12_version_headless import PreparedDecks, run_headless
from s12_version_inputs import snapshot, VERSIONS


class VersionEffectsTests(unittest.TestCase):
    def gilly(self):
        s=give(replace(scene(),turn=3),0,'official:50406')
        return step(s,'gilly')[0]

    def test_gilly_three_supporters_or_stadiums_not_one_per_type(self):
        for category in ('supporter','stadium'):
            s=self.gilly(); initial=s
            for _ in range(3):
                a=next(a for a in legal_actions(s) if a.card and s.definition(a.card).kind==category)
                before=s;s,events=apply_action(s,a);validate_state(s)
                self.assertEqual((s,events),apply_action(load_state(save_state(before)),a))
                if s.phase=='gilly_search':
                    self.assertNotIn(a,legal_actions(s))
            self.assertEqual(s.phase,'main')
            self.assertEqual(len(s.players[0].hand),len(initial.players[0].hand)+3)
            self.assertEqual(len(next(e.cards for e in events if e.kind=='reveal')),3)
            self.assertTrue(any(e.kind=='shuffle' for e in events))
            self.assertTrue(s.players[0].supporter_used)

    def test_gilly_optional_zero_two_and_no_hidden_opponent_deck(self):
        for count in (0,2):
            s=self.gilly(); before=save_state(s)
            own,other=observe(s,0),observe(s,1)
            self.assertTrue(set(s.players[0].deck)<=own['visible_definitions'].keys())
            self.assertFalse(set(s.players[0].deck)&other['visible_definitions'].keys())
            self.assertTrue(all(not a.card or s.definition(a.card).kind in ('supporter','stadium') for a in legal_actions(s)))
            for _ in range(count):
                s,_=apply_action(s,next(a for a in legal_actions(s) if a.card))
            hand=len(s.players[0].hand);tracker=KnownTopTracker(0,('known',))
            action=next(a for a in legal_actions(s) if a.card is None)
            s,events=apply_action(s,action);tracker.advance(s,action,events)
            self.assertEqual(s.phase,'main');self.assertEqual(len(s.players[0].hand),hand+count)
            self.assertEqual(tracker.known,())
            validate_state(s);self.assertEqual(before,save_state(load_state(before)))

    def test_gilly_supporter_timing_and_no_eligible_search(self):
        s=give(scene(),0,'official:50406')
        self.assertFalse(any(a.kind=='gilly' for a in legal_actions(s)))
        s=replace(s,turn=3);b=s.players[0]
        eligible=tuple(c for c in b.deck if s.definition(c).kind in ('supporter','stadium'))
        s=s.board(0,replace(b,deck=tuple(c for c in b.deck if c not in eligible),hand=b.hand+eligible))
        s,_=step(s,'gilly')
        self.assertEqual(len(legal_actions(s)),1)
        s,_=step(s,'gilly_search')
        self.assertFalse(any(a.kind=='gilly' for a in legal_actions(s)))

    def attack_scene(self,ex=True,weak=False,resist=False,base=100,jamming=False):
        defs=(Definition('test-attacker','basic',hp=800,attack=Attack('hit',0,base),pokemon_type='fire'),
              Definition('test-defender','basic',hp=800,is_ex=ex,weakness='fire' if weak else None,resistance='fire' if resist else None),
              Definition('test-energy','energy'))+trainer_definitions()
        left=('test-attacker',)*20+('test-energy',)*38+('official:46820','official:45791')
        right=('test-defender',)*20+('test-energy',)*40
        s=start_game((left,right),defs,42)
        for side in (0,1):
            b=s.players[side];cards=b.hand+b.deck+b.prizes
            pokemon=[c for c in cards if s.definition(c).kind=='basic'][:2]
            remaining=tuple(c for c in cards if c not in pokemon)
            s=s.board(side,replace(b,active=Pokemon((pokemon[0],)),bench=(Pokemon((pokemon[1],)),),deck=remaining[6:],prizes=remaining[:6],hand=()))
        s=replace(s,phase='main',current=0,first=0,turn=3)
        s=give(s,0,'official:46820');s,_=step(s,'attach_tool',s.players[0].active.stack[0])
        if jamming:
            s=give(s,0,'official:45791');s,_=step(s,'stadium_play')
        return s

    def test_belt_active_ex_before_weakness_resistance_and_suppression(self):
        for kwargs,damage in (({},150),({'ex':False},100),({'weak':True},300),({'resist':True},120),({'jamming':True},100),({'base':0},0)):
            s=self.attack_scene(**kwargs);s,events=step(s,'attack')
            self.assertEqual(next(e.value for e in events if e.kind=='damage'),damage)

    def test_belt_never_bench_or_counters(self):
        s=self.attack_scene();other=s.players[1]
        self.assertEqual(tool_attack_damage(s,0,other.bench[0],100),100)
        # Explicit counter-placement phase: the belt must not modify this effect.
        s=replace(s,phase='phantom_counters',pending=(1,))
        s,events=step(s,'phantom_counters',other.bench[0].stack[0])
        self.assertEqual(next(e.value for e in events if e.kind=='damage_counters'),1)

    def test_belt_spread_damage_active_only(self):
        for phase,base in (('trifrost_targets',110),('cruel_target',100)):
            for active in (True,False):
                s=self.attack_scene();other=s.players[1]
                target=other.active if active else other.bench[0]
                s=replace(s,phase=phase,pending=(1,))
                s,_=step(s,phase,target.stack[0])
                result=s.players[1].active if active else s.players[1].bench[0]
                self.assertEqual(result.damage,base+(50 if active else 0))

    def test_belt_borrowed_attack_uses_actual_attacker_tool(self):
        s=self.attack_scene();source=s.players[0].bench[0].stack[-1]
        s=replace(s,phase='inspiration_choice',ability_source=source)
        s,events=step(s,'copy_attack')
        self.assertEqual(next(e.value for e in events if e.kind=='damage'),150)

    def test_registered_four_versions_compile_and_new_mirrors_are_distinct(self):
        snap=snapshot();prepared=PreparedDecks(snap,VERSIONS)
        self.assertNotEqual(prepared.recipes['water-v1.0'],prepared.recipes['water-v1.1'])
        self.assertNotEqual(prepared.recipes['lucario-v2.1'],prepared.recipes['lucario-v2.2'])
        self.assertEqual(prepared.profile_ids['water-v1.1'],'water')
        s=prepared.start(('water-v1.0','water-v1.1'),3644200,0)
        validate_state(s)

    def test_research_adapter_matches_shared_C_on_old_recipes(self):
        snap=snapshot();C='s11i-2a1e18957f71dfaf'
        a=shared_run(SharedPrepared(snap,('water','lucario')),('water','lucario'),(C,C),3644201,0)
        b=run_headless(PreparedDecks(snap,('water-v1.0','lucario-v2.1')),('water-v1.0','lucario-v2.1'),(C,C),3644201,0)
        self.assertEqual((a['completed'],a['winner'],a['state_hash'],a['steps']), (b['completed'],b['winner'],b['state_hash'],b['steps']))
