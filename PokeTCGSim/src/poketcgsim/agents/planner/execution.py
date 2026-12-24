"""One-action execution contract and observed-goal retention policy."""


def reconsider(root,goals):
    previous=root.get('_planner_previous') or {}
    goal=previous.get('goal') or {}; key=goal.get('key')
    remaining=previous.get('plan',())[1:]
    reached_boundary=previous.get('conditional') and previous.get('conditional_from_action',0)==0
    valid=key in {g.key for g in goals} and bool(remaining) and not reached_boundary
    if root.get('_planner_previous_achieved'): valid=False
    if not key: reason='initial_goal'
    elif root.get('_planner_previous_achieved'): reason='observed_goal_achieved'
    elif reached_boundary: reason='new_information_after_conditional_action'
    elif not valid: reason='target_or_route_unavailable'
    else: reason='goal_valid_replan_from_new_observation'
    return key if valid else None,reason


def first_action(sequence,observation):
    if not sequence or sequence[0] not in observation['actions']:
        raise ValueError('Plan first action is not currently legal')
    return sequence[0]
