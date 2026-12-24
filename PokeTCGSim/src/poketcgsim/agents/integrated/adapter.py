from copy import deepcopy
from poketcgsim.agents.efficient.adapter import observe_efficient

def observe_integrated(state,actor,entries):
    obs=observe_efficient(state,actor,entries)
    for item in reversed(entries):
        if item.action and item.action.actor==actor:
            previous=getattr(getattr(item,'decision',None),'integration',None)
            if previous is not None:obs['_integration_previous']=deepcopy(previous)
            break
    return obs
