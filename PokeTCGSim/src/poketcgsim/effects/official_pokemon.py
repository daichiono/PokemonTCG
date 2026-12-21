"""Verified, executable official definitions; incomplete cards are deliberately absent."""
from poketcgsim.domain.game import Attack, Definition

# The official card IDs below correspond to the user-supplied deck codes.
# https://www.pokemon-card.com/card-search/details.php/card/46779/
# https://www.pokemon-card.com/card-search/details.php/card/49653/
# Basic energy pages were checked with the same deck references.
ENERGY = {
    "47905": "water", "50609": "fire", "50610": "electric",
    "48307": "psychic", "45490": "dark", "50752": "steel",
}
OFFICIAL_DEFINITIONS = {
    f"official:{card_id}": Definition(f"official:{card_id}", "energy", energy_type=kind)
    for card_id, kind in ENERGY.items()
}
OFFICIAL_DEFINITIONS.update({
    "official:46779": Definition("official:46779", "basic", hp=70, retreat=1,
        attack=Attack("ちょっとうらむ", 1, 10, typed_cost=("psychic",)),
        extra_attacks=(Attack("かみつく", 2, 40, typed_cost=("fire", "psychic")),),
        pokemon_type="dragon"),
    "official:49653": Definition("official:49653", "basic", hp=70, retreat=1,
        attack=Attack("みずでっぽう", 1, 20, typed_cost=("water",)),
        pokemon_type="water", weakness="electric"),
    "official:46780": Definition("official:46780", "evolution", hp=90, retreat=1,
        evolves_from="official:46779", ability="scouting_orders",
        attack=Attack("リューズヘッド", 2, 70, typed_cost=("fire", "psychic")),
        pokemon_type="dragon"),
    "official:43761": Definition("official:43761", "basic", hp=70, retreat=1,
        attack=Attack("パンチ", 1, 10, typed_cost=("fighting",)),
        extra_attacks=(Attack("とつげき", 2, 50, typed_cost=("fighting", "none"), effect="recoil_20"),),
        pokemon_type="fighting", weakness="psychic"),
    "official:46705": Definition("official:46705", "basic", hp=70, retreat=1,
        attack=Attack("アクアスラッシュ", 1, 30, typed_cost=("water",), effect="self_attack_lock"),
        pokemon_type="water", weakness="electric"),
    "official:46706": Definition("official:46706", "evolution", hp=100, retreat=1,
        evolves_from="official:46705", ability="mighty_change",
        attack=Attack("スプラッシュ", 2, 30, typed_cost=("water", "none")),
        pokemon_type="water", weakness="electric"),
    "official:48932": Definition("official:48932", "evolution", hp=340, retreat=2, prizes=2,
        evolves_from="official:46705", ability="mighty_soul", is_ex=True, has_rule=True,
        attack=Attack("ギガインパクト", 1, 250, typed_cost=("water",), effect="self_attack_lock"),
        pokemon_type="water", weakness="electric"),
    "official:45893": Definition("official:45893", "basic", hp=60, retreat=1,
        attack=Attack("むかえにいく", 1, 0, typed_cost=("psychic",), effect="revive_duskull"),
        extra_attacks=(Attack("つぶやく", 2, 30, typed_cost=("psychic", "psychic")),),
        pokemon_type="psychic", weakness="dark", resistance="fighting"),
    "official:46726": Definition("official:46726", "evolution", hp=90, retreat=2,
        evolves_from="official:45893", ability="cursed_bomb",
        attack=Attack("おにび", 2, 50, typed_cost=("psychic", "psychic")),
        pokemon_type="psychic", weakness="dark", resistance="fighting"),
    "official:48596": Definition("official:48596", "evolution", hp=160, retreat=3,
        evolves_from="official:46726", ability="cursed_bomb",
        attack=Attack("かげしばり", 3, 150, typed_cost=("psychic", "psychic", "none"), effect="opponent_retreat_lock"),
        pokemon_type="psychic", weakness="dark", resistance="fighting"),
    "official:50912": Definition("official:50912", "evolution", hp=330, retreat=2, prizes=3,
        evolves_from="official:43761", ability="hadou_seeker",
        attack=Attack("ダンシングフィスト", 2, 120, typed_cost=("steel", "steel"), effect="extra_vs_ex"),
        pokemon_type="steel", weakness="fire", resistance="grass", is_ex=True, has_rule=True),
    "official:50167": Definition("official:50167", "energy", energy_type="steel", basic_energy=False),
    "official:50396": Definition("official:50396", "basic", hp=280, retreat=2, prizes=3,
        ability="sovereign_roar", attack=Attack("ストームエメラルダ", 3, 0,
          typed_cost=("fire", "electric", "none"), effect="storm_emerald"),
        pokemon_type="none", weakness="electric", resistance="fighting", is_ex=True, has_rule=True),
    "official:47086": Definition("official:47086", "basic", hp=70, retreat=1,
        attack=Attack("いれかわる", 1, 0, typed_cost=("none",), effect="attack_switch"),
        extra_attacks=(Attack("ぶつかる", 2, 20, typed_cost=("none", "none")),), pokemon_type="none", weakness="fighting"),
    "official:43263": Definition("official:43263", "basic", hp=70, retreat=1,
        attack=Attack("ともだちをさがす", 1, 0, typed_cost=("none",), effect="attack_search"),
        extra_attacks=(Attack("かみつく", 3, 50, typed_cost=("none", "none", "none")),), pokemon_type="none", weakness="fighting"),
    "official:45203": Definition("official:45203", "evolution", hp=140, retreat=3,
        evolves_from="official:47086", alternate_predecessors=("official:43263",), ability="runaway_draw",
        attack=Attack("ランドクラッシュ", 3, 90, typed_cost=("none", "none", "none")), pokemon_type="none", weakness="fighting"),
    "official:43400": Definition("official:43400", "basic", hp=80, retreat=2,
        attack=Attack("かいすいよく", 1, 0, typed_cost=("psychic",), effect="heal_30"),
        extra_attacks=(Attack("ずつき", 2, 20, typed_cost=("none", "none")),), pokemon_type="psychic", weakness="dark", resistance="fighting"),
    "official:45977": Definition("official:45977", "basic", hp=80, retreat=2,
        attack=Attack("しっぽをたらす", 1, 0, typed_cost=("none",), effect="attack_recover"),
        extra_attacks=(Attack("たいあたり", 2, 30, typed_cost=("psychic", "none")),), pokemon_type="psychic", weakness="dark", resistance="fighting"),
    "official:48656": Definition("official:48656", "evolution", hp=320, retreat=1, prizes=2,
        evolves_from="official:46780", is_ex=True, has_rule=True, ability="tera_bench_guard",
        attack=Attack("ジェットヘッド", 1, 70, typed_cost=("none",)),
        extra_attacks=(Attack("ファントムダイブ", 2, 200, typed_cost=("fire", "psychic"), effect="phantom_dive"),),
        pokemon_type="dragon"),
    "official:49654": Definition("official:49654", "evolution", hp=330, retreat=2, prizes=3,
        evolves_from="official:49653", is_ex=True, has_rule=True,
        attack=Attack("ジェットブロー", 1, 120, typed_cost=("water",), effect="jet_blow"),
        extra_attacks=(Attack("ネビュラビーム", 3, 210, typed_cost=("none", "none", "none"), effect="ignore_defender"),),
        pokemon_type="water", weakness="electric"),
    "official:49694": Definition("official:49694", "basic", hp=170, retreat=1, prizes=2,
        ability="last_resort_catch", is_ex=True, has_rule=True,
        attack=Attack("しっぽをまく", 3, 60, typed_cost=("none", "none", "none"), effect="return_self"),
        pokemon_type="none", weakness="fighting"),
    "official:50547": Definition("official:50547", "energy", energy_type="water", basic_energy=False),
    "official:50669": Definition("official:50669", "basic", hp=160, retreat=0, prizes=2,
        ability="spiral_memory", is_ex=True, has_rule=True,
        attack=Attack("テレポートブレイク", 1, 30, typed_cost=("psychic",), effect="optional_attack_switch"),
        pokemon_type="psychic", weakness="dark", resistance="fighting"),
    "official:46662": Definition("official:46662", "basic", hp=30, retreat=0,
        attack=Attack("むずむずかふん", 0, 10, typed_cost=("void",), effect="goods_lock"), pokemon_type="grass", weakness="fire"),
    "official:48354": Definition("official:48354", "basic", hp=120, retreat=1,
        attack=Attack("とうしのつばさ", 1, 20, typed_cost=("fire",), effect="moltres_ex_bonus"), pokemon_type="fire", weakness="water"),
    "official:46736": Definition("official:46736", "basic", hp=110, retreat=1, ability="adrena_brain",
        attack=Attack("サイコトリップ", 2, 60, typed_cost=("psychic", "none"), effect="confuse"),
        pokemon_type="psychic", weakness="dark", resistance="fighting"),
})
for printing in ("46765", "49205"):
    OFFICIAL_DEFINITIONS[f"official:{printing}"] = Definition(f"official:{printing}", "basic", hp=210, retreat=1, prizes=2,
        ability="fez_draw", is_ex=True, has_rule=True,
        attack=Attack("クルーエルアロー", 3, 0, typed_cost=("none", "none", "none"), effect="cruel_arrow"),
        pokemon_type="dark", weakness="fighting")

