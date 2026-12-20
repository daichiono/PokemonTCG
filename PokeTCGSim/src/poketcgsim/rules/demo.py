"""Headless test scenario for reviewing the S2 engine."""
from poketcgsim.domain.game import Attack, Definition
from poketcgsim.rules.engine import start_game, legal_actions, apply_action
from poketcgsim.replay.snapshot import save_state, load_state, state_hash, validate_state

DEFINITIONS = (
    Definition("test-basic", "basic", hp=60, retreat=1, attack=Attack("test-coin", 1, 30, True)),
    Definition("test-evolution", "evolution", hp=100, evolves_from="test-basic", retreat=1),
    Definition("test-energy", "energy"),
)
DECK = ("test-basic",)*20 + ("test-evolution",)*15 + ("test-energy",)*25


def demo(seed, steps):
    if not 1 <= steps <= 1000:
        raise ValueError("steps must be 1..1000")
    state = start_game((DECK, DECK), DEFINITIONS, seed)
    event_count = 0
    for _ in range(steps):
        actions = legal_actions(state)
        if not actions:
            break
        # A fixed test sequence, with no AI or hidden-information evaluation.
        priority = ("attack", "setup_active", "prize", "promote", "attach",
                    "bench", "setup_done", "bonus", "end_turn")
        action = next((a for kind in priority for a in actions if a.kind == kind), actions[0])
        restored = load_state(save_state(state))
        result, events = apply_action(state, action)
        if (result, events) != apply_action(restored, action):
            raise RuntimeError("rewind mismatch")
        validate_state(result)
        state = result
        event_count += len(events)
    return {"ruleset": state.ruleset_id, "seed": seed, "steps": state.step,
            "events": event_count, "turn": state.turn, "phase": state.phase,
            "winner": state.winner, "reason": state.reason,
            "state_hash": state_hash(state), "rewind_verified": True}
