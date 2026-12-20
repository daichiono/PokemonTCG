"""Read-only Shared input validation. No Dashboard database access."""
import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from poketcgsim.domain.models import Card, DeckVersion, RecipeItem, Snapshot

DEFAULT_SCHEMAS = Path(__file__).resolve().parents[4] / "Shared" / "schemas"
MAX_INPUT_BYTES = 20 * 1024 * 1024

def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"重複JSONキー: {key}")
        result[key] = value
    return result

def safe_integer(value: str) -> int:
    parsed = int(value)
    if abs(parsed) > 2**53 - 1:
        raise ValueError("JSON整数が安全な範囲を超えています")
    return parsed

def reject_number(value: str):
    raise ValueError(f"Shared契約では浮動小数を許可しません: {value}")

def read_json(path: Path) -> dict:
    with path.open("rb") as file:
        raw = file.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("入力が20MBを超えています")
    result = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs,
                        parse_int=safe_integer, parse_float=reject_number,
                        parse_constant=reject_number)
    if not isinstance(result, dict):
        raise ValueError("JSONのルートはオブジェクトが必要です")
    return result

def content_hash(value: Any) -> str:
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"), allow_nan=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(canonical).hexdigest()

def _validate(document: dict, schema: dict, registry: Registry) -> None:
    validator = Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())
    error = next(validator.iter_errors(document), None)
    if error:
        location = "/".join(str(part) for part in error.absolute_path)
        raise ValueError(f"Sharedスキーマ不一致 ({location or 'root'}): {error.message}")

def load_snapshot(path: Path, schemas: Path = DEFAULT_SCHEMAS) -> Snapshot:
    document = read_json(path)
    seed_schema = read_json(schemas / "dashboard-seed.schema.json")
    registry = Registry().with_resource(seed_schema["$id"], Resource.from_contents(seed_schema))
    if "payload" in document:
        version = document.get("schema_version")
        if version not in ("1.0.0", "1.1.0"):
            raise ValueError(f"未対応の交換スキーマ版: {version}")
        filename = "exchange.schema.json" if version == "1.0.0" else "local-exchange.schema.json"
        _validate(document, read_json(schemas / filename), registry)
        payload = document["payload"]
        if content_hash(payload) != document["content_hash"]:
            raise ValueError("スナップショットの内容ハッシュが一致しません")
    else:
        _validate(document, seed_schema, registry)
        payload = document

    cards: dict[str, Card] = {}
    for entry in payload["cards"]:
        card = Card(entry["id"], entry["name"], entry["category"], entry["verification"])
        if card.id in cards:
            raise ValueError(f"カードID重複: {card.id}")
        cards[card.id] = card

    decks: list[DeckVersion] = []
    deck_ids, version_ids = set(), set()
    for entry in payload["decks"]:
        version = entry["version"]
        if entry["id"] in deck_ids or version["id"] in version_ids:
            raise ValueError("デッキまたは版IDが重複しています")
        deck_ids.add(entry["id"])
        version_ids.add(version["id"])
        items = []
        seen = set()
        for item in version["items"]:
            card_id = item["card_id"]
            if card_id not in cards or card_id in seen:
                raise ValueError(f"レシピ参照不正または重複: {card_id}")
            seen.add(card_id)
            items.append(RecipeItem(cards[card_id], item["quantity"]))
        recipe_hash = content_hash(version["items"])
        if version["content_hash"] is not None and version["content_hash"] != recipe_hash:
            raise ValueError(f"レシピのハッシュ不一致: {version['id']}")
        deck = DeckVersion(entry["id"], entry["name"], entry["short_name"], entry["status"],
                           version["id"], version["version"], version["status"],
                           version["ruleset_id"], recipe_hash, tuple(items))
        if deck.version_status == "confirmed" and deck.size != 60:
            raise ValueError(f"確定版が60枚ではありません: {deck.version_id}")
        decks.append(deck)
    return Snapshot(content_hash(payload), payload["source"], tuple(decks))
