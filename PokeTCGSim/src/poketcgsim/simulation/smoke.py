"""Deterministic smoke runner for completed official definitions, not a strategy AI."""
from random import Random

from poketcgsim.rules.engine import legal_actions, apply_action
from poketcgsim.replay.snapshot import save_state, load_state, validate_state, state_hash


def run_smoke(state, seed, step_limit=1000):
    rng = Random(seed)
    for _ in range(step_limit):
        if state.phase == "finished":
            break
        options = legal_actions(state)
        if not options:
            raise ValueError(f"no legal action in {state.phase}")
        # Choose from legal actions alone; no access to hidden card identities.
        priority = ("attack", "evolve", "rare_candy", "attach", "bench")
        selected = next((tuple(a for a in options if a.kind == kind)
                         for kind in priority if any(a.kind == kind for a in options)), options)
        action = rng.choice(selected)
        previous = state
        state, events = apply_action(state, action)
        validate_state(state)
        if apply_action(load_state(save_state(previous)), action) != (state, events):
            raise RuntimeError("replay divergence")
    return {"phase": state.phase, "winner": state.winner, "reason": state.reason,
            "steps": state.step, "turns": state.turn, "state_hash": state_hash(state),
            "completed": state.phase == "finished"}


def run_matchup_matrix(snapshot, seed=42, action_seed=81):
    from poketcgsim.simulation.readiness import matchup_readiness
    from poketcgsim.simulation.official_match import start_official_match
    report = matchup_readiness(snapshot)
    for matchup in report["matchups"]:
        if matchup["status"] == "blocked":
            continue
        results = []
        for first in (0, 1):
            state = start_official_match(snapshot, *matchup["decks"], seed=seed, first=first)
            result = run_smoke(state, action_seed)
            results.append({"first": first, **result})
        matchup["runs"] = results
        matchup["played"] = len(results)
        matchup["status"] = "passed" if all(r["completed"] for r in results) else "incomplete"
    report["successful_matchups"] = sum(m["status"] == "passed" for m in report["matchups"])
    return report
