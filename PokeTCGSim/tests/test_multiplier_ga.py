from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from poketcgsim.agents.ablation.policy import CODES, GROUPS, settings, register
from poketcgsim.agents.multiplier_ga import operators as op
from poketcgsim.agents.multiplier_ga.pipeline import run
from poketcgsim.agents.optimize import OptimizationPaused
from poketcgsim.agents.tactical.policy import version_for


class MultiplierGATests(unittest.TestCase):
    def pool(self):
        return [op.publish({k:value for k in CODES}) for value in (0,25,50,75,100)]

    def test_bounded_deterministic_children_and_gene_provenance(self):
        initial=self.pool(); excluded=set(initial)
        for index in range(12):
            a=op.child(initial,0,index,excluded)
            self.assertEqual(a,op.child(initial,0,index,excluded))
            self.assertEqual(op.validate(a['genes']),op.genes(a['version']))
            reconstructed=dict(a['crossover_genes'])
            for change in a['mutations']: reconstructed[change['gene']]=change['after']
            self.assertEqual(reconstructed,a['genes'])
            excluded.add(a['version'])
        invalid={k:100 for k in CODES}; invalid['real_followup']=125
        with self.assertRaises(ValueError): op.publish(invalid)
        invalid['real_followup']=True
        with self.assertRaises(ValueError): op.validate(invalid)

    def test_blocks_and_anchor_diversity(self):
        left={k:0 for k in CODES}; right={k:100 for k in CODES}
        weights,mask=op.cross(left,right,'block','test')
        for group in GROUPS.values(): self.assertEqual(len({mask[k] for k in group}),1)
        self.assertEqual(weights,{k:(left if mask[k]==0 else right)[k] for k in CODES})
        pool=self.pool(); sixth=op.child(pool,-1,0,set(pool))['version']; pool.append(sixth)
        selected,info=op.select(pool,pool[-1])
        self.assertEqual(selected[:2],pool[:2]); self.assertIn(pool[-1],selected)
        self.assertEqual(len(set(selected)),6)
        self.assertEqual(info['diversity']['unique_genotypes'],6)

    def test_resume_freeze_no_heldout_selection_and_immutable_plan(self):
        initial=self.pool(); initial.append(op.child(initial,-1,0,set(initial))['version'])
        plan={'initial_population':initial,'initial_individuals':{v:{'genes':op.genes(v)} for v in initial},
            'start':initial[0],'controls':{'zero':initial[0],'full':initial[4]},
            'generations':2,'offspring':2,'optimizer_seed':op.SEED}
        original=deepcopy(plan); calls=[]; rows={}; interrupted=[False]
        def evaluate(phase,label,version):
            key=phase+'/'+label
            if key=='g0-train/child-0' and not interrupted[0]:
                interrupted[0]=True; raise OptimizationPaused()
            calls.append(key)
            # Equal wins forbid working-parent updates under the unchanged gate.
            rows[key]=[{'opponent':'fixed','decks':['rayquaza','lucario'],'seed':seed,'first':first,
                'side':0,'completed':True,'winner':first} for seed in (954000,954001) for first in (0,1)]
            return {'incomplete':0,'win_rate':.5}
        with tempfile.TemporaryDirectory() as directory:
            first=run(plan,directory,evaluate,rows.__getitem__)
            self.assertEqual(first['status'],'paused'); self.assertNotIn('frozen',first)
            second=run(plan,directory,evaluate,rows.__getitem__,generation_limit=1)
            self.assertEqual(second['status'],'paused'); self.assertNotIn('frozen',second)
            self.assertFalse(any(k.startswith('final') for k in calls))
            final=run(plan,directory,evaluate,rows.__getitem__)
            self.assertEqual(final['status'],'finished'); self.assertEqual(final['parent'],plan['start'])
            self.assertEqual(final['frozen']['trained'],final['frozen']['start'])
            self.assertIn('alias_of',final['evaluations']['final/trained'])
            self.assertEqual(len(calls),len(set(calls)))
            count=len(calls); run(plan,directory,evaluate,rows.__getitem__)
            self.assertEqual(len(calls),count)
            changed=deepcopy(plan); changed['optimizer_seed']+=1
            with self.assertRaises(ValueError): run(changed,directory,evaluate,rows.__getitem__)
        self.assertEqual(plan,original)

    def test_public_cause_persists_across_opponent_prize_selection(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
        from s11_multiplier_metrics import CauseMeter
        from s11_ablation_metrics import TacticalMeter
        meter=CauseMeter(0,'lucario',1)
        def state(n,finished=False):
            return NS(players=[NS(prizes=tuple(range(n))),NS(prizes=(1,))],phase='finished' if finished else 'main',winner=0 if finished else None)
        def decision(kind,actor): return NS(selected=NS(action=NS(kind=kind,actor=actor)))
        with patch.object(TacticalMeter,'inspect'):
            # Bomb causes a public KO, followed by the opponent's mandatory prize action.
            meter.inspect(state(2),decision('bomb',0),{},state(2),[NS(kind='knockout',actor=1)])
            meter.inspect(state(2),decision('bomb_prize',1),{},state(2),[])
            meter.inspect(state(2),decision('bomb_prize',0),{},state(1),[])
            self.assertEqual(meter.caused_prizes['ability'],1)
            meter.inspect(state(1),decision('phantom_counters',0),{},state(1),[NS(kind='knockout',actor=1)])
            meter.inspect(state(1),decision('prize',0),{},state(0,True),[])
            self.assertEqual(meter.caused_prizes['attack'],1); self.assertEqual(meter.win_cause,'attack')
            # Unknown public KO resets attribution instead of reusing a stale attack.
            meter.inspect(state(1),decision('promote',0),{},state(1),[NS(kind='knockout',actor=1)])
            meter.inspect(state(1),decision('prize',0),{},state(0,True),[])
            self.assertEqual(meter.win_cause,'unknown')

    def test_validated_parent_update_is_frozen_before_final(self):
        initial=self.pool(); initial.append(op.child(initial,-1,0,set(initial))['version'])
        plan={'initial_population':initial,'initial_individuals':{v:{'genes':op.genes(v)} for v in initial},
            'start':initial[0],'controls':{'zero':initial[0],'full':initial[4]},
            'generations':1,'offspring':2,'optimizer_seed':op.SEED}
        rows={}
        with tempfile.TemporaryDirectory() as directory:
            def evaluate(phase,label,version):
                win=label.startswith('child') or label=='proposal'
                if phase=='final':
                    frozen=json.loads((Path(directory)/'final-freeze.json').read_text(encoding='utf-8'))
                    self.assertNotEqual(frozen['trained'],frozen['start'])
                key=phase+'/'+label
                rows[key]=[{'opponent':'fixed','decks':['rayquaza','lucario'],'seed':seed,'first':first,
                    'side':0,'completed':True,'winner':0 if win else 1} for seed in (954000,954001) for first in (0,1)]
                return {'incomplete':0,'win_rate':float(win)}
            state=run(plan,directory,evaluate,rows.__getitem__)
        self.assertTrue(state['generations'][0]['decision']['accepted_for_training'])
        self.assertEqual(state['frozen']['trained'],state['generations'][0]['proposal'])
        self.assertIn(state['parent'],state['population'])

    def test_frozen_h_ids_and_i1_ids_retained(self):
        self.assertEqual(version_for('s6-heuristic-2'),'s11h-c2ce41363bbef6d3')
        self.assertEqual(version_for(op.BASE),'s11h-0c28ed62c244fd61')
        self.assertEqual(register(settings(op.BASE,0)),'s11i-9061a8c60200dda5')
        self.assertEqual(register(settings(op.BASE,100)),'s11i-cf138693e6dc5b6e')

    def test_cause_meter_with_shared_engine_bomb_and_prize_events(self):
        from dataclasses import replace
        from poketcgsim.rules.engine import apply_action, legal_actions
        from test_s5 import scenario
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
        from s11_multiplier_metrics import CauseMeter
        from s11_ablation_metrics import TacticalMeter
        match=scenario(('lucario','rayquaza'),
            ({'active':['43761','50912'],'bench':[['45893','46726']]},
             {'active':['50396'],'damage':250,'bench':[['48543']]}))
        state=match._state; board=state.players[0]
        state=state.board(0,replace(board,prizes=board.prizes[:1],deck=board.deck+board.prizes[1:]))
        meter=CauseMeter(0,'lucario',1)
        with patch.object(TacticalMeter,'inspect'):
            action=next(a for a in legal_actions(state) if a.kind=='bomb' and a.target==state.players[1].active.stack[0])
            after,events=apply_action(state,action)
            meter.inspect(state,NS(selected=NS(action=action)),{},after,events)
            self.assertEqual(meter.origins[0],'ability')
            state=after
            for _ in range(8):
                if state.phase=='finished': break
                action=legal_actions(state)[0]
                after,events=apply_action(state,action)
                meter.inspect(state,NS(selected=NS(action=action)),{},after,events)
                state=after
        self.assertEqual(state.winner,0)
        self.assertEqual(meter.caused_prizes['ability'],1)
        self.assertEqual(meter.win_cause,'ability')


if __name__=='__main__': unittest.main()
