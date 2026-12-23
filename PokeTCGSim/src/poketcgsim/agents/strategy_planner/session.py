"""Private replay analysis using only observations at each actual boundary."""
from poketcgsim.agents.observation import agent_observation
from .plans import analyze

def analyze_session(session):
    context=session.decision_context()
    if context is None:return None
    actor=context['player'];deck=session.deck_records[actor]['deck_id'];previous=None
    path=session.history.path[:session.history.position+1]
    earliest=context['turn']-4
    for index,item in enumerate(path):
        if index==0 or item.action is None or item.action.actor!=actor:continue
        before=path[index-1].state
        if before.turn<earliest:continue
        # Perspective is always that of the actor at its own recorded decision.
        obs=agent_observation(before,actor,path[:index])
        previous=analyze(obs,deck,previous)
    return previous
