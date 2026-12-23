"""Bounded common legal-path Beam; execute one action, then observe/replan."""
from copy import deepcopy
from dataclasses import dataclass, field, asdict, replace
from random import Random
from time import perf_counter
import json

from poketcgsim.agents.ablation.policy import choose as auxiliary_choose, load as auxiliary_load
from poketcgsim.agents.policy import Decision
from poketcgsim.agents.search.core import Budget, Exhausted, Entry, observe, initial_knowledge, information_key
from poketcgsim.agents.sampling import supported_phase
from .goals import generate, achieved, progress, NAMES
from .evaluation import utility
from .execution import reconsider, first_action
from poketcgsim.rules.engine import legal_actions
from .adapter import public_flags


@dataclass(frozen=True)
class PlannerDecision(Decision):
    planner: dict = field(default_factory=dict,compare=False)

    def __post_init__(self): object.__setattr__(self,'planner',json.loads(json.dumps(self.planner,ensure_ascii=False)))
    def document(self): return {**super().document(),'planner':deepcopy(self.planner)}


def from_document(doc):
    from poketcgsim.agents.tactical.policy import from_document as parse
    d=parse(doc)
    if not isinstance(doc.get('planner'),dict): raise ValueError('Missing planner report')
    return PlannerDecision(d.selected_index,d.candidates,doc['planner'])


def uncertain(obs,action,events):
    if any(e.kind in ('coin','shuffle') for e in events): return True
    drawn=sum(len(e.cards) for e in events if e.kind=='draw' and e.actor==obs['player'])
    if drawn>len(obs.get('known_top',())): return True
    return action.kind in ('prize','bomb_prize')


