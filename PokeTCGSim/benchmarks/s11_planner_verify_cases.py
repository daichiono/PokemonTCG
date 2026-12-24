"""Execute saved planned actions on actual controlled fixtures, no new seeds."""
from dataclasses import fields,replace
from hashlib import sha256
from pathlib import Path
from copy import deepcopy

from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.planner.adapter import public_flags
from poketcgsim.agents.planner.goals import Goal,achieved
from poketcgsim.agents.planner.goals import generate,NAMES
from poketcgsim.agents.planner.adapter import observe_planner,PlannerEntry
from poketcgsim.agents.planner.policy import choose,PlannerDecision
from poketcgsim.agents.planner.config import load
from poketcgsim.agents.optimize import write_json
from poketcgsim.domain.game import Action
from poketcgsim.rules.engine import apply_action,legal_actions
from s11_planner_cases import fixtures
from s11_planner_study import BENCH,PLAN,read


def main():
    saved=read(BENCH/'s11-j1-cases.json'); data={r['label']:r for r in saved['cases']}; outputs=[]
    for label,deck,state,meaning in fixtures():
        root=agent_observation(state,state.current); root['public_locks']=public_flags(state)
        actor=state.current; row=data[label]['steps'][0]; report=row['decision']; events=[]; actions=[]; attacker=None
        for raw in report['plan']:
            action=Action(raw['actor'],raw['kind'],raw['target'],raw['card'],tuple(raw['payment']))
            if action not in legal_actions(state): raise ValueError('Saved plan illegal on actual fixture: '+label)
            if action.actor==actor and action.kind in ('attack','copy_attack'):
                attacker=state.players[actor].active.stack[0]
            state,ev=apply_action(state,action); events.extend(ev); actions.append(action)
        actual=None
        if report.get('goal'):
            g=report['goal']; goal=Goal(**{f.name:g[f.name] for f in fields(Goal)})
            leaf=agent_observation(replace(state,current=actor),actor)
            leaf.update(public_locks=public_flags(state),_winner=state.winner if state.phase=='finished' else None,
                _turn_ended=state.phase=='finished' or state.turn!=root['turn'],_path_attacker=attacker)
            actual=bool(achieved(goal,root,leaf,deck,tuple(events),tuple(actions)))
            if g['kind']=='WIN_NOW' and (state.phase!='finished' or state.winner!=actor):
                raise ValueError('Claimed win did not occur on actual fixture: '+label)
        outputs.append({'label':label,'legal_actions':len(actions),'goal':(report.get('goal') or {}).get('kind'),
            'conditional':report['conditional'],'actual_goal_predicate':actual,'actual_phase':state.phase,
            'actual_winner':state.winner if state.phase=='finished' else None,'fallback_no_plan':report['fallback']})
    # Exercise an invalidated hypothesis through an actual legal reveal. The
    # prior goal is deliberately injected, not misreported as C's own choice.
    cfg=load(read(PLAN)['versions']['C'])
    _,deck,state,_=next(x for x in fixtures() if x[0]=='unknown-draw')
    origin=observe_planner(state,state.current,()); original=choose(origin,deck,1000042,cfg)
    hypothesis=next(g for g in generate(origin,deck) if g.kind=='ATTACK_NOW')
    injected=deepcopy(original.planner)
    injected.update(goal={**hypothesis.document(),'key':hypothesis.key,'name':NAMES[hypothesis.kind]},
        conditional=True,conditional_from_action=0,goal_achieved_in_model=False)
    prior=PlannerDecision(original.selected_index,original.candidates,injected)
    after,events=apply_action(state,prior.selected.action)
    observed=observe_planner(after,after.current,(PlannerEntry(state,None,()),PlannerEntry(after,prior.selected.action,events,prior)))
    following=choose(observed,deck,1000042,cfg)
    if not following.planner['goal_changed']: raise ValueError('Injected conditional goal was not reconsidered')
    probe={'prior_goal_injected':True,'prior_goal':'ATTACK_NOW','legal_effect':prior.selected.action.kind,
        'phase_before':state.phase,'phase_after':after.phase,
        'newly_observed_definitions':[d.id for card,d in observed['visible_definitions'].items() if card not in origin['visible_definitions']],
        'new_goal':(following.planner.get('goal') or {}).get('kind'),'goal_changed':following.planner['goal_changed'],
        'reason':following.planner['change_reason'],
        'scope':'conditional attack hypothesis deliberately supplied to Replanner; actual reveal action and observation; not an autonomous C-selected prior goal'}
    proof={'schema':'s11-j1-case-verification-1','all_saved_routes_legal':True,'new_strength_games':0,
        'cases':outputs,'known_win_routes_verified_on_actual_engine':sum(x['goal']=='WIN_NOW' for x in outputs),
        'replanning_probe':probe,
        'source_sha256':sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope':'controlled actual fixtures; whole saved route checked; not proof of strategic optimality'}
    write_json(BENCH/'s11-j1-case-verification.json',proof)
    print('ACTUAL_CASE_ROUTES_OK',len(outputs),'WIN_ROUTES',proof['known_win_routes_verified_on_actual_engine'])


if __name__=='__main__': main()
