"""Common legal Beam, sharing J1 information boundaries and S10 budgets."""
from dataclasses import dataclass,replace
from random import Random
from poketcgsim.agents.search.core import Entry,observe,initial_knowledge,information_key
from poketcgsim.agents.planner.policy import uncertain
from poketcgsim.agents.planner.adapter import public_flags
from poketcgsim.agents.ablation.policy import choose,load
from poketcgsim.rules.engine import legal_actions
from .comparator import outcome,rank

@dataclass
class Route:
    path: tuple
    particles: tuple
    events: tuple
    boundary: str|None=None

def search(root,deck,seed,config,budget,baseline,completed):
    actor=root['player'];initial=initial_knowledge(root);aux=load(config.evaluator)
    rng=Random(f'j1b:{seed}:{actor}:{root["step"]}')
    samples=tuple((root['_search_sample'](rng.getrandbits(64)),()) for _ in range(config.samples))
    budget.check()
    root_route=Route((),samples,tuple(() for _ in samples))
    def views(route):
        result=[]
        for state,entries in route.particles:
            o=observe(replace(state,current=actor),entries,actor,initial);o['public_locks']=public_flags(state);result.append(o)
        return result
    def advance(route,action):
        before=views(route);parts=[];events=[];unknown=False
        for (state,entries),prior,o in zip(route.particles,route.events,before):
            if action not in legal_actions(state):return None
            after,ev=budget.apply(state,action)
            parts.append((after,entries+(Entry(after,action,ev),)));events.append(prior+ev)
            unknown|=uncertain(o,action,ev)
        result=Route(route.path+(action,),tuple(parts),tuple(events))
        after_views=views(result)
        unknown|=any(set(a['visible_definitions'])-set(b['visible_definitions']) for a,b in zip(after_views,before))
        unknown|=len({information_key(o) for o in after_views})!=1
        # Only invariant public prize counts can be resolved. No card obtained
        # from a blind prize is ever used by a continuation policy.
        if all(s.phase in ('prize','bomb_prize') for s,_ in result.particles) and not unknown:
            for _ in range(config.depth-len(result.path)):
                if not all(s.phase in ('prize','bomb_prize') for s,_ in result.particles):break
                actions=[legal_actions(s)[0] for s,_ in result.particles]
                if len(set(actions))!=1:return None
                parts=[];events=[]
                for (state,entries),prior in zip(result.particles,result.events):
                    after,ev=budget.apply(state,actions[0]);parts.append((after,entries+(Entry(after,actions[0],ev),)));events.append(prior+ev)
                result=Route(result.path+(actions[0],),tuple(parts),tuple(events))
            result.boundary='public_prize_boundary'
        elif unknown:result.boundary='unknown_information'
        if any(s.current!=actor and s.turn==root['turn'] and s.phase!='finished' for s,_ in result.particles):result.boundary='opponent_choice'
        return result
    def endpoint(route):
        if route.boundary in ('unknown_information','opponent_choice'):return None
        states=[s for s,_ in route.particles]
        if not all(s.phase=='finished' or s.turn!=root['turn'] for s in states):return None
        results=[outcome(root,o,deck,ev,route.path,s.phase=='finished',s.winner) for (s,_),o,ev in zip(route.particles,views(route),route.events)]
        return {'path':route.path,'results':results,'endpoint':'turn_end_or_terminal'}
    # B baseline is rolled with identical starting particles, information stops,
    # endpoint rule and horizon. Its transitions consume the SAME global cap.
    base=advance(root_route,baseline.selected.action)
    while base and len(base.path)<config.depth and not base.boundary and endpoint(base) is None:
        obs=views(base)
        if len({information_key(o) for o in obs})!=1:break
        action=choose(obs[0],deck,'deck',seed,aux).selected.action;base=advance(base,action)
    baseline_endpoint=endpoint(base) if base else None
    beam=[root_route];seen=set();endpoints=[];rejected=0
    diagnostics={'uncertain_routes':0,'unknown_boundary_routes':0,'opponent_choice_routes':0,
        'baseline_incomparable':baseline_endpoint is None,
        'baseline_stop':base.boundary if base and base.boundary else ('horizon' if baseline_endpoint is None else 'complete')}
    completed.update(baseline=baseline_endpoint,alternatives=endpoints,diagnostics=diagnostics)
    for _ in range(config.depth):
        expanded=[]
        for route in beam:
            budget.check();obs=views(route)
            if len({information_key(o) for o in obs})!=1:continue
            d=choose(obs[0],deck,'deck',seed,aux)
            safe=[c for c in d.candidates if not any(f.code=='risk' and f.value<=-500 for f in c.factors)] or list(d.candidates)
            ranked=sorted(safe,key=lambda c:-c.score);chosen=ranked[:max(1,config.width//2)];kinds={c.action.kind for c in chosen}
            for c in ranked:
                if c.action.kind not in kinds:chosen.append(c);kinds.add(c.action.kind)
                if len(chosen)>=config.width:break
            for c in chosen:
                if not route.path and c.action==baseline.selected.action:continue
                after=advance(route,c.action)
                if after is None:continue
                end=endpoint(after)
                if end:
                    endpoints.append(end)
                    if all(x['win'] for x in end['results']):return baseline_endpoint,endpoints,diagnostics
                    continue
                if after.boundary:
                    rejected+=1;diagnostics['uncertain_routes']=rejected
                    key='opponent_choice_routes' if after.boundary=='opponent_choice' else 'unknown_boundary_routes'
                    diagnostics[key]+=1;continue
                if len(after.path)>=config.depth:continue
                leaf=views(after)[0];key=information_key({k:v for k,v in leaf.items() if k!='step'})
                if key in seen:continue
                seen.add(key)
                # Beam progress uses actual resource state, not cheap goal
                # completion or the score of the last action alone.
                value=outcome(root,leaf,deck,after.events[0],after.path,False,None)
                expanded.append((rank(value),after))
        if not expanded:break
        beam=[r for _,r in sorted(expanded,key=lambda x:x[0],reverse=True)[:config.width]]
    return baseline_endpoint,endpoints,diagnostics
