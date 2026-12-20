import contextlib
import io
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from math import comb

from poketcgsim.cli import main
from poketcgsim.simulation.probability import Model, compare, hypergeom, simulate, wilson_interval
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, content_hash, load_snapshot, read_json

ROOT = DEFAULT_SCHEMAS.parent
SEED = ROOT / "seed/dashboard.json"
FIXTURE = ROOT / "fixtures/exchange-v1.json"


class ProbabilityTests(unittest.TestCase):
    def test_hypergeometric_known_values(self):
        self.assertEqual(hypergeom(60, 1, 7, 1), Fraction(7, 60))
        self.assertEqual(hypergeom(60, 1, 6, 1), Fraction(1, 10))
        self.assertEqual(hypergeom(60, 4, 6, 4), Fraction(comb(56, 2), comb(60, 6)))
        self.assertEqual(hypergeom(60, 4, 7, 0), Fraction(comb(56, 7), comb(60, 7)))

    def test_joint_mass_and_prize_marginal_all_counts(self):
        for count in range(61):
            joint = Model(count).joint()
            self.assertEqual(sum(joint.values()), 1)
            for prize in range(7):
                self.assertEqual(sum(p for (h, s), p in joint.items() if s == prize),
                                 hypergeom(60, count, 6, prize))
            self.assertTrue(all(p == 0 or h + s <= count for (h, s), p in joint.items()))

    def test_single_basic_guaranteed(self):
        model = Model(1, 1, 1)
        self.assertEqual(model.mulligan_probability, Fraction(53, 60))
        self.assertEqual(model.joint()[1, 0], 1)
        result = compare(model, simulate(model, 1000, 42))
        self.assertEqual(result["opening_at_least_one"]["monte_carlo"], 1)
        self.assertEqual(result["prize_at_least_one"]["monte_carlo"], 0)

    def test_conditional_overlap_and_disjoint(self):
        for model in (Model(4, 8, 0), Model(4, 8, 2), Model(8, 8, 8), Model(60, 60, 60)):
            self.assertEqual(sum(model.joint().values()), 1)
            result = compare(model, simulate(model, 30000, 81))
            for key in ("opening_at_least_one", "prize_at_least_one", "all_copies_prized",
                        "mulligan_first_hand"):
                self.assertLess(result[key]["absolute_difference"], .02)
            self.assertLess(abs(result["expected_redraws"] - result["sampled_redraws_mean"]), .03)

    def test_reproducible_and_unknown_basics(self):
        model = Model(3)
        first = simulate(model, 1000, 7)
        self.assertEqual(first, simulate(model, 1000, 7))
        self.assertIsNone(compare(model, first)["mulligan_first_hand"])
        self.assertIsNone(compare(Model(0), simulate(Model(0), 10, 7))["all_copies_prized"])

    def test_invalid_parameters(self):
        for args in ((-1,), (61,), (5, 0, 0), (5, 58, 0), (4, 4, 5)):
            with self.assertRaises(ValueError):
                Model(*args)
        with self.assertRaises(ValueError):
            simulate(Model(4), 0, 42)
        self.assertEqual(wilson_interval(0, 100)[0], 0)
        self.assertEqual(wilson_interval(100, 100)[1], 1)


class SnapshotTests(unittest.TestCase):
    def test_actual_seed_and_fixture(self):
        snapshot = load_snapshot(SEED)
        self.assertEqual(snapshot, load_snapshot(FIXTURE))
        self.assertEqual(len(snapshot.decks), 6)
        self.assertTrue(all(d.size == 60 for d in snapshot.decks))
        self.assertEqual(snapshot.deck("rayquaza").version_id, "rayquaza-v1.0")
        self.assertEqual(len([d for d in snapshot.decks if d.status == "retired"]), 1)
        payload = read_json(SEED)
        self.assertEqual(sum(p["wins_a"] + p["wins_b"] for p in payload["historical_pair_totals"]) + len(payload["matches"]), 40)

    def with_document(self, document):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.json"
            path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
            return load_snapshot(path)

    def test_local_exchange_and_draft(self):
        payload = read_json(SEED)
        payload["inventory"] = [{"card_id": card["id"], "owned": None,
                                 "ordered": None, "held": None} for card in payload["cards"]]
        for deck in payload["decks"]:
            deck["family"] = None
            deck["version"]["content_hash"] = content_hash(deck["version"]["items"])
        payload["decks"][0]["version"]["status"] = "draft"
        document = {"schema_version": "1.1.0", "export_id": "test",
                    "created_at": "2026-12-20T00:00:00Z", "source": "dashboard-local",
                    "payload": payload, "content_hash": content_hash(payload)}
        snapshot = self.with_document(document)
        with self.assertRaises(ValueError):
            snapshot.deck("water").require_confirmed_sixty()
        self.assertEqual(snapshot.deck("rayquaza").size, 60)

    def test_tampered_hash_and_duplicate_cards(self):
        envelope = read_json(FIXTURE)
        envelope["payload"]["cards"][0]["name"] = "tampered"
        with self.assertRaisesRegex(ValueError, "ハッシュ"):
            self.with_document(envelope)
        payload = read_json(SEED)
        payload["cards"].append(payload["cards"][0])
        with self.assertRaisesRegex(ValueError, "重複"):
            self.with_document(payload)

    def test_duplicate_json_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.json"
            path.write_text('{"a":1,"a":2}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_snapshot(path)

    def test_cli_report_actual_decks(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["report", "--trials", "30000", "--seed", "81", "--json"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(len(report["results"]), 6)
        expected = {"water": 7, "old-water": 13, "slowking": 11, "lucario": 9,
                    "rayquaza": 15, "dragapult": 8}
        for deck in report["results"]:
            self.assertEqual(deck["copies"], expected[deck["deck_id"]])
            for key in ("opening_at_least_one", "prize_at_least_one"):
                self.assertLess(deck["metrics"][key]["absolute_difference"], .02)

    def test_cli_single_and_invalid_id(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["analyze", "--deck", "rayquaza", "--card-name", "シアノ",
                                   "--trials", "1000", "--json"]), 0)
        result = json.loads(output.getvalue())["results"][0]
        self.assertGreater(result["copies"], 0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["analyze", "--deck", "rayquaza", "--card-id", "unknown"]), 2)


if __name__ == "__main__":
    unittest.main()