def choose(root,deck,seed,config):
    config.validate(); clock=perf_counter(); saved=root.get('_planner_replay')
    if saved is not None:
        count=saved.get('nodes')
        if type(count) is not int or not 0<=count<=config.steps: raise ValueError('Invalid replay node budget')
        config=replace(config,milliseconds=0,steps=max(1,count))
    aux=auxiliary_load(config.evaluator)
    fallback=auxiliary_choose(root,deck,'deck',seed,aux)
    previous=root.get('_planner_previous') or {}
    goals=generate(root,deck)
    previous_key=previous.get('goal',{}).get('key') if previous.get('goal') else None
    retained_key,reason=reconsider(root,goals)
    retained=retained_key is not None
    report={'goal':None,'goals':[g.document() for g in goals],'plan':[], 'conditional':False,
        'fallback':True,'failure':None,'nodes':0,'seconds':0,'goal_changed':False,
        'plan_changed':False,'change_reason':'new observation; no retained goal',
        'achieved_before':bool(root.get('_planner_previous_achieved')),'goal_achieved_in_model':False,'executor':'first legal action only','deck':deck}
    report['change_reason']=reason
    budget=Budget(config); budget.started=clock
    def finish(index,reason):
        report.update(nodes=budget.transitions,seconds=perf_counter()-clock,failure=reason)
        if saved is not None and saved.get('failure')=='time_safety':
            report.update(goal=None,plan=[],conditional=False,fallback=True,failure='time_safety',stop='time')
            return PlannerDecision(fallback.selected_index,fallback.candidates,report)
        if reason=='time_safety': report['stop']='time'
        return PlannerDecision(index,fallback.candidates,report)
    if saved is not None and saved['nodes']==0 and saved.get('failure')=='time_safety':
        return finish(fallback.selected_index,'time_safety')
    if not supported_phase(root['phase']) or root['phase'].startswith('setup') or len(root['actions'])<=1:
        return finish(fallback.selected_index,'forced_or_setup_or_blind_prize')
    if '_search_sample' not in root: return finish(fallback.selected_index,'sampler_unavailable')
    # Safety guards use the *unchanged* auxiliary evaluator. Unsafe sacrifices
    # are excluded at every node, not merely penalized in the final path.
    def eligible(decision):
        wins=[c for c in decision.candidates if any(f.code=='win' and f.value>=500 for f in c.factors)]
        safe=[c for c in decision.candidates if not any(f.code=='risk' and f.value<=-500 for f in c.factors)]
        return wins or safe or list(decision.candidates)
    initial=initial_knowledge(root); actor=root['player']; rng=Random(f'j1:{seed}:{actor}:{root["step"]}')
    best=None; candidates=[]; seen=set()
    try:
        particles=tuple((root['_search_sample'](rng.getrandbits(64)),()) for _ in range(config.samples))
        beam=[(0,(),particles,(),None)]
        for depth in range(config.depth):
            expanded=[]
            for _,path,particles,prior_events,attacker in beam:
                budget.check()
                observations=[observe(s,entries,actor,initial) for s,entries in particles]
                if len({information_key(o) for o in observations})!=1: continue
                obs=observations[0]
                decision=auxiliary_choose(obs,deck,'deck',seed,aux)
                ranked=sorted(eligible(decision),key=lambda c:-c.score)
                # Retain normal ordering plus diverse legal prerequisite kinds.
                chosen=ranked[:max(1,config.width//2)]
                kinds=set(c.action.kind for c in chosen)
                for c in ranked:
                    if c.action.kind not in kinds:
                        chosen.append(c); kinds.add(c.action.kind)
                    if len(chosen)>=config.width: break
                for c in chosen:
                    action=c.action
                    if any(action not in o['actions'] for o in observations): continue
                    successors=[]; boundary=False; all_events=[]
                    new_attacker=(obs['players'][actor]['active'].stack[0] if action.kind in ('attack','copy_attack') and obs['players'][actor]['active'] else attacker)
                    for state,entries in particles:
                        next_state,events=budget.apply(state,action)
                        successors.append((next_state,entries+(Entry(next_state,action,events),)))
                        all_events.append(events)
                        boundary|=uncertain(obs,action,events)
                    sequence=path+(action,); leaves=[]; ended=False
                    public_resolution=not boundary and all(s.phase in ('prize','bomb_prize') for s,_ in successors)
                    if public_resolution:
                        # Prize identities are never used. Resolve only forced
                        # public counts, then stop; no post-prize hand planning.
                        suffix=None; resolved=[]; resolved_events=[]
                        for state,entries in successors:
                            forced=[]; additions=[]
                            while state.phase in ('prize','bomb_prize'):
                                if len(sequence)+len(forced)>=config.depth: break
                                forced_action=legal_actions(state)[0]
                                state,ev=budget.apply(state,forced_action)
                                forced.append(forced_action); additions.extend(ev)
                                entries=entries+(Entry(state,forced_action,ev),)
                            if suffix is None: suffix=tuple(forced)
                            elif suffix!=tuple(forced): public_resolution=False
                            resolved.append((state,entries)); resolved_events.append(tuple(additions))
                        if public_resolution:
                            sequence+=suffix; successors=resolved
                            all_events=[tuple(a)+b for a,b in zip(all_events,resolved_events)]
                            boundary=True
                    for state,entries in successors:
                        ended|=state.phase=='finished' or state.current!=actor or state.turn!=root['turn']
                        # End-of-turn leaves still use the root actor's view;
                        # the next player's sampled hand must never enter keys.
                        leaf=observe(replace(state,current=actor),entries,actor,initial)
                        leaf['public_locks']=public_flags(state)
                        leaf['_winner']=state.winner if state.phase=='finished' else None
                        leaf['_turn_ended']=state.phase=='finished' or state.turn!=root['turn']
                        leaf['_path_attacker']=new_attacker
                        leaves.append(leaf)
                    boundary|=len({information_key(o) for o in leaves})!=1
                    if not public_resolution:
                        # Equal sampled reveals can coincide by chance. Newly
                        # exposed deck/hand identities still require observing
                        # the real result, even when both particles agree.
                        boundary|=any(set(l['visible_definitions'])-set(obs['visible_definitions']) for l in leaves)
                    events=prior_events+tuple(all_events[0]); leaf=leaves[0]
                    # Never infer a successful hidden draw/coin from particles.
                    allowed=[g for g in goals if not boundary or (public_resolution and g.kind in ('WIN_NOW','TAKE_PRIZES','ATTACK_NOW'))]
                    achieved_goals=[g for g in allowed if all(achieved(g,root,l,deck,events,sequence) for l in leaves)]
                    for goal in achieved_goals:
                        score=utility(goal,root,leaf,deck,events,len(sequence),c.score,retained_key)
                        item=(score,sequence,goal,public_resolution,True,len(path)+1 if public_resolution else None)
                        candidates.append(item)
                        if best is None or score>best[0]: best=item
                    if any(g.kind=='WIN_NOW' for g in achieved_goals):
                        report['stop']='public_invariant_win'; break
                    if boundary:
                        # Acquisition is conditional; no future sampled card is
                        # exposed in the plan or used to certify a win/attack.
                        goal=next(g for g in goals if g.kind=='IMPROVE_HAND')
                        if action.kind in ('attack','copy_attack') and not public_resolution:
                            goal=next((g for g in goals if g.kind=='ATTACK_NOW' and g.target==new_attacker),goal)
                        if action.kind in ('judge','unfair_stamp','red_card') and root['players'][1-actor]['hand_count']>4:
                            goal=next(g for g in goals if g.kind=='DISRUPT_OPPONENT')
                        score=utility(goal,root,obs,deck,(),len(sequence),c.score,retained_key)
                        item=(score,sequence,goal,True,False,len(sequence)-1)
                        if best is None or score>best[0]: best=item
                        continue
                    if ended: continue
                    key=information_key({k:v for k,v in leaf.items() if k not in ('step','_path_attacker')})
                    if key in seen: continue
                    seen.add(key)
                    maximum=max((g.value*.1+12*progress(g,root,leaf,deck)+(18 if retained and g.key==previous_key else 0)) for g in goals if g.kind!='WIN_NOW')
                    expanded.append((maximum+.02*c.score-len(sequence),sequence,tuple(successors),events,new_attacker))
                if report.get('stop'): break
            if report.get('stop') or not expanded: break
            beam=sorted(expanded,key=lambda x:-x[0])[:config.width]
    except Exhausted:
        if budget.stop=='time': return finish(fallback.selected_index,'time_safety')
        report['stop']='node_bound'
    except ValueError:
        return finish(fallback.selected_index,'sampling_or_legal_reconstruction_failed')
    if best is None: return finish(fallback.selected_index,'no_achievable_route_within_budget')
    _,sequence,goal,conditional,complete,boundary_index=best
    try: action=first_action(sequence,root)
    except ValueError: return finish(fallback.selected_index,'first_action_no_longer_legal')
    previous_plan=previous.get('plan',[])
    serialized=json.loads(json.dumps([asdict(a) for a in sequence]))
    required=sorted({c for a in sequence for c in ((a.card,) if a.card else ())+a.payment if c in root['visible_definitions']})
    feasibility=('public forced counts verified; prize identities unused' if conditional and complete else
        'conditional; continuation requires a fresh observation' if conditional else 'shared-engine legal route verified')
    report.update(goal={**goal.document(),'key':goal.key,'name':NAMES[goal.kind],
        'expected_actions':len(sequence),'resources':required,'feasibility':feasibility},
        route_value=best[0],auxiliary_action_score=fallback.candidates[next(i for i,c in enumerate(fallback.candidates) if c.action==action)].score,
        plan=serialized,conditional=conditional,fallback=False,
        conditional_from_action=boundary_index,
        goal_changed=bool(previous_key and previous_key!=goal.key),
        plan_changed=bool(previous_plan and previous_plan[1:]!=serialized),
        goal_achieved_in_model=complete,model_action_count=len(sequence),
        selected_action=asdict(action),missing=goal.prerequisites,
        progress='conditional observation boundary' if conditional else 'legal route verified in reconstructed information set')
    if previous_key and previous_key!=goal.key:
        report['change_reason']+='; selected alternative feasible goal'
    return finish(next(i for i,c in enumerate(fallback.candidates) if c.action==action),None)
