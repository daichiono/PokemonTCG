"""Single-match and fixed S6 validation runs, using the GUI controller."""
from itertools import combinations
from time import perf_counter

from poketcgsim.agents.policy import AI_STEP_LIMIT
from poketcgsim.storage.official_decks import ROSTER
from poketcgsim.ui.session import ManualMatch


def run_ai_match(snapshot, decks, seed=42, first=0, policy='deck', ai_seed=None, step_limit=AI_STEP_LIMIT):
    if type(step_limit) is not int or not 1 <= step_limit <= AI_STEP_LIMIT:
        raise ValueError(f'ステップ上限は1～{AI_STEP_LIMIT}です')
    match = ManualMatch(snapshot, decks, seed, first, ('ai', 'ai'), policy, ai_seed)
    start = perf_counter()
    error = None
    while match.can_ai_step and match.history.current.state.step < step_limit:
        try:
            match.ai_step()
        except (ValueError, RuntimeError) as exc:
            error = str(exc)
            break
    endpoint = match.history.current
    completed = endpoint.state.phase == 'finished'
    return match, {'decks': list(decks), 'first': first, 'seed': seed, 'ai_seed': match.ai_seed, 'policy': policy,
                   'ai_version': match.history.ai_version, 'completed': completed, 'winner': endpoint.state.winner if completed else None,
                   'reason': endpoint.state.reason if completed else 'error' if error is not None else 'step_limit',
                   'error': error, 'turns': endpoint.state.turn,
                   'steps': endpoint.state.step, 'state_hash': endpoint.hash, 'seconds': perf_counter()-start}


def run_ai_validation(snapshot, seed=42, ai_seed=None):
    results = []
    for decks in combinations(ROSTER, 2):
        for first in (0, 1):
            _, report = run_ai_match(snapshot, decks, seed, first, ai_seed=ai_seed)
            results.append(report)
    return {'runs': results, 'completed': sum(r['completed'] for r in results), 'total': len(results),
            'incomplete': sum(not r['completed'] for r in results), 'errors': sum(r['reason'] == 'error' for r in results)}
