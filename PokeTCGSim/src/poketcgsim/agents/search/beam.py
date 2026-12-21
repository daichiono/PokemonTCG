"""Beam over common action sequences across a belief particle ensemble.

Stop at differing observed outcomes: no plan can select a future action by
peeking at one particle's unknown draw. Replan after the actual observation.
"""
from statistics import mean

from poketcgsim.agents.search.core import Entry, observe, information_key, heuristic, value, Exhausted, initial_knowledge


def search(root, deck, config, seed, budget, rng, report):
    actor, initial = root['player'], initial_knowledge(root)
    particles = []
    for _ in range(config.samples):
        budget.check()
        particles.append((root['_search_sample'](rng.getrandbits(64)), ()))
    beam = [(0.5, (), tuple(particles))]
    results = {}
    for _ in range(config.depth):
        expanded = []
        for _, plan, particles in beam:
            observations = [observe(s, e, actor, initial) for s, e in particles]
            if plan and (any(s.phase == 'finished' or s.current != actor or s.turn != particles[0][0].turn for s, _ in particles)
                         or len({information_key(o) for o in observations}) != 1):
                continue
            decision = heuristic(observations[0], deck, config, seed)
            ranked = sorted(decision.candidates, key=lambda c: -c.score)
            # Width limits both successors per node and the retained frontier.
            for candidate in ranked[:config.width]:
                action = candidate.action
                if any(action not in o['actions'] for o in observations):
                    continue
                successors = []
                try:
                    for state, entries in particles:
                        state, events = budget.apply(state, action)
                        successors.append((state, entries+(Entry(state, action, events),)))
                except Exhausted:
                    return results
                score = mean(value(s, actor, deck, e, initial) for s, e in successors)
                sequence = plan+(action,)
                first = sequence[0]
                complete = all(s.phase == 'finished' or s.current != actor or s.turn != particles[0][0].turn for s, _ in successors)
                previous = results.get(first)
                # An attractive intermediate board must not hide the cost of
                # actually using its attack and completing this turn.
                if previous is None or (complete, score) > (previous['complete_turn'], previous['value']):
                    results[first] = {'value': score, 'plan': [a.kind for a in sequence], 'visits': config.samples, 'complete_turn': complete}
                # Explicit turn boundary, even when a completed turn returns current.
                if all(s.phase != 'finished' and s.current == actor and s.turn == particles[0][0].turn for s, _ in successors):
                    expanded.append((score, sequence, tuple(successors)))
        if not expanded:
            break
        beam = sorted(expanded, key=lambda item: -item[0])[:config.width]
    report['samples'] = len(particles)
    return results
