#!/usr/bin/env python3
"""Tests for the free AAFCO compliance kit.

    python3 tests/test_petfood_kit.py

Four groups:

  1. Reference labels — five guaranteed analyses whose dry matter figures,
     calories, carbohydrate and profile checks are printed by FeedDocket's own
     engine (https://feeddocket.pages.dev/). The expectations below come from
     that engine, so a change here that moves a number is visible.

  2. The rules — as fed to dry matter and back, ash flagged rather than zeroed,
     impossible analyses refused, the two bases on which a profile minimum is
     stated, and the PF5 total carbohydrate line.

  3. The 51-state data — every jurisdiction present and sourced, the CSV and
     the JSON saying the same thing, and the page carrying the same snapshot.

  4. The page and the CLI — index.html's JavaScript reproduces the Python for
     all five labels (through QuickJS when installed), and the commands in the
     README work.
"""

import csv
import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import petfood_kit as K  # noqa: E402

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover
    quickjs = None


# Printed by the FeedDocket engine for the same five labels
# (app/carb_calc.js CARB.PRESETS, run 2026-12-12). "unit" is kcal per cup/can.
REFERENCE = {
    "dry": {
        "dry_matter": {"protein": 28.9, "fat": 16.7, "crude_fiber": 3.3, "ash": 7.8, "nfe": 43.3},
        "kcal_100g": 355, "kcal_kg": 3550, "kcal_kg_dm": 3940, "kcal_unit": 391,
        "carb": {"as_fed": 39.0, "dry": 43.3, "per_100kcal": 11.0, "per_1000kcal": 110,
                 "share": 38.5, "band": "moderate", "total": 42.0},
        "checks": [("protein", 28.9, 18.0, "dry_matter"), ("fat", 16.7, 5.5, "dry_matter")],
    },
    "wet": {
        "dry_matter": {"protein": 40.9, "fat": 27.3, "crude_fiber": 3.2, "ash": 9.1, "nfe": 19.5},
        "kcal_100g": 98, "kcal_kg": 980, "kcal_kg_dm": 4430, "kcal_unit": 83,
        "carb": {"as_fed": 4.3, "dry": 19.5, "per_100kcal": 4.4, "per_1000kcal": 44,
                 "share": 15.4, "band": "low", "total": 5.0},
        "checks": [("protein", 40.9, 19.9, "energy"), ("fat", 27.3, 6.1, "energy")],
    },
    "grainfree": {
        "dry_matter": {"protein": 35.6, "fat": 20.0, "crude_fiber": 5.6, "ash": 8.9, "nfe": 30.0},
        "kcal_100g": 360, "kcal_kg": 3600, "kcal_kg_dm": 3990, "kcal_unit": 395,
        "carb": {"as_fed": 27.0, "dry": 30.0, "per_100kcal": 7.5, "per_1000kcal": 75,
                 "share": 26.3, "band": "low", "total": 32.0},
        "checks": [("protein", 35.6, 18.0, "dry_matter"), ("fat", 20.0, 5.5, "dry_matter")],
    },
    "weight": {
        "dry_matter": {"protein": 27.8, "fat": 10.0, "crude_fiber": 11.1, "ash": 7.8, "nfe": 43.3},
        "kcal_100g": 301, "kcal_kg": 3010, "kcal_kg_dm": 3340, "kcal_unit": 285,
        "carb": {"as_fed": 39.0, "dry": 43.3, "per_100kcal": 13.0, "per_1000kcal": 130,
                 "share": 45.4, "band": "high", "total": 49.0},
        "checks": [("protein", 27.8, 18.0, "dry_matter"), ("fat", 10.0, 5.5, "dry_matter")],
    },
    "homecooked": {
        "dry_matter": {"protein": 35.7, "fat": 17.9, "crude_fiber": 3.6, "ash": 5.4, "nfe": 37.5},
        "kcal_100g": 114, "kcal_kg": 1140, "kcal_kg_dm": 4080, "kcal_unit": 171,
        "carb": {"as_fed": 10.5, "dry": 37.5, "per_100kcal": 9.2, "per_1000kcal": 92,
                 "share": 32.2, "band": "moderate", "total": 11.5},
        "checks": [("protein", 35.7, 18.4, "energy"), ("fat", 17.9, 5.6, "energy")],
    },
}


