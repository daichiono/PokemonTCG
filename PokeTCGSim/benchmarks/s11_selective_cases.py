"""Synthetic policy cases, separately labelled gate contrasts, old G Step10."""
import json,time
from dataclasses import replace,asdict
from pathlib import Path
from s11_planner_cases import fixtures
from s11_selective_study import ROOT,BENCH,DECKS,snapshot,read
from poketcgsim.agents.selective.adapter import observe_selective
from poketcgsim.agents.selective.policy import choose
from poketcgsim.agents.selective.config import SelectiveConfig
from poketcgsim.agents.selective.comparator import gate
from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.planner.adapter import PlannerEntry
from poketcgsim.simulation.headless import PreparedDecks,run_headless

def main():
    start=time.perf_counter();rows=[];config=SelectiveConfig(mode='tactical',milliseconds=0)
    for label,deck,state,meaning in fixtures():
        obs=observe_selective(state,state.current,());c=replace(config,steps=1) if label=='node-fallback' else config
        if label=='sampler-fallback':obs.pop('_search_sample',None)
        # Tiny-budget/missing-sampler contrast must actually satisfy a trigger.
        if label in ('node-fallback','sampler-fallback'):
            _,deck,state,_=next(x for x in fixtures() if x[0]=='evolve-attach-win')
            obs=observe_selective(state,state.current,())
            if label=='sampler-fallback':obs.pop('_search_sample')
        d=choose(obs,deck,101,c)
        own=obs['players'][state.current];enemy=obs['players'][1-state.current]
        rows.append({'label':label,'type':'actual_policy_on_synthetic_fixture','deck':deck,'meaning':meaning,
            'own_active':obs['visible_definitions'][own['active'].stack[-1]].id if own['active'] else None,
            'own_hand':[obs['visible_definitions'][c].id for c in own['hand']],
            'public_opponent_active':obs['visible_definitions'][enemy['active'].stack[-1]].id if enemy['active'] else None,
            'opponent_hand':None,'report':d.selective})
    source=next(s for s in read(BENCH/'s11-g-diagnosis-results.json')['replays'] if s['deck']=='rayquaza')
    saved=read(ROOT/source['private_trace'])['saved_report'];history=[]
    def inspect(before,d,obs,after,events):
        if not history:history.append(PlannerEntry(before,None,()))
        if before.step==10 and before.current==source['side']:
            permitted=observe_selective(before,before.current,tuple(history));permitted['known_top']=obs.get('known_top',())
            result=choose(permitted,'rayquaza',saved['ai_seed'],config)
            rows.append({'label':'G-rayquaza-step10','type':'reused_old_trajectory','deck':'rayquaza','report':result.selective})
        history.append(PlannerEntry(after,d.selected.action,events,d))
    result=run_headless(PreparedDecks(snapshot(),DECKS),tuple(saved['decks']),tuple(saved['versions']),saved['seed'],saved['first'],ai_seed=saved['ai_seed'],on_decision=inspect)
    assert result['state_hash']==source['state_hash']
    # Gate contracts are explicit synthetic feature contrasts, not claims of a
    # naturally occurring B mistake or an observed strength improvement.
    baseline=next(x for x in rows if x['label']=='evolve-attach-win')['report']['baseline_route']['results'][0]
    b={**baseline,'win':False,'loss':False,'attacked':False}
    for label,base,alt,mode in [
        ('gate-certified-win',b,{**b,'win':True},'strict'),
        ('gate-immediate-loss-avoidance',{**b,'loss':True},b,'strict'),
        ('gate-excess-resource-rejected',b,{**b,'attacked':True,'energy_delta':b['energy_delta']-3},'tactical'),
        ('gate-clear-attack',b,{**b,'attacked':True},'tactical')]:
        rows.append({'label':label,'type':'injected_comparator_feature_contrast','B_result':base,'alternative_result':alt,
            'decision':gate(base,alt,mode),'meaning':'Gate unit contrast only. Not a real B error, no counterfactual win-rate claim.'})
    obs=observe_selective(next(x for x in fixtures() if x[0]=='evolve-attach-win')[2],0,())
    obs['_selective_previous']={'overridden':True,'alternative_route':{'path':[{}, {'actor':0,'kind':'nonexistent'}]}}
    d=choose(obs,'lucario',101,replace(config,mode='disabled'))
    rows.append({'label':'expired-plan-return','type':'injected_previous_intention','report':d.selective,'meaning':'Invalid old intent is never forced; B executes.'})
    write_json(BENCH/'s11-j1b-cases.json',{'schema':'s11-j1b-cases-1','cases':rows,'G_hash_matches':True,
        'new_strength_games':0,'extra_functional_seconds':time.perf_counter()-start,
        'limitations':['Four comparator contrasts and one prior-intention injection are not naturally selected overrides. Actual shadow/independent examples reported separately.']})
    print('cases',len(rows),'old G hash verified')

if __name__=='__main__':main()
