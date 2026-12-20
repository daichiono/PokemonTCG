"""Extract structured, non-verbatim card metadata from fetched official pages."""
import argparse
import hashlib
import html
import json
import re
from pathlib import Path


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", value)).split())


def parse(raw, expected, official_id):
    name = text(re.search(r'<h1[^>]*>(.*?)</h1>', raw, re.S)[1])
    if name != expected.removesuffix("(ACE SPEC)"):
        raise ValueError(f"{official_id}: name {name} != {expected}")
    box = re.search(r'<div class="RightBox-inner">(.*?)</div>\s*</div>\s*<div class="clear"', raw, re.S)[1]
    stages = re.findall(r'<span class="type">(.*?)</span>', box, re.S)
    hp = re.search(r'<span class="hp-num">(\d+)</span>', box)
    icon = re.search(r'<span class="hp-type">タイプ</span>\s*<span class="icon-([^ ]+) icon"></span>', box)
    energy_icons = lambda value: re.findall(r'<span class="icon-([^ ]+) icon"></span>', value)
    escape = re.search(r'<td class="escape">(.*?)</td>', box, re.S)
    entries = []
    section = None
    for tag, inner in re.findall(r'<(h2|h4)\b[^>]*>(.*?)</\1>', box, re.S):
        if tag == "h2":
            section = text(inner)
        elif section in ("ワザ", "特性"):
            damage = re.search(r'<span class="f_right Text-fjalla">(.*?)</span>', inner, re.S)
            label = re.sub(r'<span class="f_right Text-fjalla">.*?</span>', "", inner, flags=re.S)
            entries.append({"kind": section, "name": text(label),
                            "cost": energy_icons(label) if section == "ワザ" else [],
                            "printed_damage": text(damage[1]) if damage else None})
    return {"official_id": official_id, "name": name,
            "source": f"https://www.pokemon-card.com/card-search/details.php/card/{official_id}/",
            "page_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            "stage": text(stages[0]) if stages else None, "hp": int(hp[1]) if hp else None,
            "type": icon[1] if icon else None, "retreat": len(energy_icons(escape[1])) if escape else None,
            "effects": entries, "implementation_reviewed": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    parser.add_argument("references", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    names = {}
    for path in sorted(args.references.glob("*.json")):
        for card in json.loads(path.read_text(encoding="utf-8-sig"))["cards"]:
            names[card["official_id"]] = card["name"]
    data = [parse((args.cache / f"{key}.html").read_text(encoding="utf-8-sig"), name, key)
            for key, name in sorted(names.items())]
    args.output.write_text(json.dumps({"schema_version": "1.0.0", "cards": data}, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"{len(data)} official cards checked")


if __name__ == "__main__":
    main()
