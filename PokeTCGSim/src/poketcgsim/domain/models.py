"""Immutable recipe and snapshot types for S1."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Card:
    id: str
    name: str
    category: str
    verification: str

@dataclass(frozen=True)
class RecipeItem:
    card: Card
    quantity: int

@dataclass(frozen=True)
class DeckVersion:
    deck_id: str
    name: str
    short_name: str
    status: str
    version_id: str
    version: str
    version_status: str
    ruleset_id: str
    recipe_hash: str
    items: tuple[RecipeItem, ...]

    @property
    def size(self) -> int:
        return sum(item.quantity for item in self.items)

    def require_confirmed_sixty(self) -> None:
        if self.version_status != "confirmed" or self.size != 60:
            raise ValueError("確定済みの60枚デッキを選択してください")

    def card_ids(self) -> set[str]:
        return {item.card.id for item in self.items}

    def count(self, selected: set[str]) -> int:
        unknown = selected - self.card_ids()
        if unknown:
            raise ValueError("デッキにないカードID: " + ", ".join(sorted(unknown)))
        return sum(item.quantity for item in self.items if item.card.id in selected)

@dataclass(frozen=True)
class Snapshot:
    content_hash: str
    source: str
    decks: tuple[DeckVersion, ...]

    def deck(self, deck_id: str) -> DeckVersion:
        for deck in self.decks:
            if deck.deck_id == deck_id or deck.version_id == deck_id:
                return deck
        raise ValueError(f"デッキが見つかりません: {deck_id}")
