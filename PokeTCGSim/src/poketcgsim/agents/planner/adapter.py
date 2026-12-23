"""Trusted boundary: S7 reconstructs hidden zones; policy never receives live state."""
from dataclasses import dataclass
from copy import deepcopy
from dataclasses import replace, fields

from poketcgsim.agents.search.adapter import observe_search


@dataclass(frozen=True)
class PlannerEntry:
    state: object
    action: object
    events: tuple
    decision: object = None


def public_flags(state):
    return tuple({'goods_lock_turn':b.goods_lock_turn} for b in state.players)


def observe_planner(state,actor,entries):
    obs=observe_search(state,actor,entries)
    obs['public_locks']=public_flags(state)
    # Own previous intention only. Never pass entries/full live states to policy.
    for index in range(len(entries)-1,-1,-1):
        e=entries[index]
        if e.action and e.action.actor==actor and getattr(e,'decision',None) is not None and hasattr(e.decision,'planner'):
            if e.state.turn==state.turn:
                obs['_planner_previous']=deepcopy(e.decision.planner)
                previous=e.decision.planner; goal=previous.get('goal')
                if goal:
                    start=index
                    for earlier in range(index-1,-1,-1):
                        candidate=entries[earlier]
                        if candidate.state.turn!=state.turn: break
                        if candidate.action and candidate.action.actor==actor:
                            report=getattr(getattr(candidate,'decision',None),'planner',{})
                            if (report.get('goal') or {}).get('key')!=goal['key']: break
                            start=earlier
                    if start>0:
                        from poketcgsim.agents.observation import agent_observation
                        from .goals import Goal, achieved
                        origin=agent_observation(replace(entries[start-1].state,current=actor),actor,entries[:start])
                        origin['public_locks']=public_flags(entries[start-1].state)
                        public_events=tuple(event for item in entries[start:] for event in item.events)
                        actions=tuple(item.action for item in entries[start:] if item.action)
                        after=dict(obs)
                        for position in range(start,len(entries)):
                            action=entries[position].action
                            if action and action.actor==actor and action.kind in ('attack','copy_attack'):
                                active=entries[position-1].state.players[actor].active
                                after['_path_attacker']=active.stack[0] if active else None
                        specification=Goal(**{f.name:goal[f.name] for f in fields(Goal)})
                        obs['_planner_previous_achieved']=bool(achieved(specification,origin,after,previous['deck'],public_events,actions))
            break
    return obs
