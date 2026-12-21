"""Helpers shared by deck-specific tactics."""

def printing(e, pokemon):
    return e.definition(pokemon.stack[-1]).id if pokemon else None


def hand_has(e, *ids):
    return any(e.definition(card).id in ids for card in e.hand)

