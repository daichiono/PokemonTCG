"""Common legal Beam, sharing J1 information boundaries and S10 budgets."""
from dataclasses import dataclass,replace
from random import Random
from poketcgsim.agents.search.core import Entry,observe,initial_knowledge,information_key
from poketcgsim.agents.planner.policy import uncertain
from poketcgsim.agents.planner.adapter import public_flags
from poketcgsim.agents.ablation.policy import choose,load
from poketcgsim.rules.engine import legal_actions
from poketcgsim.agents.selective.comparator import outcome,rank
from .plans import candidates as guided_candidates,progress as deck_progress
from dataclasses import asdict
import json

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
            o=observe(replace(state,current=actor),entries,actor,initial);o['public_locks']=public_flags(state)
            own=o['players'][actor]
            future_hand=set(own['hand'])-set(root['visible_definitions'])
            if future_hand:
                # A blind prize may already have been resolved in the model.
                # Its card identity must never influence continuation policy,
                # candidate legality, resource value, or a winning certificate.
                players=list(o['players']);players[actor]={**own,'hand':tuple(c for c in own['hand'] if c not in future_hand)}
                o['players']=tuple(players)
                o['visible_definitions']={c:d for c,d in o['visible_definitions'].items() if c not in future_hand}
                o['actions']=tuple(a for a in o['actions'] if not future_hand.intersection((a.card,a.target,*a.payment)))
            result.append(o)
        return result
    def advance(route,action):
        before=views(route);parts=[];events=[];unknown=False
        for (state,entries),prior,o in zip(route.particles,route.events,before):
            if action not in legal_actions(state):return None
            after,ev=budget.apply(state,action)
            parts.append((after,entries+(Entry(after,action,ev),)));events.append(prior+ev)
            boundary=uncertain(o,action,ev)
            # Transforming an already-legally-visible choice shuffles only the
            # unseen order. No drawn/revealed/random outcome is used below.
            if action.kind=='mighty_choice' and action.card in o['visible_definitions'] and not any(e.kind in ('coin','draw') for e in ev):boundary=False
            unknown|=boundary
        result=Route(route.path+(action,),tuple(parts),tuple(events))
        after_views=views(result)
        unknown|=any((set(a['visible_definitions'])-set(b['visible_definitions']))-set(root['visible_definitions']) for a,b in zip(after_views,before))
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
    diagnostics['baseline_partial']={'path':[asdict(a) for a in base.path] if base else [],'stop':diagnostics['baseline_stop']}
    diagnostics['conditional_prefixes']=[]
    completed.update(baseline=baseline_endpoint,alternatives=endpoints,diagnostics=diagnostics)
    for _ in range(config.depth):
        expanded=[]
        for route in beam:
            budget.check();obs=views(route)
            if len({information_key(o) for o in obs})!=1:continue
            d=choose(obs[0],deck,'deck',seed,aux)
            chosen=guided_candidates(obs[0],deck,d,config.width)
            if any(entry.action and entry.action.kind=='mighty_choice' for _,entries in route.particles for entry in entries):
                # Until the real player observes the shuffle, use only known
                # field/hand operations. Any subsequent reveal/draw still stops.
                field_kinds={'attach','evolve','rare_candy','retreat','switch','surfing_beach','attach_tool','attack','bomb','adrena_brain','phantom_counters','jet_bench','end_turn','golden_flame','energy_switch'}
                chosen=[c for c in chosen if c.action.kind in field_kinds]
            for c in chosen:
                after=advance(route,c.action)
                if after is None:continue
                end=endpoint(after)
                if end:
                    endpoints.append(end)
                    if all(x['win'] for x in end['results']):return baseline_endpoint,endpoints,diagnostics
                    continue
                public_continuation=(after.boundary=='public_prize_boundary' and all(s.phase=='main' and s.current==actor and s.turn==root['turn'] for s,_ in after.particles))
                if after.boundary and not public_continuation:
                    rejected+=1;diagnostics['uncertain_routes']=rejected
                    key='opponent_choice_routes' if after.boundary=='opponent_choice' else 'unknown_boundary_routes'
                    diagnostics[key]+=1
                    if len(diagnostics['conditional_prefixes'])<2:
                        diagnostics['conditional_prefixes'].append({'path':[asdict(a) for a in after.path],'stop':after.boundary,'certified':False})
                    continue
                if len(after.path)>=config.depth:continue
                leaf=views(after)[0];key=information_key({k:v for k,v in leaf.items() if k!='step'})
                if key in seen:continue
                seen.add(key)
                # Beam progress uses actual resource state, not cheap goal
                # completion or the score of the last action alone.
                value=outcome(root,leaf,deck,after.events[0],after.path,False,None)
                expanded.append(((rank(value)[:4],deck_progress(leaf,deck),rank(value)[4:]),after))
        if not expanded:break
        beam=[r for _,r in sorted(expanded,key=lambda x:x[0],reverse=True)[:config.width]]
    return baseline_endpoint,endpoints,diagnostics
