"""Read J1 aggregates and reproduce only two saved games; no strength seeds."""
import json,sqlite3
from pathlib import Path
from dataclasses import asdict
from s11_planner_study import ROOT,BENCH,DECKS,snapshot,read
from poketcgsim.simulation.headless import PreparedDecks,run_headless
from poketcgsim.agents.ablation.policy import choose,load
from poketcgsim.agents.policy import Heuristic
from poketcgsim.agents.tactical.projection import project,active_route
from poketcgsim.agents.optimize import write_json

def main():
    original=read(BENCH/'S11_TACTICAL_PLANNER_RESULTS.json'); reports=[]; examples=[]
    path=ROOT/'data/batch_runs/s11-j1-planner/comparison/BC-p0.ptcgbatch.sqlite3'
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
        rows=[json.loads(r[0]) for r in db.execute('select report from results order by id')]
    selected=[next(r for r in rows if r['winner']==winner) for winner in (0,1)]
    aux=load('s11i-2a1e18957f71dfaf'); prepared=PreparedDecks(snapshot(),DECKS)
    for saved in selected:
        counts={}; local=[]
        def inspect(before,d,obs,after,events):
            if not hasattr(d,'planner'): return
            deck=saved['decks'][before.current]; base=choose(obs,deck,'deck',saved['ai_seed'],aux)
            p=d.planner; goal=(p.get('goal') or {}).get('kind'); categories=[]
            e=Heuristic(obs,deck,'deck'); projected=project(e,d.selected.action)
            if goal=='IMPROVE_HAND': categories.append('goal_value')
            if any(a.kind in ('attack','copy_attack') for a in obs['actions']) and d.selected.action.kind not in ('attack','copy_attack'):
                categories.append('goal_switch_from_legal_attack')
            if active_route(e) and not active_route(projected): categories.append('preparation_loss_projection')
            if d.selected.action.kind in ('retreat','switch'): categories.append('position_cost')
            if goal=='DEVELOP_ATTACKER': categories.append('partial_achievement')
            if p.get('failure')=='time_safety' or p.get('stop')=='node_bound': categories.append('search_cutoff')
            if p.get('conditional'): categories.append('uncertainty')
            if goal=='WIN_NOW' and d.selected.action!=base.selected.action: categories.append('C_potential_benefit')
            for category in categories:
                counts[category]=counts.get(category,0)+1
                if any(x['category']==category for x in local): continue
                own=obs['players'][before.current]
                local.append({'category':category,'step':before.step,'turn':before.turn,'deck':deck,
                    'same_observation':True,'B':asdict(base.selected.action),'C':asdict(d.selected.action),
                    'goal':goal,'route':p.get('plan',[]),'route_value':p.get('route_value'),
                    'terminal_auxiliary_action_score':p.get('auxiliary_action_score'),
                    'conditional':p.get('conditional'),'stop':p.get('failure') or p.get('stop'),
                    'own_hand':[obs['visible_definitions'][c].id for c in own['hand']],
                    'own_active':obs['visible_definitions'][own['active'].stack[-1]].id if own['active'] else None,
                    'public_opp_active':obs['visible_definitions'][obs['players'][1-before.current]['active'].stack[-1]].id if obs['players'][1-before.current]['active'] else None,
                    'B_C_differ':base.selected.action!=d.selected.action,
                    'interpretation':'observed policy mechanism/proxy; no paired counterfactual game outcome inferred'})
        result=run_headless(prepared,tuple(saved['decks']),tuple(saved['versions']),saved['seed'],saved['first'],ai_seed=saved['ai_seed'],on_decision=inspect)
        reports.append({'seed':saved['seed'],'first':saved['first'],'decks':saved['decks'],
            'original_C_won':saved['winner']==1,'reproduced_C_won':result['winner']==1,
            'exact_state_hash_match':result['state_hash']==saved['state_hash'],'counts':counts})
        examples+=local
    write_json(BENCH/'s11-j1b-diagnosis.json',{'schema':'s11-j1b-diagnosis-1','before_implementation':True,
        'original_source_commit':'6cfd649d6eae24de4615f867fffa3ef9e0956d4d','reused_games':reports,
        'new_strength_games':0,'examples':examples,
        'limitations':['J1 DB retains aggregate diagnostics, not every decision. Two old trajectories reconstructed with original C and its wallclock limit; exact hash match reported explicitly.',
        'Mechanisms are confirmed in code and observed decisions. Winning/losing counterfactual benefit remains unconfirmed; sampled unknowns are not ground truth.',
        'No C advantage example is manufactured when absent from these two games. Synthetic WIN cases are separate.'],
        'aggregate_common_A':original['phases']['comparison']['common_A_tactical']})
    print(json.dumps(reports));print('examples',len(examples))

if __name__=='__main__':main()
