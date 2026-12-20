"""S3 acceptance matrix based on the user-provided official deck codes."""
from itertools import combinations
from poketcgsim.effects.catalog import coverage
from poketcgsim.storage.official_decks import ROSTER, load_reference
from poketcgsim.effects.catalog import BY_ID
from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
from poketcgsim.simulation.official_match import printing_ids, available_definitions


def matchup_readiness(snapshot):
    decks = [snapshot.deck(deck_id) for deck_id in ROSTER]
    reports = {row["deck_id"]: row for row in coverage(snapshot)}
    results = []
    references = {}
    for deck in decks:
        deck.require_confirmed_sixty()
        if deck.status != "active":
            raise ValueError("対戦対象の現行版が必要です")
        references[deck.deck_id] = load_reference(deck)
    for left, right in combinations(decks, 2):
        blockers = {}
        for deck in (left, right):
            row = reports[deck.deck_id]
            reference = references[deck.deck_id]
            unsupported = (sorted(set(printing_ids(deck, reference)) - available_definitions().keys())
                           if reference else [])
            blockers[deck.deck_id] = {
                "version_id": deck.version_id,
                "official_deck_code": reference["deck_code"] if reference else None,
                "official_recipe_verified": reference is not None,
                "unsupported_official_ids": unsupported,
                "unconfirmed_card_ids": [] if reference else [i.card.id for i in deck.items if i.card.verification != "verified"],
                "unimplemented_effect_entries": [i["card_id"] for i in row["entries"]
                                                  if i["status"] not in ("effect_reference_only", "executably_mapped")],
            }
        blocked = any(not v["official_recipe_verified"] or v["unconfirmed_card_ids"] or v["unsupported_official_ids"]
                      for v in blockers.values())
        results.append({"decks": [left.deck_id, right.deck_id], "status": "blocked" if blocked else "not_tested",
                        "played": 0, "blockers": blockers})
    return {"snapshot_hash": snapshot.content_hash, "required_matchups": len(results),
            "successful_matchups": sum(m["status"] == "passed" for m in results), "matchups": results}
