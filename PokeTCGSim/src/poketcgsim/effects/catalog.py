"""Official effect catalogue. Identifiers refer to official examples, not owned printings."""
from dataclasses import dataclass
from poketcgsim.domain.game import Definition

@dataclass(frozen=True)
class Effect:
    name: str
    kind: str
    official_id: str
    handler: str
    ruling: str | None = None

    @property
    def source(self):
        return f"https://www.pokemon-card.com/card-search/details.php/card/{self.official_id}"

EFFECTS = (
    Effect("ポケモンいれかえ", "goods", "48508", "switch",
           "https://www.pokemon-card.com/rules/faq/details.php?id=8488"),
    Effect("クラッシュハンマー", "goods", "37514", "hammer",
           "https://www.pokemon-card.com/rules/faq/search.php?freeword=クラッシュハンマー&page=2&regulation=all"),
    Effect("夜のタンカ", "goods", "46660", "stretcher"),
    Effect("ハイパーボール", "goods", "43106", "ultra_ball"),
    Effect("ボスの指令", "supporter", "42900", "boss"),
    Effect("ジャッジマン", "supporter", "31446", "judge"),
    Effect("夜のアカデミー", "stadium", "45939", "academy"),
    Effect("なかよしポフィン", "goods", "47726", "poffin", "https://www.pokemon-card.com/rules/faq/search.php?freeword=なかよしポフィン&regulation=all"),
    Effect("エネルギーつけかえ", "goods", "37537", "energy_switch"),
    Effect("リーリエの決心", "supporter", "50855", "lillie", "https://www.pokemon-card.com/rules/faq/search.php?freeword=リーリエの決心&regulation=all"),
    Effect("シアノ", "supporter", "46650", "cyan"),
    Effect("暗号マニアの解読", "supporter", "46826", "cipher"),
    Effect("プライムキャッチャー", "goods", "46809", "prime", "https://www.pokemon-card.com/rules/faq/search.php?freeword=プライムキャッチャー&regulation=all"),
    Effect("ポケパッド", "goods", "50070", "pokepad"),
    Effect("スペシャルレッドカード", "goods", "50156", "red_card", "https://www.pokemon-card.com/rules/faq/search.php?freeword=スペシャルレッドカード&regulation=all"),
    Effect("ぼうけんのランタン", "goods", "50402", "lantern"),
    Effect("アカマツ", "supporter", "46171", "akamatsu"),
    Effect("ヒカリ", "supporter", "50852", "hikari"),
    Effect("トウコ", "supporter", "49434", "touko"),
    Effect("ワンダーパッチ", "goods", "48299", "wonder_patch"),
    Effect("なみのりビーチ", "stadium", "47858", "surfing_beach"),
    Effect("ふしぎなアメ", "goods", "44686", "rare_candy"),
    Effect("からておうの稽古", "supporter", "46598", "karate"),
    Effect("コルニの本気", "supporter", "50930", "korrina"),
    Effect("ジプソ", "supporter", "50160", "gypso"),
    Effect("メイのはげまし", "supporter", "50854", "mei"),
    Effect("アンフェアスタンプ", "goods", "45640", "unfair_stamp"),
    Effect("アセロラのいたずら", "supporter", "47855", "acerola"),
    Effect("ジャミングタワー", "stadium", "45791", "jamming_tower"),
    Effect("ヒーローマント", "tool", "48300", "hero_cape"),
    Effect("ふうせん", "tool", "50848", "balloon"),
    Effect("グラビティーマウンテン", "stadium", "48705", "gravity_mountain"),
    Effect("危ない廃墟", "stadium", "47796", "dangerous_ruins"),
    Effect("マキシマムベルト", "tool", "46820", "maximum_belt",
           "https://www.pokemon-card.com/rules/faq/search.php?freeword=マキシマムベルト&regulation_faq_main_item1=all"),
    Effect("ギリー", "supporter", "50406", "gilly",
           "https://www.pokemon-card.com/rules/faq/search.php?freeword=ギリー&regulation_header_search_item1=all"),
)
BY_ID = {f"official:{e.official_id}": e for e in EFFECTS}
# Exact printings from the five supplied codes. Each card's official text
# was compared with its canonical handler before adding it here.
PRINTING_EQUIVALENTS = {
    "48271": "47726", "48440": "46660", "49354": "37537",
    "49372": "46809", "49412": "46171", "50442": "37514",
    "50843": "43106", "50846": "50070", "50847": "48508",
    "50851": "31446", "50853": "42900", "46442": "46650",
}
for printing, canonical in PRINTING_EQUIVALENTS.items():
    effect = BY_ID[f"official:{canonical}"]
    BY_ID[f"official:{printing}"] = Effect(effect.name, effect.kind, printing, effect.handler, effect.ruling)
for half in ("left", "right"):
    BY_ID[f"official:50411-{half}"] = Effect("伝説の溶岩洞", "stadium", "50411", "lava_cave")

# Reference candidates are separate from executable effects and physical printings.
PENDING_REFERENCES = {
    "ヤドキング": "https://www.pokemon-card.com/card-search/details.php/card/45978",
    "サマヨール": "https://www.pokemon-card.com/card-search/details.php/card/49895",
    "ヨノワール": "https://www.pokemon-card.com/card-search/details.php/card/46047",
    "イルカマン（マイティチェンジ）": "https://www.pokemon-card.com/card-search/details.php/card/46882",
    "イルカマンex": "https://www.pokemon-card.com/card-search/details.php/card/47128",
    "メガスターミーex": "https://www.pokemon-card.com/card-search/details.php/card/50062",
    "メガレックウザex": "https://www.pokemon-card.com/card-search/details.php/card/50554",
    "ドラパルトex": "https://www.pokemon-card.com/card-search/details.php/card/46781",
    "マシマシラ": "https://www.pokemon-card.com/card-search/details.php/card/49902",
}

def trainer_definitions():
    return tuple(Definition(key, effect.kind) for key, effect in BY_ID.items())


def coverage(snapshot):
    """Report effect coverage; do not infer a printing from a recipe name."""
    from poketcgsim.storage.official_decks import load_reference, normalized_name
    from poketcgsim.simulation.official_match import available_definitions, printing_ids
    names = {effect.name: effect for effect in EFFECTS}
    definitions = available_definitions()
    reports = []
    for deck in snapshot.decks:
        reference = load_reference(deck)
        complete = bool(reference) and all(card in definitions for card in printing_ids(deck, reference))
        verified = {normalized_name(c["name"]): c for c in reference["cards"]} if reference else {}
        entries = [{"card_id": item.card.id, "name": item.card.name,
                          "quantity": item.quantity,
                          "status": "executably_mapped" if complete else ("effect_reference_only" if item.card.name in names else
                              ("reference_found_unimplemented" if item.card.name in PENDING_REFERENCES else "unimplemented")),
                          "reference": verified.get(normalized_name(item.card.name), {}).get("source") or
                               (names[item.card.name].source if item.card.name in names else PENDING_REFERENCES.get(item.card.name))}
                         for item in deck.items]
        reports.append({"deck_id": deck.deck_id, "version_id": deck.version_id, "complete_match_supported": complete,
                        "recipe_entries": len(deck.items), "implemented_effect_entries": sum(e["status"] in ("effect_reference_only", "executably_mapped") for e in entries), "entries": entries})
    return reports
