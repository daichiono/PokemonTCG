"""User-provided official deck references, checked against immutable recipes."""
from collections import Counter
from pathlib import Path

from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, read_json

ROSTER = ("water", "slowking", "lucario", "rayquaza", "dragapult")
DIRECTORY = DEFAULT_SCHEMAS.parent / "rules" / "official-decks"
ALIASES = {
    "ヤドンHP80": "ヤドン", "コノヨザル（闘・みちづれファイト）": "コノヨザル",
    "テレパス超": "テレパス超エネルギー", "ブーメラン": "ブーメランエネルギー",
    "リオルHP70": "リオル", "メガルカリオZ ex": "メガルカリオZex",
    "ふしぎなあめ": "ふしぎなアメ", "マグネット鋼": "マグネット鋼エネルギー",
    "伝説の溶岩洞 左": "伝説の溶岩洞", "伝説の溶岩洞 右": "伝説の溶岩洞",
    "ナミイルカHP70": "ナミイルカ", "ヒトデマンHP70": "ヒトデマン",
    "イルカマン（マイティチェンジ）": "イルカマン", "ノココッチ（にげあしドロー）": "ノココッチ",
    "ミュウex（きおくのらせん）": "ミュウex", "バブル水": "バブル水エネルギー",
    **{f"基本{x}": f"基本{x}エネルギー" for x in ("炎", "雷", "超", "悪", "鋼", "水")},
}


def normalized_name(name):
    return ALIASES.get(name, name).removesuffix("(ACE SPEC)")


def load_reference(deck, directory: Path = DIRECTORY):
    """Verify version and quantity before accepting the official ID evidence."""
    path = directory / (deck.version_id + ".json")
    if not path.exists():
        return None
    document = read_json(path)
    if (document.get("schema_version") != "1.0.0" or document.get("deck_id") != deck.deck_id
            or document.get("version_id") != deck.version_id or document.get("total") != 60):
        raise ValueError(f"公式デッキ参照不一致: {deck.version_id}")
    expected = Counter()
    for item in deck.items:
        expected[normalized_name(item.card.name)] += item.quantity
    actual = Counter()
    ids = set()
    for item in document["cards"]:
        official_id = item["official_id"]
        if (not official_id.isascii() or not official_id.isdecimal() or official_id in ids
                or type(item["quantity"]) is not int or item["quantity"] <= 0
                or item["source"] != f"https://www.pokemon-card.com/card-search/details.php/card/{official_id}"):
            raise ValueError("invalid official card reference")
        ids.add(official_id)
        actual[normalized_name(item["name"])] += item["quantity"]
    if actual != expected or sum(actual.values()) != 60:
        raise ValueError(f"公式デッキとレシピの枚数不一致: {deck.version_id}")
    return document
