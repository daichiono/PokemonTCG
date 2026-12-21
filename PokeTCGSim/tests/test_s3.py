import unittest
from dataclasses import replace
from pathlib import Path

from poketcgsim.domain.game import Action, Definition
from poketcgsim.effects.catalog import trainer_definitions, coverage, EFFECTS
from poketcgsim.rules.engine import start_game, legal_actions, apply_action
from poketcgsim.replay.snapshot import save_state, load_state, validate_state
from poketcgsim.storage.snapshot import load_snapshot, DEFAULT_SCHEMAS

TRAINERS = trainer_definitions()
DEFS = (Definition("test-basic", "basic", hp=70, retreat=1),
        Definition("test-energy", "energy")) + TRAINERS
DECK = ("test-basic",)*20 + ("test-energy",)*(40-len(EFFECTS)) + tuple(f"official:{d.official_id}" for d in EFFECTS)


def step(state, kind, target=None):
    action = next(a for a in legal_actions(state) if a.kind == kind and
                  (target is None or a.target == target))
    result, events = apply_action(state, action)
    validate_state(result)
    assert (result, events) == apply_action(load_state(save_state(state)), action)
    return result, events


def scene(seed=42):
    s = start_game((DECK, DECK), DEFS, seed)
    while s.phase != "main":
        if s.phase == "setup_active":
            s, _ = step(s, "setup_active")
        elif s.phase == "setup_bench":
            if not s.players[s.current].bench and any(a.kind == "bench" for a in legal_actions(s)):
                s, _ = step(s, "bench")
            s, _ = step(s, "setup_done")
        else:
            s, _ = step(s, "bonus")
    return s


def give(state, owner, definition):
    board = state.players[owner]
    if any(state.definition(c).id == definition for c in board.hand):
        return state
    card = next((c for c in board.deck if state.definition(c).id == definition), None)
    if card:
        return state.board(owner, replace(board, hand=board.hand+(card,), deck=tuple(c for c in board.deck if c != card)))
    # Controlled scenario fixture: exchange a prize card with a deck card.
    card = next(c for c in board.prizes if state.definition(c).id == definition)
    return state.board(owner, replace(board, hand=board.hand+(card,), deck=board.deck[1:],
                                      prizes=tuple(board.deck[0] if c == card else c for c in board.prizes)))


def with_bench(state, owner):
    board = state.players[owner]
    if board.bench:
        return state
    card = next(c for c in board.deck if state.definition(c).kind == "basic")
    from poketcgsim.domain.game import Pokemon
    return state.board(owner, replace(board, deck=tuple(c for c in board.deck if c != card),
                                      bench=(Pokemon((card,)),)))