def run_preset(key):
    spec = K.PRESETS[key]
    return K.analyse(spec["protein"], spec["fat"], spec["fiber"], spec["moisture"], spec["ash"],
                     profile=spec["profile"], unit_grams=spec["unit_grams"], unit_name=spec["unit"])


class TestReferenceLabels(unittest.TestCase):
    """Five labels, reproduced against the engine to the displayed digit."""

    def test_dry_matter_basis(self):
        for key, expected in REFERENCE.items():
            with self.subTest(label=key):
                result = run_preset(key)
                for nutrient, value in expected["dry_matter"].items():
                    self.assertAlmostEqual(result["dry_matter"][nutrient], value, delta=0.05,
                                           msg="%s %s" % (key, nutrient))

    def test_calories(self):
        for key, expected in REFERENCE.items():
            with self.subTest(label=key):
                energy = run_preset(key)["energy"]
                self.assertEqual(energy["kcal_per_kg"], expected["kcal_kg"])
                self.assertEqual(energy["kcal_per_kg_dm"], expected["kcal_kg_dm"])
                self.assertEqual(energy["kcal_per_unit"], expected["kcal_unit"])
                self.assertAlmostEqual(energy["kcal_per_100g"], expected["kcal_100g"], delta=0.5)

    def test_carbohydrate(self):
        for key, expected in REFERENCE.items():
            with self.subTest(label=key):
                carb = run_preset(key)["carbohydrate"]
                self.assertAlmostEqual(carb["as_fed_pct"], expected["carb"]["as_fed"], delta=0.01)
                self.assertAlmostEqual(carb["dry_matter_pct"], expected["carb"]["dry"], delta=0.05)
                self.assertAlmostEqual(carb["g_per_100kcal"], expected["carb"]["per_100kcal"], delta=0.05)
                self.assertEqual(carb["g_per_1000kcal"], expected["carb"]["per_1000kcal"])
                self.assertAlmostEqual(carb["kcal_share_pct"], expected["carb"]["share"], delta=0.05)
                self.assertEqual(carb["band"], expected["carb"]["band"])
                self.assertAlmostEqual(carb["total_carbohydrate_max_pct"], expected["carb"]["total"], delta=0.05)

    def test_profile_checks(self):
        for key, expected in REFERENCE.items():
            with self.subTest(label=key):
                result = run_preset(key)
                rows = result["profile"]["checks"]
                self.assertEqual(len(rows), 2)
                for row, (nutrient, actual, required, binding) in zip(rows, expected["checks"]):
                    self.assertEqual(row["nutrient"], nutrient)
                    self.assertAlmostEqual(row["actual_dm"], actual, delta=0.05)
                    self.assertAlmostEqual(row["required_dm"], required, delta=0.05)
                    self.assertEqual(row["binding"], binding)
                    self.assertTrue(row["pass"])
                self.assertTrue(result["profile"]["pass"])

    def test_reference_dry_label_energy_steps(self):
        result = run_preset("dry")
        steps = result["energy"]["steps_per_100g"]
        self.assertAlmostEqual(steps["protein"], 91.0, places=2)
        self.assertAlmostEqual(steps["fat"], 127.5, places=2)
        self.assertAlmostEqual(steps["carbohydrate"], 136.5, places=2)
        self.assertAlmostEqual(sum(steps.values()), result["energy"]["kcal_per_100g"], delta=0.01)


