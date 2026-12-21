"""Compile a confirmed official recipe only when every printing is executable."""
from poketcgsim.effects.catalog import trainer_definitions
from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
from poketcgsim.storage.official_decks import load_reference
from poketcgsim.rules.engine import start_game
from collections import Counter


def available_definitions():
    return {**{d.id: d for d in trainer_definitions()}, **OFFICIAL_DEFINITIONS}


def printing_ids(deck, record):
    ids = []
    for card in record["cards"]:
        if card["official_id"] == "50411":
            left = sum(i.quantity for i in deck.items if i.card.name == "伝説の溶岩洞 左")
            right = sum(i.quantity for i in deck.items if i.card.name == "伝説の溶岩洞 右")
            if left + right != card["quantity"]:
                raise ValueError("伝説の溶岩洞の左右の配分が未確定です")
            ids.extend(["official:50411-left"]*left + ["official:50411-right"]*right)
        else:
            ids.extend([f'official:{card["official_id"]}']*card["quantity"])
    return tuple(ids)


def compile_deck(deck):
    deck.require_confirmed_sixty()
    record = load_reference(deck)
    if record is None:
        raise ValueError(f"公式デッキ未確認: {deck.version_id}")
    definitions = available_definitions()
    ids = printing_ids(deck, record)
    missing = sorted(set(ids) - definitions.keys())
    if missing:
        raise ValueError(f"未実装カードを含みます: {deck.version_id}: {', '.join(missing)}")
    # The official reference is the printing-level recipe. Preserve its counts
    # and check deck-wide limits using official card names (including paired stadium).
    names = Counter()
    ace_spec = 0
    for item in record["cards"]:
        definition_id = f'official:{item["official_id"]}'
        definition = definitions.get(definition_id)
        if definition and definition.kind == "energy" and definition.basic_energy:
            continue
        names[item["name"].removesuffix("(ACE SPEC)")] += item["quantity"]
        if item["name"].endswith("(ACE SPEC)"):
            ace_spec += item["quantity"]
    if any(quantity > 4 for quantity in names.values()) or ace_spec > 1:
        raise ValueError(f"同名カードまたはACE SPECの枚数制限違反: {deck.version_id}")
    return ids


def start_official_match(snapshot, left, right, seed, first=0, *, allow_mirror=False):
    if left == right and not allow_mirror:
        raise ValueError("異なる対戦デッキを選択してください")
    decks = (compile_deck(snapshot.deck(left)), compile_deck(snapshot.deck(right)))
    definitions = available_definitions()
    needed = set(decks[0] + decks[1])
    return start_game(decks, tuple(definitions[key] for key in sorted(needed)), seed, first)