class TestEffects(unittest.TestCase):
    def test_slowking_copied_attacks_and_telepath_energy(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        from poketcgsim.simulation.official_match import compile_deck, available_definitions
        snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / "seed" / "dashboard.json")
        deck = compile_deck(snapshot.deck("slowking"))
        definitions = available_definitions()
        def scenario(copied):
            s = start_game((deck, deck), tuple(definitions[k] for k in sorted(set(deck))), 42)
            for actor in (0, 1):
                board = s.players[actor]
                cards = board.deck+board.hand
                base, king, reserve, reserve2, top = tuple(next(c for c in cards if s.definition(c).id == d)
                    for d in ("official:45977", "official:45978", "official:43400", "official:47847", copied))
                energy = tuple(c for c in cards if s.definition(c).id == "official:48307")[:2]
                rest = tuple(c for c in cards if c not in (base, king, reserve, reserve2, top)+energy)
                s = s.board(actor, replace(board, active=Pokemon((base, king), energy), bench=(Pokemon((reserve,)), Pokemon((reserve2,))),
                                           deck=(top,)+rest[6:], prizes=rest[:6], hand=()))
            return replace(s, turn=3, phase="main")
        s = scenario("official:45922")
        s, _ = step(s, "attack")
        self.assertEqual(s.phase, "inspiration_choice")
        s, _ = step(s, "copy_attack", "0")
        self.assertEqual(s.phase, "trifrost_targets")
        self.assertFalse(s.players[0].active.attached)
        for _ in range(3):
            s, _ = step(s, "trifrost_targets")
        self.assertEqual(s.phase, "bomb_prize")
        self.assertEqual(s.players[1].active.damage, 110)
        self.assertEqual(s.players[1].bench[-1].damage, 110)
        s = scenario("official:46402")
        s, _ = step(s, "attack")
        s, _ = step(s, "copy_attack", "1")
        self.assertEqual(s.phase, "bomb_prize")
        self.assertIsNone(s.players[0].active)
        self.assertIsNone(s.players[1].active)
        s = scenario("official:50143")
        s, _ = step(s, "attack")
        s, _ = step(s, "copy_attack", "1")
        self.assertEqual(s.phase, "metallic_choice")
        self.assertEqual(len(s.players[0].active.attached), 2)
        s, _ = step(s, "metallic_choice", "yes")
        self.assertIsNone(s.players[1].active)
        self.assertEqual(len(s.players[0].active.attached), 2)
        s = scenario("official:48374")
        s, _ = step(s, "attack")
        s, _ = step(s, "copy_attack", "0")
        s, _ = step(s, "voltage_choice", "yes")
        self.assertEqual(s.players[0].active.damage, 60)
        s = scenario("official:45922")
        board = s.players[0]
        telepath = next(c for c in board.deck if s.definition(c).id == "official:49712")
        s = s.board(0, replace(board, deck=tuple(c for c in board.deck if c != telepath), hand=(telepath,)))
        action = next(a for a in legal_actions(s) if a.kind == "attach" and a.target == s.players[0].active.stack[0])
        s, _ = apply_action(s, action)
        self.assertEqual(s.phase, "telepath_search")
        selected = next(a for a in legal_actions(s) if a.card)
        from poketcgsim.rules.engine import observe
        self.assertIn(selected.card, observe(s, 0)['visible_definitions'])
        self.assertNotIn(selected.card, observe(s, 1)['visible_definitions'])
        s, _ = apply_action(s, selected)
        self.assertTrue(any(p.stack[0] == selected.card for p in s.players[0].bench))

    def test_lucario_recipe_compiles_with_all_actual_printings(self):
        from poketcgsim.simulation.official_match import compile_deck, available_definitions
        snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / "seed" / "dashboard.json")
        deck = compile_deck(snapshot.deck("lucario"))
        self.assertEqual(len(deck), 60)
        definitions = available_definitions()
        state = start_game((deck, deck), tuple(definitions[key] for key in sorted(set(deck))), 42)
        self.assertEqual(len(state.instances), 120)
        self.assertEqual(state, load_state(save_state(state)))
        self.assertTrue(legal_actions(state))
        from poketcgsim.simulation.smoke import run_smoke
        result = run_smoke(state, seed=81)
        self.assertTrue(result["completed"])
        self.assertEqual(result, run_smoke(state, seed=81))

    def test_tool_hp_and_jamming_tower(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.effects.continuous import maximum_hp
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + TRAINERS
        deck = ("official:43761",)*4 + ("official:49653",)*4 + ("official:48300",)*1 + ("official:45791",)*4 + ("official:50752",)*47
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            active, bench, tool, stadium = tuple(next(c for c in cards if s.definition(c).id == d) for d in
                ("official:43761", "official:49653", "official:48300", "official:45791"))
            rest = tuple(c for c in cards if c not in (active, bench, tool, stadium))
            s = s.board(actor, replace(board, active=Pokemon((active,)), bench=(Pokemon((bench,)),),
                                       hand=(tool, stadium), deck=rest[6:], prizes=rest[:6]))
        s = replace(s, phase="main", turn=3)
        s, _ = step(s, "attach_tool", s.players[0].active.stack[0])
        self.assertEqual(maximum_hp(s, s.players[0].active), 170)
        board = s.players[0]
        s = s.board(0, replace(board, active=replace(board.active, damage=70)))
        s, _ = step(s, "stadium_play")
        self.assertIsNone(s.players[0].active)
        self.assertEqual(s.phase, "bomb_prize")
        self.assertTrue(any(s.definition(c).id == "official:48300" for c in s.players[0].discard))
        s, _ = step(s, "bomb_prize")
        s, _ = step(s, "bomb_promote")
        self.assertEqual((s.phase, s.current, s.turn), ("main", 0, 3))

    def test_unfair_stamp_and_gypso(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + TRAINERS
        deck = ("official:43761",)*4 + ("official:50912",)*4 + ("official:50160",)*4 + ("official:45640",)*1 + ("official:50752",)*47
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            base, lucario, gypso, stamp = tuple(next(c for c in cards if s.definition(c).id == d)
                for d in ("official:43761", "official:50912", "official:50160", "official:45640"))
            energy = tuple(c for c in cards if s.definition(c).id == "official:50752")[:2]
            rest = tuple(c for c in cards if c not in (base, lucario, gypso, stamp)+energy)
            s = s.board(actor, replace(board, active=Pokemon((base, lucario)), hand=(gypso, stamp), discard=energy,
                                       deck=rest[6:], prizes=rest[:6]))
        s = replace(s, phase="main", turn=3)
        self.assertFalse(any(a.kind == "unfair_stamp" for a in legal_actions(s)))
        board = s.players[0]
        s = s.board(0, replace(board, last_knockout_turn=2))
        self.assertTrue(any(a.kind == "unfair_stamp" for a in legal_actions(s)))
        s, _ = step(s, "gypso")
        for _ in range(2):
            action = next(a for a in legal_actions(s) if a.card)
            s, _ = apply_action(s, action)
        self.assertEqual(len(s.players[0].active.attached), 2)
        s, _ = step(s, "unfair_stamp")
        self.assertEqual(tuple(len(b.hand) for b in s.players), (5, 2))

    def test_lava_cave_pair_and_evolution_ability_suppression(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + TRAINERS
        deck = ("official:46779",)*4 + ("official:46780",)*4 + ("official:50411-left",)*2 + ("official:50411-right",)*2 + ("official:45939",)*4 + ("official:48307",)*44
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            base, dronchi, left, right, academy = tuple(next(c for c in cards if s.definition(c).id == d)
                for d in ("official:46779", "official:46780", "official:50411-left", "official:50411-right", "official:45939"))
            rest = tuple(c for c in cards if c not in (base, dronchi, left, right, academy))
            s = s.board(actor, replace(board, active=Pokemon((base, dronchi)), hand=(left, right, academy),
                                       deck=rest[6:], prizes=rest[:6]))
        s = replace(s, phase="main", turn=3)
        pairs = [a for a in legal_actions(s) if a.kind == "stadium_play" and a.payment]
        self.assertEqual(len(pairs), 1)
        s, _ = apply_action(s, pairs[0])
        pair = (s.stadium, s.stadium_partner)
        self.assertFalse(any(a.kind == "scouting_orders" for a in legal_actions(s)))
        self.assertEqual(s, load_state(save_state(s)))
        s, _ = step(s, "end_turn")
        self.assertFalse(any(a.kind == "scouting_orders" for a in legal_actions(s)))
        s, _ = step(s, "stadium_play")
        self.assertTrue(set(pair) <= set(s.players[0].discard))
        self.assertIsNone(s.stadium_partner)
        self.assertTrue(any(a.kind == "scouting_orders" for a in legal_actions(s)))

    def test_official_definition_matches_printed_metadata(self):
        import json
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        path = DEFAULT_SCHEMAS.parent / "rules" / "official-card-metadata.json"
        cards = {c["official_id"]: c for c in json.loads(path.read_text(encoding="utf-8"))["cards"]}
        for card_id, definition in OFFICIAL_DEFINITIONS.items():
            if definition.kind not in ("basic", "evolution"):
                continue
            card = cards[card_id.split(":")[1]]
            self.assertEqual((definition.hp, definition.retreat, definition.pokemon_type),
                             (card["hp"], card["retreat"], card["type"]), card_id)
            attacks = (definition.attack,) + definition.extra_attacks
            expected = [e for e in card["effects"] if e["kind"] == "ワザ"]
            self.assertEqual([(a.name, list(a.typed_cost)) for a in attacks],
                             [(e["name"], e["cost"]) for e in expected], card_id)

    def test_phantom_dive_defers_knockout_until_all_counters(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values())
        deck = ("official:46779",)*4 + ("official:46780",)*4 + ("official:48656",)*4 + ("official:49653",)*4 + ("official:50609",)*22 + ("official:48307",)*22
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            base, middle, dragon, bench_base, fire, psychic = tuple(next(c for c in cards if s.definition(c).id == d)
                for d in ("official:46779", "official:46780", "official:48656", "official:49653", "official:50609", "official:48307"))
            rest = tuple(c for c in cards if c not in (base, middle, dragon, bench_base, fire, psychic))
            s = s.board(actor, replace(board, active=Pokemon((base, middle, dragon), (fire, psychic), damage=120 if actor else 0),
                                       bench=(Pokemon((bench_base,), damage=20 if actor else 0),), deck=rest[6:], prizes=rest[:6], hand=()))
        s = replace(s, phase="main", turn=3)
        s, _ = step(s, "attack", "1")
        for _ in range(5):
            self.assertEqual(s.phase, "phantom_counters")
            self.assertIsNotNone(s.players[1].active)
            s, _ = step(s, "phantom_counters")
        s, _ = step(s, "phantom_counters")
        self.assertEqual(s.phase, "bomb_prize")
        self.assertIsNone(s.players[1].active)
        self.assertFalse(s.players[1].bench)
        self.assertEqual(s.pending, (3, 0))

    def test_rare_candy_and_runaway_draw(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + TRAINERS
        deck = ("official:45893",)*4 + ("official:46726",)*4 + ("official:48596",)*4 + ("official:47086",)*4 + ("official:45203",)*4 + ("official:44686",)*4 + ("official:48307",)*36
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            base, stage2, dunsparce, dudunsparce, candy = tuple(next(c for c in cards if s.definition(c).id == d)
                for d in ("official:45893", "official:48596", "official:47086", "official:45203", "official:44686"))
            rest = tuple(c for c in cards if c not in (base, stage2, dunsparce, dudunsparce, candy))
            s = s.board(actor, replace(board, active=Pokemon((base,)), bench=(Pokemon((dunsparce, dudunsparce)),),
                                       hand=(stage2, candy), deck=rest[6:], prizes=rest[:6]))
        s = replace(s, phase="main", turn=1)
        self.assertFalse(any(a.kind == "rare_candy" for a in legal_actions(s)))
        s = replace(s, turn=3)
        s, _ = step(s, "rare_candy")
        self.assertEqual(s.definition(s.players[0].active.stack[-1]).id, "official:48596")
        self.assertEqual(len(s.players[0].active.stack), 2)
        before = s.players[0].bench[0].stack
        s, _ = step(s, "runaway_draw")
        self.assertEqual(len(s.players[0].hand), 3)
        self.assertFalse(s.players[0].bench)
        self.assertTrue(set(before) <= set(s.players[0].deck))
        self.assertEqual(s, load_state(save_state(s)))

    def test_mighty_change_preserves_evolution_base_and_damage(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + TRAINERS
        deck = ("official:46705",)*4 + ("official:46706",)*4 + ("official:48932",)*4 + ("official:49653",)*4 + ("official:47858",)*4 + ("official:47905",)*40
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            base, palafin, ex, reserve, beach, energy = tuple(next(c for c in cards if s.definition(c).id == d)
                for d in ("official:46705", "official:46706", "official:48932", "official:49653", "official:47858", "official:47905"))
            rest = tuple(c for c in cards if c not in (base, palafin, ex, reserve, beach, energy))
            s = s.board(actor, replace(board, active=Pokemon((base, palafin), (energy,), damage=30), bench=(Pokemon((reserve,)),),
                                       deck=(ex,)+rest[6:], prizes=rest[:6], hand=(beach,)))
        s = replace(s, turn=3, phase="main")
        before = s.players[0].active
        s, _ = step(s, "stadium_play")
        s, _ = step(s, "surfing_beach")
        self.assertEqual(s.phase, "mighty_offer")
        s, _ = step(s, "mighty_accept")
        s, _ = step(s, "mighty_choice")
        after = s.players[0].bench[-1]
        self.assertEqual(after.stack[0], before.stack[0])
        self.assertEqual(s.definition(after.stack[-1]).id, "official:48932")
        self.assertEqual(after.damage, 30)
        self.assertEqual(after.attached, before.attached)
        self.assertIn(before.stack[-1], s.players[0].deck)
        self.assertFalse(any(a.kind == "surfing_beach" for a in legal_actions(s)))
        self.assertEqual(s, load_state(save_state(s)))

    def test_hikari_and_touko_distinct_search_groups(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + TRAINERS
        deck = ("official:45893",)*4 + ("official:46726",)*4 + ("official:48596",)*4 + ("official:50852",)*2 + ("official:49434",)*2 + ("official:48307",)*44
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            active = next(c for c in cards if s.definition(c).id == "official:45893")
            supporters = tuple(next(c for c in cards if s.definition(c).id == d) for d in ("official:50852", "official:49434"))
            rest = tuple(c for c in cards if c not in (active,)+supporters)
            # Keep one of each Pokemon stage in the searchable deck.
            prizes = tuple(c for c in rest if s.definition(c).kind == "energy")[:6]
            s = s.board(actor, replace(board, active=Pokemon((active,)), hand=supporters, prizes=prizes,
                                       deck=tuple(c for c in rest if c not in prizes)))
        s = replace(s, turn=3, phase="main")
        s, _ = step(s, "hikari")
        for d in ("official:45893", "official:46726", "official:48596"):
            action = next(a for a in legal_actions(s) if a.card and s.definition(a.card).id == d)
            s, _ = apply_action(s, action)
        self.assertEqual(s.phase, "main")
        self.assertEqual(len(s.players[0].hand), 4)
        s, _ = step(s, "end_turn")
        s, _ = step(s, "touko")
        action = next(a for a in legal_actions(s) if a.card and s.definition(a.card).kind == "energy")
        s, _ = apply_action(s, action)
        self.assertTrue(all(not a.card or s.definition(a.card).kind == "evolution" for a in legal_actions(s)))
        s, _ = step(s, "touko_search")
        self.assertEqual(s.phase, "main")
        validate_state(s)

    def test_wonder_patch_psychic_bench_and_basic_energy(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + TRAINERS
        deck = ("official:45893",)*4 + ("official:49653",)*4 + ("official:48299",)*4 + ("official:48307",)*24 + ("official:47905",)*24
        s = start_game((deck, deck), definitions, 42)
        board = s.players[0]
        cards = board.deck+board.hand
        active = next(c for c in cards if s.definition(c).id == "official:49653")
        target = next(c for c in cards if s.definition(c).id == "official:45893")
        energy = next(c for c in cards if s.definition(c).id == "official:48307")
        patch = next(c for c in cards if s.definition(c).id == "official:48299")
        rest = tuple(c for c in cards if c not in (active, target, energy, patch))
        s = s.board(0, replace(board, active=Pokemon((active,)), bench=(Pokemon((target,)),),
                               hand=(patch,), discard=(energy,), prizes=rest[:6], deck=rest[6:]))
        s = replace(s, phase="main", turn=3)
        action = next(a for a in legal_actions(s) if a.kind == "wonder_patch")
        self.assertEqual(action.target, target)
        s, _ = apply_action(s, action)
        self.assertEqual(s.players[0].bench[0].attached, (energy,))

    def test_mega_rayquaza_roar_and_storm(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        opponent = Definition("test-target", "basic", hp=300)
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + (opponent,)
        deck = ("official:50396",)*4 + ("test-target",)*4 + ("official:50609",)*26 + ("official:50610",)*26
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            ray = [c for c in cards if s.definition(c).id == "official:50396"]
            target = next(c for c in cards if s.definition(c).id == "test-target")
            fire = tuple(c for c in cards if s.definition(c).energy_type == "fire")[:2]
            electric = next(c for c in cards if s.definition(c).energy_type == "electric")
            used = (ray[0], ray[1], target, electric)+fire
            rest = tuple(c for c in cards if c not in used)
            s = s.board(actor, replace(board, active=Pokemon((ray[0] if actor == 0 else target,), fire+(electric,)),
                                       bench=(Pokemon((target if actor == 0 else ray[0],)),), hand=(ray[1],),
                                       deck=rest[6:], prizes=rest[:6]))
        s = replace(s, phase="main", turn=3)
        s, _ = step(s, "bench")
        self.assertEqual(s.phase, "roar_offer")
        s, _ = step(s, "roar_accept")
        action = next(a for a in legal_actions(s) if a.card)
        s, _ = apply_action(s, action)
        self.assertEqual(s.players[0].bench[-1].attached, (action.card,))
        s, _ = step(s, "attack")
        self.assertEqual(s.players[1].active.damage, 200)

    def test_mega_lucario_seeks_supporter_and_dancing_fist(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        opponent_ex = Definition("test-ex", "basic", hp=300, is_ex=True, prizes=2)
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + TRAINERS + (opponent_ex,)
        deck = ("official:43761",)*4 + ("official:50912",)*4 + ("official:50167",)*4 + ("official:50752",)*20 + ("official:50853",)*4 + ("test-ex",)*4 + ("official:49653",)*20
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            active_ids = ("official:43761", "official:50912") if actor == 0 else ("test-ex",)
            stack = tuple(next(c for c in cards if s.definition(c).id == d) for d in active_ids)
            energy = tuple(c for c in cards if s.definition(c).id == "official:50167")[:2] if actor == 0 else ()
            bench = next(c for c in cards if s.definition(c).id == "official:49653")
            rest = tuple(c for c in cards if c not in stack+energy+(bench,))
            s = s.board(actor, replace(board, active=Pokemon(stack, energy), bench=(Pokemon((bench,)),),
                                       deck=rest[6:], prizes=rest[:6], hand=()))
        s = replace(s, phase="main", turn=3)
        s, _ = step(s, "hadou_seeker")
        selected = next(a for a in legal_actions(s) if a.card)
        s, _ = apply_action(s, selected)
        self.assertIn(selected.card, s.players[0].hand)
        self.assertFalse(any(a.kind == "hadou_seeker" for a in legal_actions(s)))
        self.assertTrue(any(a.kind == "retreat" and not a.payment for a in legal_actions(s)))
        s, _ = step(s, "attack")
        self.assertEqual(s.players[1].active.damage, 240)

    def test_riolu_recoil_and_palafin_basic_lock(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        fighting = Definition("test-fighting", "energy", energy_type="fighting")
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + (fighting,)
        deck = ("official:43761",)*4 + ("official:46705",)*4 + ("official:47905",)*26 + (fighting.id,)*26
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            all_cards = board.deck+board.hand
            p = next(c for c in all_cards if s.definition(c).id == ("official:43761" if actor == 0 else "official:46705"))
            energy_type = "fighting" if actor == 0 else "water"
            energy = tuple(c for c in all_cards if s.definition(c).energy_type == energy_type)[:2]
            rest = tuple(c for c in all_cards if c not in (p,)+energy)
            s = s.board(actor, replace(board, active=Pokemon((p,), energy), deck=rest[6:], hand=(), prizes=rest[:6]))
        s = replace(s, turn=3, phase="main")
        s, events = step(s, "attack", "1")
        self.assertEqual(s.players[0].active.damage, 20)
        self.assertEqual(s.players[1].active.damage, 50)
        self.assertEqual(s.current, 1)
        self.assertTrue(any(e.kind == "recoil" for e in events))
        s, _ = step(s, "attack")
        self.assertEqual(s.players[1].active.attack_lock_turn, 6)
        s, _ = step(s, "end_turn")
        self.assertFalse(any(a.kind == "attack" for a in legal_actions(s)))

    def test_official_cursed_bomb_definition_and_revival(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values())
        deck = ("official:45893",)*4 + ("official:46726",)*4 + ("official:48596",)*4 + ("official:49653",)*4 + ("official:48307",)*44
        s = start_game((deck, deck), definitions, 42)
        for actor in (0, 1):
            board = s.players[actor]
            cards = board.deck+board.hand
            basic = next(c for c in cards if s.definition(c).id == "official:45893")
            reserve = tuple(c for c in cards if c != basic and s.definition(c).id == "official:45893")
            other = next(c for c in cards if s.definition(c).id == "official:49653")
            energy = next(c for c in cards if s.definition(c).id == "official:48307")
            rest = tuple(c for c in cards if c not in (basic, other, energy)+reserve)
            s = s.board(actor, replace(board, active=Pokemon((basic,), (energy,)), bench=(Pokemon((other,)),),
                                       discard=reserve, deck=rest[6:], prizes=rest[:6], hand=()))
        s = replace(s, phase="main", turn=3)
        s, _ = step(s, "attack")
        self.assertEqual(s.phase, "revive_duskull")
        for _ in range(3):
            action = next(a for a in legal_actions(s) if a.card)
            s, _ = apply_action(s, action)
            validate_state(s)
        self.assertEqual(len(s.players[0].bench), 4)
        self.assertEqual(s.current, 1)
        # An official Dusclops in play may use its bomb without an energy cost.
        board = s.players[1]
        evolution = next(c for c in board.deck if s.definition(c).id == "official:46726")
        s = s.board(1, replace(board, active=replace(board.active, stack=board.active.stack+(evolution,)),
                               deck=tuple(c for c in board.deck if c != evolution)))
        target = s.players[0].bench[0].stack[0]
        s, _ = step(s, "bomb", target)
        self.assertEqual(s.players[0].bench[0].damage, 50)
        self.assertIsNone(s.players[1].active)
        validate_state(s)
        turn = s.turn
        self.assertEqual(s.current, 0)
        s, _ = step(s, "bomb_prize")
        self.assertEqual(s.current, 1)
        s, _ = step(s, "bomb_promote")
        self.assertEqual((s.phase, s.current, s.turn), ("main", 1, turn))
        self.assertTrue(any(a.kind == "end_turn" for a in legal_actions(s)))

    def test_official_dronchi_scouting_orders(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
        from poketcgsim.domain.game import Pokemon
        from poketcgsim.rules.engine import observe
        definitions = tuple(OFFICIAL_DEFINITIONS.values())
        deck = ("official:46779",)*4 + ("official:46780",)*4 + ("official:49653",)*4 + ("official:50609",)*24 + ("official:48307",)*24
        s = start_game((deck, deck), definitions, 42)
        # Construct a deterministic mid-game scenario from the shuffled instances.
        for player in (0, 1):
            board = s.players[player]
            cards = board.deck+board.hand
            basic = next(c for c in cards if s.definition(c).id == "official:46779")
            evolution = next(c for c in cards if s.definition(c).id == "official:46780")
            rest = tuple(c for c in cards if c not in (basic, evolution))
            s = s.board(player, replace(board, active=Pokemon((basic, evolution)), deck=rest[6:], prizes=rest[:6], hand=()))
        s = replace(s, phase="main", turn=3)
        before = s.players[0].deck
        s, _ = step(s, "scouting_orders")
        self.assertEqual({a.card for a in legal_actions(s)}, set(before[:2]))
        self.assertTrue(set(before[:2]).isdisjoint(observe(s, 1)["visible_definitions"]))
        action = next(a for a in legal_actions(s) if a.card == before[1])
        s, _ = apply_action(s, action)
        self.assertEqual(s.players[0].hand, (before[1],))
        self.assertEqual(s.players[0].deck[-1], before[0])
        self.assertFalse(any(a.kind == "scouting_orders" for a in legal_actions(s)))
        self.assertEqual(s, load_state(save_state(s)))

    def test_verified_printings_and_typed_attacks(self):
        from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS, can_pay, attack_damage
        from poketcgsim.domain.game import Pokemon
        definitions = tuple(OFFICIAL_DEFINITIONS.values()) + TRAINERS
        deck = ("official:46779",)*4 + ("official:49653",)*4 + ("official:50609",)*24 + ("official:48307",)*24 + ("official:50843",)*4
        state = start_game((deck, deck), definitions, 42)
        self.assertEqual(state, load_state(save_state(state)))
        card = next(i.id for i in state.instances if i.owner == 0 and i.definition_id == "official:46779")
        fire = next(i.id for i in state.instances if i.owner == 0 and i.definition_id == "official:50609")
        psychic = next(i.id for i in state.instances if i.owner == 0 and i.definition_id == "official:48307")
        pokemon = Pokemon((card,), (fire, psychic))
        definition = state.definition(card)
        self.assertTrue(can_pay(state, pokemon, definition.extra_attacks[0]))
        self.assertFalse(can_pay(state, replace(pokemon, attached=(fire,)), definition.attack))
        water = OFFICIAL_DEFINITIONS["official:49653"]
        electric = replace(definition, pokemon_type="electric")
        self.assertEqual(attack_damage(electric, water, 40), 80)
        with self.assertRaises(ValueError):
            start_game((deck, deck), tuple(replace(d, hp=80) if d.id == definition.id else d for d in definitions), 42)
    def test_official_refs_and_typed_energy_searches(self):
        from poketcgsim.storage.official_decks import ROSTER, load_reference
        snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / "seed" / "dashboard.json")
        self.assertEqual(sum(load_reference(snapshot.deck(d))["total"] for d in ROSTER), 300)
        s = scene()
        # Give the synthetic energy cards explicit different types for this scenario.
        electric = Definition("test-electric", "energy", energy_type="electric")
        energy_ids = [i.id for i in s.instances if i.definition_id == "test-energy"]
        selected = set(energy_ids[::2])
        s = replace(s, definitions=tuple(replace(d, energy_type="fire") if d.id == "test-energy" else d
                                         for d in s.definitions)+(electric,),
                    instances=tuple(replace(i, definition_id=electric.id) if i.id in selected else i for i in s.instances))
        s = give(s, 0, "official:50402")
        s, _ = step(s, "lantern")
        first = next(a for a in legal_actions(s) if a.card)
        s, _ = apply_action(s, first)
        second = next(a for a in legal_actions(s) if a.card)
        self.assertNotEqual(s.definition(first.card).energy_type, s.definition(second.card).energy_type)
        s, _ = apply_action(s, second)
        self.assertIn(first.card, s.players[0].hand)
        self.assertIn(second.card, s.players[0].hand)
        validate_state(s)
        s, _ = step(s, "end_turn")
        s = give(s, 1, "official:46171")
        s, _ = step(s, "akamatsu")
        s, _ = step(s, "akamatsu_search")
        s, _ = step(s, "akamatsu_search")
        self.assertEqual(s.phase, "akamatsu_attach")
        s, _ = step(s, "akamatsu_attach")
        self.assertEqual(s.phase, "main")

    def test_cipher_order_and_prime_switch(self):
        from poketcgsim.rules.engine import observe
        s, _ = step(scene(), "end_turn")
        s = with_bench(with_bench(give(give(s, 1, "official:46826"), 1, "official:46809"), 1), 0)
        s, _ = step(s, "cipher")
        first = next(a for a in legal_actions(s) if a.kind == "cipher_search")
        s, _ = apply_action(s, first)
        self.assertEqual(s, load_state(save_state(s)))
        self.assertFalse(any(a.card == first.card for a in legal_actions(s)))
        self.assertNotIn(first.card, observe(s, 0)["visible_definitions"])
        second = next(a for a in legal_actions(s) if a.kind == "cipher_search")
        s, _ = apply_action(s, second)
        self.assertEqual(s.players[1].deck[:2], (first.card, second.card))
        target = s.players[0].bench[0].stack[0]
        s, _ = step(s, "prime", target)
        self.assertEqual(s.players[0].active.stack[0], target)
        self.assertEqual(s.phase, "prime_switch")
        s, _ = step(s, "prime_switch")
        self.assertEqual(s.phase, "main")

    def test_matchup_readiness_all_ten(self):
        from poketcgsim.simulation.readiness import matchup_readiness
        from poketcgsim.simulation.official_match import start_official_match
        from poketcgsim.simulation.smoke import run_matchup_matrix
        snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / "seed" / "dashboard.json")
        report = matchup_readiness(snapshot)
        self.assertEqual(report["required_matchups"], 10)
        self.assertEqual(len(report["matchups"]), 10)
        self.assertEqual(report["successful_matchups"], 0)
        self.assertTrue(all("old-water" not in m["decks"] for m in report["matchups"]))
        for matchup in report["matchups"]:
            if matchup["status"] == "blocked":
                with self.assertRaisesRegex(ValueError, "未実装カード"):
                    start_official_match(snapshot, *matchup["decks"], seed=42)
            else:
                self.assertEqual(len(start_official_match(snapshot, *matchup["decks"], seed=42).instances), 120)
        tested = run_matchup_matrix(snapshot)
        self.assertEqual(tested["successful_matchups"], 10)
        self.assertTrue(all(m["played"] == 2 for m in tested["matchups"]))
        pair = next(m for m in tested["matchups"] if set(m["decks"]) == {"water", "lucario"})
        self.assertEqual(pair["status"], "passed")
        self.assertEqual(pair["played"], 2)

    def test_pokepad_and_red_card(self):
        s = give(give(scene(), 0, "official:50070"), 0, "official:50156")
        s, _ = step(s, "pokepad")
        eligible = next(a for a in legal_actions(s) if a.card)
        s, _ = apply_action(s, eligible)
        self.assertIn(eligible.card, s.players[0].hand)
        self.assertFalse(any(a.kind == "red_card" for a in legal_actions(s)))
        other = s.players[1]
        s = s.board(1, replace(other, prizes=other.prizes[:3], hand=other.hand+other.prizes[3:]))
        first_three = other.deck[:3]
        s, _ = step(s, "red_card")
        self.assertEqual(s.players[1].hand, first_three)
        validate_state(s)
    def test_switch_ignores_retreat_and_clears_status(self):
        s = with_bench(give(scene(), 0, "official:48508"), 0)
        board = s.players[0]
        s = s.board(0, replace(board, retreated=True, active=replace(board.active, conditions=("sleep",))))
        original = s.players[0].active.stack[0]
        s, _ = step(s, "switch")
        self.assertTrue(s.players[0].retreated)
        old = next(p for p in s.players[0].bench if p.stack[0] == original)
        self.assertEqual(old.conditions, ())

    def test_boss_and_supporter_first_turn(self):
        s = give(scene(), 0, "official:42900")
        self.assertFalse(any(a.kind == "boss" for a in legal_actions(s)))
        s, _ = step(s, "end_turn")
        s = with_bench(give(give(s, 1, "official:42900"), 1, "official:31446"), 0)
        s, _ = step(s, "boss")
        self.assertFalse(any(a.kind in ("boss", "judge") for a in legal_actions(s)))
        self.assertTrue(s.players[1].supporter_used)

    def test_hammer_both_outcomes_and_bench(self):
        outcomes = set()
        for seed in range(100):
            s = with_bench(give(scene(seed), 0, "official:37514"), 1)
            other = s.players[1]
            energy = next(c for c in other.deck if s.definition(c).kind == "energy")
            target = replace(other.bench[0], attached=(energy,))
            s = s.board(1, replace(other, deck=tuple(c for c in other.deck if c != energy),
                                   bench=(target,)+other.bench[1:]))
            s, events = step(s, "hammer")
            heads = next(e.value for e in events if e.kind == "coin")
            outcomes.add(heads)
            if heads:
                self.assertEqual(s.phase, "hammer_target")
                self.assertTrue(all(a.kind == "hammer_target" for a in legal_actions(s)))
                s, _ = step(s, "hammer_target", target.stack[0])
                self.assertIn(energy, s.players[1].discard)
            else:
                self.assertIn(energy, s.players[1].bench[0].attached)
            if outcomes == {0, 1}:
                break
        self.assertEqual(outcomes, {0, 1})

    def test_ultra_ball_cost_search_shuffle_and_fail(self):
        s = give(scene(), 0, "official:43106")
        before = len(s.players[0].hand)
        s, _ = step(s, "ultra_ball")
        self.assertEqual(len(s.players[0].hand), before-3)
        self.assertEqual(s.phase, "ultra_search")
        self.assertTrue(all(a.kind == "ultra_search" for a in legal_actions(s)))
        s2, _ = step(s, "ultra_search")
        self.assertEqual(len(s2.players[0].hand), before-2)
        action = next(a for a in legal_actions(s) if a.card is None)
        after, _ = apply_action(s, action)
        validate_state(after)
        self.assertEqual(len(after.players[0].hand), before-3)

    def test_stretcher_and_academy(self):
        s = give(give(scene(), 0, "official:46660"), 0, "official:45939")
        board = s.players[0]
        energy = next(c for c in board.deck if s.definition(c).kind == "energy")
        s = s.board(0, replace(board, deck=tuple(c for c in board.deck if c != energy),
                               discard=board.discard+(energy,)))
        s, _ = step(s, "stretcher", energy)
        self.assertIn(energy, s.players[0].hand)
        stadium = next(a for a in legal_actions(s) if a.kind == "stadium_play" and s.definition(a.card).id == "official:45939")
        s, _ = apply_action(s, stadium)
        self.assertIsNotNone(s.stadium)
        action = next(a for a in legal_actions(s) if a.kind == "academy")
        before = s.players[0].deck
        s, _ = apply_action(s, action)
        self.assertEqual(s.players[0].deck, (action.card,)+before)
        self.assertFalse(any(a.kind == "academy" for a in legal_actions(s)))
        validate_state(s)
        self.assertEqual(s, load_state(save_state(s)))

    def test_judge_and_coverage(self):
        s, _ = step(scene(), "end_turn")
        s = give(s, 1, "official:31446")
        s, _ = step(s, "judge")
        self.assertEqual(tuple(len(b.hand) for b in s.players), (4, 4))
        rows = coverage(load_snapshot(DEFAULT_SCHEMAS.parent / "seed" / "dashboard.json"))
        self.assertEqual(len(rows), 6)
        self.assertEqual(sum(d["complete_match_supported"] for d in rows), 5)
        self.assertFalse(next(d for d in rows if d["deck_id"] == "old-water")["complete_match_supported"])
        with self.assertRaises(ValueError):
            start_game((DECK, DECK), DEFS + (Definition("official:123", "goods"),), 42)
        with self.assertRaises(ValueError):
            start_game((DECK, DECK), tuple(d for d in DEFS if d.id != "official:48508")
                       + (Definition("official:48508", "basic", hp=100),), 42)

    def test_poffin_capacity_and_lillie(self):
        s = give(scene(), 0, "official:47726")
        s, _ = step(s, "poffin")
        initial = len(s.players[0].bench)
        s, _ = step(s, "poffin_search")
        s, _ = step(s, "poffin_search")
        self.assertEqual(len(s.players[0].bench), initial+2)
        self.assertEqual(s.phase, "main")
        s, _ = step(s, "end_turn")
        s = give(s, 1, "official:50855")
        s, _ = step(s, "lillie")
        self.assertEqual(len(s.players[1].hand), 8)

    def test_cyan_and_energy_switch(self):
        s, _ = step(scene(), "end_turn")
        # Explicit fixture metadata; never assigned to an actual recipe card.
        s = replace(s, definitions=tuple(replace(d, is_ex=True) if d.id == "test-basic" else d
                                         for d in s.definitions))
        s = with_bench(give(give(s, 1, "official:46650"), 1, "official:37537"), 1)
        s, _ = step(s, "cyan")
        before = len(s.players[1].hand)
        for _ in range(3):
            s, _ = step(s, "cyan_search")
        self.assertEqual(len(s.players[1].hand), before+3)
        board = s.players[1]
        energy = next(c for c in board.deck if s.definition(c).kind == "energy")
        s = s.board(1, replace(board, deck=tuple(c for c in board.deck if c != energy),
                               active=replace(board.active, attached=(energy,))))
        s, _ = step(s, "energy_switch", board.bench[0].stack[0])
        self.assertIn(energy, s.players[1].bench[0].attached)
        self.assertNotIn(energy, s.players[1].active.attached)

    def test_cursed_bomb_simultaneous_last_prize(self):
        for own_bench, other_bench, winner in ((True, True, None), (True, False, 0),
                                               (False, True, 1), (False, False, None)):
            s = with_bench(with_bench(scene(), 0), 1)
            source = s.players[0].active.stack[0]
            s = replace(s, definitions=s.definitions+(Definition("test-bomb-5", "basic", hp=90),),
                        instances=tuple(replace(i, definition_id="test-bomb-5") if i.id == source else i
                                        for i in s.instances))
            for actor, keep in ((0, own_bench), (1, other_bench)):
                board = s.players[actor]
                removed = () if keep else tuple(c for p in board.bench for c in p.stack+p.attached)
                s = s.board(actor, replace(board, prizes=board.prizes[:1],
                                           discard=board.discard+board.prizes[1:]+removed,
                                           bench=board.bench if keep else (),
                                           active=replace(board.active, damage=20) if actor == 1 else board.active))
            s, _ = step(s, "bomb", s.players[1].active.stack[0])
            self.assertIsNone(s.players[0].active)
            self.assertIsNone(s.players[1].active)
            s, _ = step(s, "bomb_prize")
            s, _ = step(s, "bomb_prize")
            self.assertEqual((s.phase, s.winner), ("finished", winner))


if __name__ == "__main__":
    unittest.main()