class TestRules(unittest.TestCase):
    """What the label rules actually say, in behaviour."""

    def test_dry_matter_conversion_both_ways(self):
        as_fed = K.analyse(26, 15, 3, 10, 7)
        dry = K.analyse(as_fed["dry_matter"]["protein"], as_fed["dry_matter"]["fat"],
                        as_fed["dry_matter"]["crude_fiber"], 10, as_fed["dry_matter"]["ash"],
                        basis="dry_matter")
        self.assertAlmostEqual(dry["as_fed"]["protein"], 26.0, delta=0.01)
        self.assertAlmostEqual(dry["energy"]["kcal_per_kg"], as_fed["energy"]["kcal_per_kg"], delta=10)

    def test_missing_ash_is_flagged_and_reads_high(self):
        without = K.analyse(26, 15, 3, 10, None)
        with_ash = K.analyse(26, 15, 3, 10, 7)
        self.assertTrue(without["ash_missing"])
        self.assertTrue(any("ash was not supplied" in w for w in without["warnings"]))
        self.assertGreater(without["carbohydrate"]["as_fed_pct"], with_ash["carbohydrate"]["as_fed_pct"])
        self.assertAlmostEqual(without["carbohydrate"]["as_fed_pct"], 46.0, places=2)  # 100-26-15-3-10

    def test_moisture_at_or_above_100_is_refused(self):
        with self.assertRaises(ValueError):
            K.analyse(10, 5, 1, 100, 2)

    def test_impossible_analysis_is_refused_not_clamped(self):
        with self.assertRaises(ValueError):
            K.analyse(60, 40, 5, 0, 10)   # adds up to 115%: NFE would be negative

    def test_unknown_profile_is_refused(self):
        with self.assertRaises(ValueError):
            K.analyse(26, 15, 3, 10, 7, profile="dog_olympic")

    def test_a_formula_below_the_profile_is_reported(self):
        result = K.analyse(16, 4, 3, 10, 7, profile="dog_adult")
        self.assertFalse(result["profile"]["pass"])
        protein = result["profile"]["checks"][0]
        self.assertFalse(protein["pass"])
        self.assertTrue(any("intermittent or supplemental feeding" in w for w in result["warnings"]))

    def test_energy_density_can_raise_the_minimum(self):
        # A 4,800 kcal/kg food needs more protein per 1,000 kcal than a 3,400 kcal/kg one.
        low = K.analyse(20, 8, 3, 10, 6, profile="dog_adult")
        high = K.analyse(20, 20, 1, 5, 4, profile="dog_adult")
        self.assertGreater(high["energy"]["kcal_per_kg_dm"], low["energy"]["kcal_per_kg_dm"])
        self.assertEqual(high["profile"]["checks"][0]["binding"], "energy")
        self.assertGreater(high["profile"]["checks"][0]["required_dm"],
                           low["profile"]["checks"][0]["required_dm"])

    def test_profile_minimums_are_the_2016_figures(self):
        self.assertEqual(K.PROFILES["dog_adult"]["dm"]["protein"], 18.0)
        self.assertEqual(K.PROFILES["dog_growth"]["dm"]["protein"], 22.5)
        self.assertEqual(K.PROFILES["cat_adult"]["dm"]["protein"], 26.0)
        self.assertEqual(K.PROFILES["cat_growth"]["dm"]["protein"], 30.0)
        self.assertEqual(K.PROFILES["cat_adult"]["per_1000kcal"]["protein"], 65.0)

    def test_total_carbohydrate_counts_the_fiber(self):
        result = K.analyse(26, 15, 3, 10, 7)
        self.assertAlmostEqual(result["carbohydrate"]["total_carbohydrate_max_pct"],
                               result["carbohydrate"]["as_fed_pct"] + 3.0, places=2)

    def test_label_rounding_pad_is_added(self):
        plain = K.analyse(26, 15, 3, 10, 7)
        padded = K.analyse(26, 15, 3, 10, 7, guarantee_margin=0.5)
        self.assertAlmostEqual(padded["carbohydrate"]["total_carbohydrate_max_pct"],
                               plain["carbohydrate"]["total_carbohydrate_max_pct"] + 0.5, places=2)

    def test_kcal_per_unit_needs_the_weight_of_one_unit(self):
        no_unit = K.analyse(26, 15, 3, 10, 7)
        self.assertIsNone(no_unit["energy"]["kcal_per_unit"])
        self.assertTrue(any("kcal/kg is not kcal/cup" in w for w in no_unit["warnings"]))
        with_unit = K.analyse(26, 15, 3, 10, 7, unit_grams=110)
        self.assertEqual(with_unit["energy"]["kcal_per_unit"], 391)

    def test_label_blocks_carry_the_guarantees(self):
        blocks = K.label_lines(K.analyse(26, 15, 3, 10, 7, unit_grams=110))
        text = "\n".join(blocks["ga"] + blocks["pf5"])
        self.assertIn("Crude Protein (min) 26%", text)
        self.assertIn("Moisture (max) 10%", text)
        self.assertIn("Total Carbohydrate", text)
        self.assertIn("1 cup = 110 g", text)


