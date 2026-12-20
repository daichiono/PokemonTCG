import unittest
from dataclasses import replace
import json

from poketcgsim.domain.game import Action, Attack, Definition
from poketcgsim.rules.engine import start_game, legal_actions, apply_action, observe
from poketcgsim.replay.snapshot import save_state, load_state, state_hash, validate_state

DEFS = (Definition("test-basic", "basic", hp=50, retreat=1, attack=Attack("test", 1, 50, True)),
        Definition("test-evolution", "evolution", hp=100, evolves_from="test-basic", retreat=1),
        Definition("test-energy", "energy"))
DECK = ("test-basic",)*20 + ("test-evolution",)*15 + ("test-energy",)*25


def step(state, kind):
    action = next(a for a in legal_actions(state) if a.kind == kind)
    result, events = apply_action(state, action)
    validate_state(result)
    return result, events


def setup(seed=17):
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


class TestEngine(unittest.TestCase):
    def test_setup_and_determinism(self):
        s = setup()
        self.assertEqual(s, setup())
        self.assertEqual(s.turn, 1)
        self.assertEqual(tuple(len(b.prizes) for b in s.players), (6, 6))
        self.assertEqual(len(s.instances), 120)
        self.assertNotIn("attack", {a.kind for a in legal_actions(s)})
        self.assertNotIn("evolve", {a.kind for a in legal_actions(s)})
        self.assertEqual(s, load_state(save_state(s)))

    def test_attach_limit_and_illegal_atomic(self):
        s = setup()
        s, _ = step(s, "attach")
        before = state_hash(s)
        self.assertNotIn("attach", {a.kind for a in legal_actions(s)})
        with self.assertRaises(ValueError):
            apply_action(s, Action(1-s.current, "end_turn"))
        self.assertEqual(state_hash(s), before)

    def test_turn_evolution_and_retreat(self):
        s = setup()
        s, _ = step(s, "attach")
        if any(a.kind == "retreat" for a in legal_actions(s)):
            s, _ = step(s, "retreat")
            self.assertNotIn("retreat", {a.kind for a in legal_actions(s)})
        s, _ = step(s, "end_turn")
        self.assertNotIn("evolve", {a.kind for a in legal_actions(s)})
        s, _ = step(s, "end_turn")
        self.assertEqual(s.turn, 3)
        if any(a.kind == "evolve" for a in legal_actions(s)):
            action = next(a for a in legal_actions(s) if a.kind == "evolve")
            s, _ = apply_action(s, action)
            self.assertFalse(any(a.kind == "evolve" and a.target == action.target for a in legal_actions(s)))

    def test_rewind_coin_prize_and_promotion(self):
        for seed in range(50):
            s = setup(seed)
            s, _ = step(s, "end_turn")
            active = s.players[s.current].active.stack[0]
            attach = next((a for a in legal_actions(s) if a.kind == "attach" and a.target == active), None)
            if not attach:
                continue
            s, _ = apply_action(s, attach)
            attack = next(a for a in legal_actions(s) if a.kind == "attack")
            snapshot = save_state(s)
            after, events = apply_action(s, attack)
            self.assertEqual((after, events), apply_action(load_state(snapshot), attack))
            validate_state(after)
            if after.phase == "prize":
                selected = next(a for a in legal_actions(after) if a.kind == "prize")
                self.assertEqual(apply_action(after, selected), apply_action(load_state(save_state(after)), selected))
                after, _ = apply_action(after, selected)
                if after.phase == "promote":
                    after, _ = step(after, "promote")
                    self.assertEqual(after.phase, "main")
                return
        self.fail("no deterministic knockout found")

    def test_hidden_observation(self):
        s = setup()
        for player in (0, 1):
            observation = observe(s, player)
            opponent = observation["players"][1-player]
            self.assertIsNone(opponent["hand"])
            self.assertNotIn("deck", opponent)
            self.assertNotIn("prizes", opponent)
            self.assertNotIn("rng", observation)
            self.assertEqual(observation["players"][player]["hand"], s.players[player].hand)

    def test_deck_out(self):
        s = setup()
        opponent = 1-s.current
        board = s.players[opponent]
        s = s.board(opponent, replace(board, deck=(), discard=board.discard+board.deck))
        s, _ = step(s, "end_turn")
        self.assertEqual((s.phase, s.reason, s.winner), ("finished", "deck_out", 1-opponent))
        self.assertFalse(legal_actions(s))

    def test_invalid_cards_and_snapshot(self):
        with self.assertRaises(ValueError):
            start_game((DECK, ("unverified",)*60), DEFS, 1)
        with self.assertRaises(ValueError):
            start_game((DECK, ("test-energy",)*60), DEFS, 1)
        s = setup()
        raw = json.loads(save_state(s))
        raw["state"]["turn"] += 1
        with self.assertRaises(ValueError):
            load_state(json.dumps(raw))
        raw["schema"] = "unknown"
        with self.assertRaises(ValueError):
            load_state(json.dumps(raw))


if __name__ == "__main__":
    unittest.main()
