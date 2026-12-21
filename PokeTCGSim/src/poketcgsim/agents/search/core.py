"""Shared budgets, permitted observations and leaf values for search."""
from dataclasses import dataclass
from math import tanh
from time import perf_counter

from poketcgsim.agents.observation import agent_observation, KnownTopTracker
from poketcgsim.agents.policy import Heuristic, choose
from poketcgsim.rules.engine import apply_action


class Exhausted(Exception):
    pass


class Budget:
    def __init__(self, config):
        self.config = config
        self.started = perf_counter()
        self.transitions = 0
        self.stop = None

    def check(self):
        if self.transitions >= self.config.steps:
            self.stop = 'steps'
            raise Exhausted
        if self.config.milliseconds and (perf_counter()-self.started)*1000 >= self.config.milliseconds:
            self.stop = 'time'
            raise Exhausted

    def apply(self, state, action):
        self.check()
        self.transitions += 1
        return apply_action(state, action)


@dataclass(frozen=True)
class Entry:
    state: object
    action: object
    events: tuple


def initial_knowledge(root):
    pending = tuple(root['visible_definitions'][c].id for c in root.get('search_selection', ())) if root['phase'] == 'cipher_search' else ()
    return root.get('known_top', ()), pending


def tracked_top(entries, current, actor, initial):
    tracker = KnownTopTracker(current, initial[0] if current == actor else ())
    if current == actor:
        tracker.pending = initial[1]
    for entry in entries:
        tracker.advance(entry.state, entry.action, entry.events)
    return tracker.known


def observe(state, entries, actor, initial):
    result = agent_observation(state, state.current, entries)
    result['known_top'] = tracked_top(entries, state.current, actor, initial)
    return result


def information_key(observation):
    # Every tree policy is keyed by that acting player's permitted information.
    # No hidden state hash, RNG or sampled opponent hand enters this key.
    return repr(tuple((key, value) for key, value in sorted(observation.items()) if not key.startswith('_')))


def heuristic(observation, deck, config, seed):
    if config.evaluator == 's6-heuristic-2':
        return choose(observation, deck, 'deck' if deck else 'common', seed)
    from poketcgsim.agents.evaluation import cached_parameters, choose_weighted
    return choose_weighted(observation, deck, 'deck' if deck else 'common', seed, cached_parameters(config.evaluator))


def value(state, actor, deck, entries, initial):
    if state.phase == 'finished':
        return 0.5 if state.winner is None else float(state.winner == actor)
    # Inspect only the root actor's legal observation; leaf estimates are not wins.
    observation = agent_observation(state, state.current, entries)
    own, other = observation['players'][actor], observation['players'][1-actor]
    def material(board):
        field = ((board['active'],) if board['active'] else ())+board['bench']
        return sum(max(0, observation['max_hp'][p.stack[0]]-p.damage)/100+0.45*len(p.attached)+0.4*(len(p.stack)-1) for p in field)
    score = 2*(other['prize_count']-own['prize_count'])+0.25*(material(own)-material(other))
    if state.current == actor:
        observation['known_top'] = tracked_top(entries, actor, actor, initial)
        evaluator = Heuristic(observation, deck, 'deck')
        score += min(1.5, evaluator.best_damage(evaluator.active)/150)
        score += min(0.5, sum(evaluator.card_value(c) for c in own['hand'])/600)
    return 0.5+0.49*tanh(score/6)