class TestStateData(unittest.TestCase):
    """51 jurisdictions, each with a source, and the CSV agreeing with the JSON."""

    def setUp(self):
        self.data = json.loads((ROOT / "state_rules.json").read_text(encoding="utf-8"))

    def test_all_fifty_one_jurisdictions(self):
        self.assertEqual(self.data["jurisdictions"], 51)
        self.assertEqual(len(self.data["states"]), 51)
        codes = [row["state"] for row in self.data["states"]]
        self.assertEqual(len(set(codes)), 51)
        self.assertIn("DC", codes)
        self.assertIn("TX", codes)
        self.assertIn("CA", codes)

    def test_every_record_names_a_source_and_a_date(self):
        for row in self.data["states"]:
            with self.subTest(state=row["state"]):
                self.assertTrue(row["state_name"])
                self.assertTrue(row["registration_label"])
                self.assertTrue(row["checked_at"])
                self.assertTrue(row["official_url"].startswith("https://"))
                self.assertTrue(row["agency"])

    def test_csv_and_json_say_the_same_thing(self):
        with (ROOT / "state_rules.csv").open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 51)
        self.assertEqual(rows[0].keys(), {"state", "state_name", "registration_label",
                                          "registration_fee_per_product", "per_brand",
                                          "firm_license_fee", "tonnage_fee", "small_package_fee",
                                          "renewal_deadline", "aafco_pf5_status", "agency",
                                          "official_url", "checked_at"})
        by_code = {row["state"]: row for row in self.data["states"]}
        for row in rows:
            source = by_code[row["state"]]
            self.assertEqual(row["state_name"], source["state_name"])
            expected_fee = "" if source["registration_fee_per_product"] is None else str(source["registration_fee_per_product"])
            self.assertEqual(row["registration_fee_per_product"], expected_fee)

    def test_the_module_finds_a_state(self):
        texas = K.find_state("tx")
        self.assertEqual(texas["state_name"], "Texas")
        self.assertIn("Texas", texas["agency"])
        with self.assertRaises(SystemExit):
            K.find_state("ZZ")


