"""State-dependent goal utility, separate from frozen auxiliary action scores."""
from .goals import progress
from poketcgsim.agents.policy import Heuristic


def utility(goal,root,leaf,deck,events,length,action_score,retained_key):
    value=goal.value
    if goal.kind=='ATTACK_NOW':
        # A token attack need not dominate development or protection.
        damage=sum(e.value for e in events if e.kind=='damage' and e.actor==root['player'])
        counters=sum(10*e.value for e in events if e.kind=='damage_counters' and e.actor==root['player'])
        value*=min(1.25,.35+(damage+counters)/150)
    elif goal.kind=='DISRUPT_OPPONENT':
        value+=min(45,5*root['players'][1-root['player']]['hand_count'])
    elif goal.kind=='PROTECT_ATTACKER':
        value+=15*len(goal.risks)
    actor=root['player']; before=Heuristic(root,deck,'deck')
    discarded=set(leaf['players'][actor]['discard'])-set(root['players'][actor]['discard'])
    spent=sum(max(0,before.card_value(c)) for c in before.hand if c in discarded)
    return value+3*progress(goal,root,leaf,deck)+.03*action_score-.02*spent-3*length+(18 if goal.key==retained_key else 0)