for printing in ("48597", "49524"):
    OFFICIAL_DEFINITIONS[f"official:{printing}"] = Definition(f"official:{printing}", "basic", hp=210, retreat=2, prizes=2,
        ability="skyline", is_ex=True, has_rule=True,
        attack=Attack("むげんのやいば", 3, 200, typed_cost=("psychic", "psychic", "none"), effect="self_attack_lock"),
        pokemon_type="psychic", weakness="dark", resistance="fighting")
OFFICIAL_DEFINITIONS.update({
    "official:47847": Definition("official:47847", "basic", hp=300, retreat=3, prizes=3,
        ability="errand_dash", is_ex=True, has_rule=True,
        attack=Attack("マシンガンコンボ", 3, 200, typed_cost=("none", "none", "none"), effect="coin_combo"),
        pokemon_type="none", weakness="fighting"),
    "official:48543": Definition("official:48543", "basic", hp=230, retreat=2, prizes=2,
        ability="golden_flame", is_ex=True, has_rule=True,
        attack=Attack("シャイニングフェザー", 4, 160, typed_cost=("fire",)*4, effect="heal_field_50"),
        pokemon_type="fire", weakness="water"),
    "official:48998": Definition("official:48998", "basic", hp=230, retreat=4, prizes=2,
        ability="initialize", is_ex=True, has_rule=True, future=True,
        attack=Attack("ボルトサイクロン", 3, 140, typed_cost=("electric", "none", "none"), effect="volt_move"),
        pokemon_type="electric", weakness="fighting"),
    "official:50400": Definition("official:50400", "evolution", hp=280, retreat=0, prizes=2,
        ability="excite_dive", is_ex=True, has_rule=True, direct_entry_only=True,
        attack=Attack("かぎづめハント", 2, 150, typed_cost=("none", "none"), effect="talon_search"),
        pokemon_type="none", weakness="electric", resistance="fighting"),
    "official:45978": Definition("official:45978", "evolution", hp=120, retreat=3,
        evolves_from="official:45977", alternate_predecessors=("official:43400",),
        attack=Attack("ひらめきチャレンジ", 2, 0, typed_cost=("psychic", "none"), effect="inspiration"),
        extra_attacks=(Attack("ちょうねんりき", 3, 120, typed_cost=("psychic", "psychic", "none")),),
        pokemon_type="psychic", weakness="dark", resistance="fighting"),
    "official:45922": Definition("official:45922", "basic", hp=130, retreat=2, ability="anti_plasma",
        attack=Attack("トライフロスト", 5, 0, typed_cost=("water", "water", "steel", "steel", "none"), effect="trifrost"), pokemon_type="dragon"),
    "official:46402": Definition("official:46402", "evolution", hp=140, retreat=2, copy_only=True,
        attack=Attack("あばれまわる", 1, 130, typed_cost=("fighting",), effect="self_confuse"),
        extra_attacks=(Attack("みちづれファイト", 2, 0, typed_cost=("fighting", "none"), effect="mutual_ko"),),
        pokemon_type="fighting", weakness="psychic"),
    "official:48374": Definition("official:48374", "evolution", hp=140, retreat=1, copy_only=True,
        attack=Attack("ボルテージフィスト", 2, 130, typed_cost=("electric", "electric"), effect="voltage_fist"),
        pokemon_type="electric", weakness="fighting"),
    "official:50143": Definition("official:50143", "evolution", hp=180, retreat=3, copy_only=True,
        attack=Attack("はねかえす", 1, 60, typed_cost=("steel",), effect="opponent_switch"),
        extra_attacks=(Attack("メタリックハンマー", 4, 150, typed_cost=("steel", "steel", "steel", "none"), effect="metallic_hammer"),),
        pokemon_type="steel", weakness="fire", resistance="grass"),
    "official:49454": Definition("official:49454", "energy", energy_type="none", basic_energy=False),
    "official:49712": Definition("official:49712", "energy", energy_type="psychic", basic_energy=False),
})


def can_pay(state, pokemon, attack):
    if len(pokemon.attached) < attack.cost:
        return False
    available = [state.definition(card).energy_type for card in pokemon.attached]
    for symbol in attack.typed_cost:
        if symbol in ("none", "void"):
            continue
        if symbol not in available:
            return False
        available.remove(symbol)
    return True


def attack_damage(attacker, defender, amount):
    if attacker.pokemon_type is not None and attacker.pokemon_type == defender.weakness:
        amount *= 2
    if attacker.pokemon_type is not None and attacker.pokemon_type == defender.resistance:
        amount -= 30
    return max(0, amount)