class TestPageAndCli(unittest.TestCase):
    def setUp(self):
        self.html = (ROOT / "index.html").read_text(encoding="utf-8")

    def test_page_state_snapshot_matches_the_data_file(self):
        block = re.search(r"/\* BEGIN STATES \*/(.*?)/\* END STATES \*/", self.html, re.S)
        self.assertIsNotNone(block, "index.html lost its STATES block")
        snapshot = json.loads(re.search(r"const STATES = (\{.*\});", block.group(1), re.S).group(1))
        data = json.loads((ROOT / "state_rules.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["checked_at"], data["checked_at"])
        self.assertEqual(len(snapshot["rows"]), 51)
        for (code, name, label, product_fee, licence, renewal, pf5), row in zip(snapshot["rows"], data["states"]):
            self.assertEqual(code, row["state"])
            self.assertEqual(name, row["state_name"])
            self.assertEqual(product_fee, row["registration_fee_per_product"])
            self.assertEqual(licence, row["firm_license_fee"])

    def test_every_element_the_script_reads_exists(self):
        ids = set(re.findall(r'id="([A-Za-z0-9_-]+)"', self.html))
        script = re.search(r"<script>(.*)</script>", self.html, re.S).group(1)
        referenced = set(re.findall(r'\$\("([A-Za-z0-9_-]+)"\)', script))
        self.assertTrue(referenced, "the page script reads no element by id")
        self.assertEqual(referenced - ids, set(), "the script reads an id the page does not have")
        duplicates = {i for i in ids if self.html.count('id="%s"' % i) > 1}
        self.assertEqual(duplicates, set(), "duplicate ids")

    def test_page_links_the_free_tools_and_the_paid_app(self):
        self.assertIn("https://feeddocket.pages.dev/", self.html)
        self.assertIn("$19/month", self.html)
        self.assertIn("$39 one-time pack", self.html)
        for tool in ("guaranteed-analysis-generator", "label-claim-checker", "ingredient-panel-checker"):
            self.assertIn("https://feeddocket.pages.dev/tools/" + tool, self.html)

    @unittest.skipIf(quickjs is None, "QuickJS is not installed")
    def test_page_javascript_reproduces_the_python(self):
        script = re.search(r"<script>(.*)</script>", self.html, re.S).group(1)
        ctx = quickjs.Context()
        ctx.eval(
            "var document={addEventListener:function(){},"
            "getElementById:function(){return {value:'',textContent:'',innerHTML:'',style:{}};},"
            "querySelectorAll:function(){return {forEach:function(){}};}};"
        )
        ctx.eval(script)
        for key, expected in REFERENCE.items():
            with self.subTest(label=key):
                spec = K.PRESETS[key]
                ctx.set("IN", json.dumps({
                    "protein": spec["protein"], "fat": spec["fat"], "fiber": spec["fiber"],
                    "moisture": spec["moisture"], "ash": spec["ash"], "basis": "as_fed",
                    "profile": spec["profile"], "unit": spec["unit"],
                    "unitGrams": spec["unit_grams"], "margin": 0,
                }))
                page = json.loads(ctx.eval("JSON.stringify(analyse(JSON.parse(IN)))"))
                self.assertTrue(page["ok"], page.get("errors"))
                for nutrient, value in expected["dry_matter"].items():
                    self.assertAlmostEqual(page["dry"][nutrient], value, delta=0.05)
                self.assertEqual(page["energy"]["kcalKg"], expected["kcal_kg"])
                self.assertEqual(page["energy"]["kcalKgDm"], expected["kcal_kg_dm"])
                self.assertEqual(page["energy"]["kcalUnit"], expected["kcal_unit"])
                self.assertEqual(page["carb"]["gPer1000kcal"], expected["carb"]["per_1000kcal"])
                self.assertAlmostEqual(page["carb"]["share"], expected["carb"]["share"], delta=0.05)
                self.assertAlmostEqual(page["carb"]["totalMax"], expected["carb"]["total"], delta=0.05)
                for row, (nutrient, actual, required, binding) in zip(page["profile"]["checks"], expected["checks"]):
                    self.assertEqual(row["nutrient"], nutrient)
                    self.assertAlmostEqual(row["actualDm"], actual, delta=0.05)
                    self.assertAlmostEqual(row["required"], required, delta=0.05)
                    self.assertEqual(row["binding"], binding)
                # and the page agrees with the Python to the cent of a percent
                py = run_preset(key)
                self.assertAlmostEqual(page["energy"]["kcalKgDm"], py["energy"]["kcal_per_kg_dm"], delta=0.01)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "petfood_kit.py"), *args],
                              capture_output=True, text=True, cwd=ROOT)

    def test_ga_preset_output(self):
        out = self.run_cli("ga", "--preset", "dry", "--label").stdout
        self.assertIn("28.9%", out)
        self.assertIn("3550 kcal/kg", out)
        self.assertIn("Crude Protein (min) 26%", out)

    def test_json_output_parses(self):
        result = json.loads(self.run_cli("ga", "--protein", "26", "--fat", "15", "--fiber", "3",
                                         "--moisture", "10", "--ash", "7", "--json").stdout)
        self.assertEqual(result["energy"]["kcal_per_kg"], 3550)
        self.assertEqual(result["profile"]["pass"], True)

    def test_analysis_without_a_command_works(self):
        out = self.run_cli("--protein", "26", "--fat", "15", "--fiber", "3",
                           "--moisture", "10", "--ash", "7").stdout
        self.assertIn("AAFCO GUARANTEED ANALYSIS", out)

    def test_state_command(self):
        out = self.run_cli("state", "TX").stdout
        self.assertIn("Texas", out)
        self.assertIn("Office of the Texas State Chemist", out)

    def test_states_csv_has_fifty_two_lines(self):
        out = self.run_cli("states", "--csv").stdout.strip().splitlines()
        self.assertEqual(len(out), 52)

    def test_impossible_input_exits_with_an_error_not_a_traceback(self):
        result = self.run_cli("ga", "--protein", "60", "--fat", "40", "--fiber", "5",
                              "--moisture", "0", "--ash", "10")
        self.assertEqual(result.returncode, 2)
        self.assertIn("error:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
