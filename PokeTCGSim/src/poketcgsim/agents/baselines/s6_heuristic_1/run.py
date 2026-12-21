"""Execute the frozen policy against the shared rules, without a GUI."""
from dataclasses import dataclass
from time import perf_counter

from poketcgsim.domain.game import Action, Event, GameState
from poketcgsim.rules.engine import apply_action
from poketcgsim.simulation.official_match import start_official_match
from poketcgsim.replay.snapshot import state_hash
from .observation import agent_observation
from .policy import AI_STEP_LIMIT, AI_VERSION, choose


@dataclass(frozen=True)
class Boundary:
    state: GameState
    action: Action | None = None
    events: tuple[Event, ...] = ()


def run_baseline(snapshot, decks, seed, first, *, on_decision=None, ai_seed=None):
    """Only the observation goes into choose; the caller may audit executed decisions."""
    state = start_official_match(snapshot, *decks, seed=seed, first=first)
    ai_seed = seed + 1000003 if ai_seed is None else ai_seed
    history = [Boundary(state)]
    decision_seconds = 0.0
    started = perf_counter()
    error = None
    while state.phase != 'finished' and state.step < AI_STEP_LIMIT:
        before = state
        try:
            clock = perf_counter()
            observation = agent_observation(before, before.current, history)
            decision = choose(observation, decks[before.current], 'deck', ai_seed)
            decision_seconds += perf_counter() - clock
            action = decision.selected.action
            state, events = apply_action(before, action)
        except (ValueError, RuntimeError) as exc:
            error = str(exc)
            break
        history.append(Boundary(state, action, events))
        if on_decision:
            on_decision(before, decision, observation, state, events)
    elapsed = perf_counter() - started
    completed = state.phase == 'finished'
    return {'decks': list(decks), 'seed': seed, 'ai_seed': ai_seed, 'first': first, 'ai_version': AI_VERSION,
            'completed': completed, 'winner': state.winner if completed else None,
            'reason': state.reason if completed else 'error' if error else 'step_limit', 'error': error,
            'turns': state.turn, 'steps': state.step, 'state_hash': state_hash(state),
            'seconds': elapsed, 'decision_seconds': decision_seconds}
