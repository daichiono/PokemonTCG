from copy import deepcopy
from poketcgsim.agents.search.adapter import observe_search
from poketcgsim.agents.planner.adapter import public_flags

def observe_selective(state,actor,entries):
    obs=observe_search(state,actor,entries);obs['public_locks']=public_flags(state)
    for item in reversed(entries):
        if item.action and item.action.actor==actor:
            previous=getattr(getattr(item,'decision',None),'selective',None)
            if previous is not None and item.state.turn==state.turn:obs['_selective_previous']=deepcopy(previous)
            break
    return obs
