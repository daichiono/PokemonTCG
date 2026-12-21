"""Single-match version comparison using the shared headless executor."""
from poketcgsim.simulation.headless import PreparedDecks, run_headless


def compare_match(snapshot, decks, versions, seed, first, *, on_decision=None):
    return run_headless(PreparedDecks(snapshot, decks), decks, versions, seed, first, on_decision=on_decision)
