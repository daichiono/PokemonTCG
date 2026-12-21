"""Multi-observer information-set UCT with availability counts.

Resample the root belief per iteration. Opponent decisions use their own
observation and maximize their reward. Private outcomes split information
sets; never key nodes by omniscient determinization or future randomness.
"""
from math import log, sqrt

from poketcgsim.agents.search.core import Entry, observe, information_key, heuristic, value, Exhausted, initial_knowledge


def search(root, deck, config, seed, budget, rng, report):
    actor, initial = root['player'], initial_knowledge(root)
    tree, results = {}, {}
    completed = wins = draws = incomplete = 0
    for _ in range(config.iterations):
        try:
            budget.check()
            state = root['_search_sample'](rng.getrandbits(64))
            entries, path, first = (), [], None
            rollout = False
            for depth in range(config.rollout):
                if state.phase == 'finished':
                    break
                budget.check()
                observation = observe(state, entries, actor, initial)
                decision = heuristic(observation, deck if state.current == actor else '', config, seed)
                if rollout or depth >= config.depth:
                    action = decision.selected.action
                else:
                    key = information_key(observation)
                    node = tree.setdefault(key, {})
                    # Progressive widening keeps large search/payment lists bounded.
                    width = min(len(decision.candidates), config.width+int(sqrt(sum(s[0] for s in node.values()))))
                    candidates = sorted(decision.candidates, key=lambda c: -c.score)[:width]
                    for c in candidates:
                        node.setdefault(c.action, [0, 0.0, 0])[2] += 1
                    fresh = [c.action for c in candidates if not node[c.action][0]]
                    if fresh:
                        action = fresh[rng.randrange(len(fresh))]
                        rollout = True
                    else:
                        def ucb(c):
                            visits, reward, available = node[c.action]
                            exploitation = reward/visits if state.current == actor else 1-reward/visits
                            return exploitation+sqrt(2*log(max(1, available))/visits)
                        action = max(candidates, key=ucb).action
                    path.append((node, action))
                if first is None:
                    first = action
                state, events = budget.apply(state, action)
                entries += (Entry(state, action, events),)
            estimate = value(state, actor, deck, entries, initial)
        except Exhausted:
            break  # Partial iterations never backpropagate.
        for node, action in path:
            node[action][0] += 1
            node[action][1] += estimate
        result = results.setdefault(first, {'visits': 0, 'sum': 0.0, 'wins': 0, 'draws': 0, 'finished': 0})
        result['visits'] += 1
        result['sum'] += estimate
        finished = state.phase == 'finished'
        result['finished'] += finished
        result['wins'] += finished and state.winner == actor
        result['draws'] += finished and state.winner is None
        completed += finished
        wins += finished and state.winner == actor
        draws += finished and state.winner is None
        incomplete += not finished
    from poketcgsim.agents.counterfactual import wilson
    for result in results.values():
        result['value'] = result['sum']/result['visits']
        result['win_rate'] = result['wins']/result['finished'] if result['finished'] else None
        result['win_interval_95'] = wilson(result['wins'], result['finished'])
    report.update(iterations=sum(r['visits'] for r in results.values()), finished=completed, wins=wins,
                  draws=draws, incomplete=incomplete, information_sets=len(tree),
                  uncertainty='Adaptive dependent rollouts; Wilson intervals are descriptive only, not independent evaluation.')
    return results
