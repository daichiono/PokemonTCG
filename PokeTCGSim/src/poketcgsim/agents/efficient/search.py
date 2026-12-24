"""Common legal Beam, sharing J1 information boundaries and S10 budgets."""
from dataclasses import dataclass,replace
from random import Random
from poketcgsim.agents.search.core import Entry,observe,initial_knowledge,information_key
from poketcgsim.agents.planner.policy import uncertain
from poketcgsim.agents.planner.adapter import public_flags
from poketcgsim.agents.ablation.policy import choose,load
from poketcgsim.rules.engine import legal_actions
from poketcgsim.agents.selective.comparator import outcome,rank

PREFILTER=frozenset(('lillie','judge','unfair_stamp'))

@dataclass
class Route:
    path: tuple
    particles: tuple
    events: tuple
    boundary: str|None=None
    cached_views: object=None
    cached_keys: object=None
    endpoint_checked: bool=False
    cached_endpoint: object=None

def search(root,deck,seed,config,budget,baseline,completed):
    actor=root['player'];initial=initial_knowledge(root);aux=load(config.evaluator)
    rng=Random(f'j1b:{seed}:{actor}:{root["step"]}')
    samples=tuple((root['_search_sample'](rng.getrandbits(64)),()) for _ in range(config.samples))
    budget.check()
    root_route=Route((),samples,tuple(() for _ in samples))
    counters={'views_built':0,'view_cache_hits':0,'key_cache_hits':0,'end_cache_hits':0,
        'baseline_certified_early':False,'alternative_launched':False,'boundary_prefiltered':0}
    def views(route):
        if config.cache_views and route.cached_views is not None:
            counters['view_cache_hits']+=1;return route.cached_views
        result=[]
        for state,entries in route.particles:
            o=observe(replace(state,current=actor),entries,actor,initial);o['public_locks']=public_flags(state);result.append(o)
            counters['views_built']+=1
        if config.cache_views:route.cached_views=result
        return result
    def uniform(route):
        if config.cache_views and route.cached_keys is not None:
            counters['key_cache_hits']+=1;return route.cached_keys
        same=len({information_key(o) for o in views(route)})==1
        if config.cache_views:route.cached_keys=same
        return same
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
        unknown|=not uniform(result)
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
        if config.cache_views and route.endpoint_checked:
            counters['end_cache_hits']+=1;return route.cached_endpoint
        result=compute_endpoint(route)
        if config.cache_views:route.endpoint_checked=True;route.cached_endpoint=result
        return result
    def compute_endpoint(route):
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
        if not uniform(base):break
        action=choose(obs[0],deck,'deck',seed,aux).selected.action;base=advance(base,action)
    baseline_endpoint=endpoint(base) if base else None
    beam=[root_route];seen=set();endpoints=[];rejected=0
    diagnostics={'uncertain_routes':0,'unknown_boundary_routes':0,'opponent_choice_routes':0,
        'baseline_incomparable':baseline_endpoint is None,
        'baseline_stop':base.boundary if base and base.boundary else ('horizon' if baseline_endpoint is None else 'complete'),
        'efficiency':counters}
    completed.update(baseline=baseline_endpoint,alternatives=endpoints,diagnostics=diagnostics)
    if config.early_certified and baseline_endpoint and all(r['win'] for r in baseline_endpoint['results']):
        counters['baseline_certified_early']=True
        return baseline_endpoint,endpoints,diagnostics
    counters['alternative_launched']=True
    for _ in range(config.depth):
        expanded=[]
        for route in beam:
            budget.check();obs=views(route)
            if not uniform(route):continue
            d=choose(obs[0],deck,'deck',seed,aux)
            safe=[c for c in d.candidates if not any(f.code=='risk' and f.value<=-500 for f in c.factors)] or list(d.candidates)
            ranked=sorted(safe,key=lambda c:-c.score);chosen=ranked[:max(1,config.width//2)];kinds={c.action.kind for c in chosen}
            for c in ranked:
                if c.action.kind not in kinds:chosen.append(c);kinds.add(c.action.kind)
                if len(chosen)>=config.width:break
            for c in chosen:
                if not route.path and c.action==baseline.selected.action:continue
                if config.boundary_prefilter and c.action.kind in PREFILTER:
                    # These effects only change hands/decks and always shuffle.
                    # D1 would reject them at the same unknown boundary. Retain
                    # execution if an already-lethal public board could resolve.
                    safe_field=all(o['max_hp'][p.stack[0]]>p.damage for o in obs for b in o['players'] for p in ((b['active'],) if b['active'] else ())+b['bench'])
                    if safe_field:
                        rejected+=1;diagnostics['uncertain_routes']=rejected;diagnostics['unknown_boundary_routes']+=1;counters['boundary_prefiltered']+=1
                        continue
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
