"""Command line entry point for Phase S1 and S2."""
import argparse
import json
import sys
from pathlib import Path

from poketcgsim import __version__
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.simulation.probability import Model, compare, simulate

DEFAULT_SNAPSHOT = DEFAULT_SCHEMAS.parent / "seed" / "dashboard.json"
CATEGORIES = ("pokemon", "goods", "supporter", "stadium", "energy")


def analyze(snapshot, deck, selected, basic_ids, trials, seed):
    deck.require_confirmed_sixty()
    copies = deck.count(selected)
    basics = None
    overlap = 0
    if basic_ids is not None:
        basics = deck.count(basic_ids)
        if any(item.card.category != "pokemon" for item in deck.items
               if item.card.id in basic_ids):
            raise ValueError("たねポケモン指定にはポケモンのIDを使ってください")
        overlap = deck.count(selected & basic_ids)
    model = Model(copies, basics, overlap)
    return {
        "deck_id": deck.deck_id, "deck_name": deck.name, "version_id": deck.version_id,
        "version": deck.version, "ruleset_id": deck.ruleset_id, "recipe_hash": deck.recipe_hash,
        "snapshot_hash": snapshot.content_hash,
        "selected_cards": [{"id": item.card.id, "name": item.card.name,
                            "quantity": item.quantity, "verification": item.card.verification}
                           for item in deck.items if item.card.id in selected],
        "copies": copies, "basic_ids": sorted(basic_ids) if basic_ids is not None else None,
        "basic_count": basics, "basic_target_overlap": overlap,
        "model": "uniform" if basics is None else "conditioned-on-declared-basic",
        "trials": trials, "seed": seed,
        "metrics": compare(model, simulate(model, trials, seed)),
    }


def print_result(result):
    print(f"{result['deck_name']} Ver.{result['version']} / 対象 {result['copies']} 枚")
    for key, label in (("opening_at_least_one", "初手に1枚以上"),
                       ("prize_at_least_one", "サイドに1枚以上"),
                       ("all_copies_prized", "全対象がサイド落ち"),
                       ("mulligan_first_hand", "初回マリガン")):
        metric = result["metrics"][key]
        if metric is not None:
            print(f"  {label}: 解析 {metric['exact']:.4%} / MC {metric['monte_carlo']:.4%}"
                  f" / 差 {metric['absolute_difference']*100:.3f} pt")
    if result["basic_ids"] is None:
        print("  たね指定なし（マリガン条件なし）")


def parser():
    result = argparse.ArgumentParser(description="Pokémon TCG Lab Phase S1 確率分析")
    result.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    result.add_argument("--schemas", type=Path, default=DEFAULT_SCHEMAS)
    commands = result.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="デッキとカードIDを表示")
    commands.add_parser("coverage", help="S3のカード効果対応状況をJSONで表示")
    commands.add_parser("matchup-readiness", help="公式参照済み5デッキ10対面の開始条件を検証")
    commands.add_parser("matchup-smoke", help="開始できる対面を先攻後攻各1回検証")
    gui = commands.add_parser("play", help="S4 ローカル手動対戦画面")
    gui.add_argument("--image-dir", type=Path, help="利用可能なローカルカード画像のフォルダ")
    listing.add_argument("--deck")
    single = commands.add_parser("analyze", help="指定デッキのカード群を分析")
    single.add_argument("--deck", required=True)
    selection = single.add_mutually_exclusive_group(required=True)
    selection.add_argument("--card-id", action="append")
    selection.add_argument("--card-name", action="append")
    selection.add_argument("--category", choices=CATEGORIES)
    single.add_argument("--basic-id", action="append", help="確認済みの全たねポケモンIDを反復指定")
    batch = commands.add_parser("report", help="確定済み全デッキのカテゴリ分析")
    batch.add_argument("--category", choices=CATEGORIES, default="energy")
    scenario = commands.add_parser("demo", help="S2 テストカードの決定論的ルール検証")
    scenario.add_argument("--seed", type=int, default=42)
    scenario.add_argument("--steps", type=int, default=100)
    for command in (single, batch):
        command.add_argument("--trials", type=int, default=10000)
        command.add_argument("--seed", type=int, default=42)
        command.add_argument("--json", action="store_true", help="機械可読JSONを標準出力")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "demo":
            from poketcgsim.rules.demo import demo
            print(json.dumps(demo(args.seed, args.steps), ensure_ascii=False, indent=2))
            return 0
        snapshot = load_snapshot(args.snapshot, args.schemas)
        if args.command == "play":
            try:
                from poketcgsim.ui.desktop import main as play
            except ImportError as error:
                raise ValueError("GUI依存をインストールしてください: pip install -e ./PokeTCGSim[gui]") from error
            return play(snapshot, args.image_dir)
        if args.command == "coverage":
            from poketcgsim.effects.catalog import coverage
            print(json.dumps(coverage(snapshot), ensure_ascii=False, indent=2))
            return 0
        if args.command == "matchup-readiness":
            from poketcgsim.simulation.readiness import matchup_readiness
            result = matchup_readiness(snapshot)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 2 if result["successful_matchups"] != result["required_matchups"] else 0
        if args.command == "matchup-smoke":
            from poketcgsim.simulation.smoke import run_matchup_matrix
            result = run_matchup_matrix(snapshot)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 2 if result["successful_matchups"] != result["required_matchups"] else 0
        if args.command == "list":
            decks = (snapshot.deck(args.deck),) if args.deck else snapshot.decks
            for deck in decks:
                print(f"{deck.deck_id} / {deck.version_id} / {deck.name} / {deck.size}枚 / {deck.version_status}")
                if args.deck:
                    for item in deck.items:
                        print(f"  {item.quantity} x {item.card.name} [{item.card.id}] {item.card.category}")
            return 0
        if args.command == "analyze":
            deck = snapshot.deck(args.deck)
            if args.card_id:
                selected = set(args.card_id)
            elif args.card_name:
                names = set(args.card_name)
                found = {item.card.name for item in deck.items}
                if names - found:
                    raise ValueError("デッキにないカード名: " + ", ".join(sorted(names - found)))
                selected = {item.card.id for item in deck.items if item.card.name in names}
            else:
                selected = {item.card.id for item in deck.items if item.card.category == args.category}
            results = [analyze(snapshot, deck, selected,
                               set(args.basic_id) if args.basic_id else None, args.trials, args.seed)]
        else:
            results = [analyze(snapshot, deck,
                               {item.card.id for item in deck.items if item.card.category == args.category},
                               None, args.trials, args.seed)
                       for deck in snapshot.decks if deck.version_status == "confirmed"]
        output = {
            "schema_version": "s1-probability-1.0.0", "engine_version": __version__,
            "snapshot_hash": snapshot.content_hash, "source": snapshot.source,
            "assumptions": ["60 cards; opening 7; prizes 6; uniform shuffle without replacement",
                            "mulligan conditioning only on explicitly declared complete basic card IDs",
                            "no card effects, searches, turn draws or win-rate simulation"],
            "results": results,
        }
        if args.json:
            print(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            for result in results:
                print_result(result)
            print("初手・サイドの確率のみ。カード効果・サーチ・対戦勝率は対象外。")
        return 0
    except (ValueError, OSError) as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
