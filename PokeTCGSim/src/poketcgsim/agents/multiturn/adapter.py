from copy import deepcopy
from poketcgsim.agents.selective.adapter import observe_selective

def observe_multiturn(state,actor,entries):
    obs=observe_selective(state,actor,entries)
    for item in reversed(entries):
        if item.action and item.action.actor==actor:
            previous=getattr(getattr(item,'decision',None),'multiturn',None)
            if previous is not None:obs['_multiturn_previous']=deepcopy(previous)
            break
    return obs
