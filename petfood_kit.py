#!/usr/bin/env python3
"""AAFCO guaranteed analysis, dry matter, calories and carbohydrate — free CLI.

Standard library only; Python 3.9+. No account, no key, no network call.

Three questions a pet food label has to answer, in one file:

    dry matter     The label states everything as fed (with the water in). An
                   AAFCO nutrient profile is stated on a dry matter basis (water
                   removed) — the only basis on which a 78%-moisture can and a
                   10%-moisture kibble can be compared.

    calories       Metabolizable energy by the Modified Atwater calculation
                   (AAFCO PF9): kcal/100 g = 3.5 x protein + 8.5 x fat +
                   3.5 x nitrogen-free extract, all as fed; then kcal/kg and
                   kcal per cup, can or treat.

    carbohydrate   By difference: NFE = 100 - (protein + fat + fiber + moisture
                   + ash). Nobody measures it; it exists only as the remainder,
                   which is why a missing ash figure is flagged instead of
                   treated as zero.

It also carries the AAFCO Dog and Cat Food Nutrient Profile minimums (2016
revision) for protein and fat — stated twice, as % of dry matter and as grams
per 1,000 kcal ME, with the higher of the two binding — and a summary of the
registration, fee and renewal rules of all 51 US jurisdictions.

Usage
    python3 petfood_kit.py ga --protein 26 --fat 15 --fiber 3 --moisture 10 --ash 7
    python3 petfood_kit.py ga --protein 9 --fat 6 --fiber 0.7 --moisture 78 --ash 2 \
        --profile cat_adult --unit can --unit-grams 85
    python3 petfood_kit.py ga --preset wet --json
    python3 petfood_kit.py state TX
    python3 petfood_kit.py states --csv

Online: 8 free tools and the full 51-state app at https://feeddocket.pages.dev/
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

__version__ = "1.0.0"
ROOT = Path(__file__).resolve().parent

# Modified Atwater factors, kcal per gram (AAFCO PF9).
ATWATER = {"protein": 3.5, "fat": 8.5, "nfe": 3.5}

# AAFCO Dog and Cat Food Nutrient Profiles, 2016 revision. `dm` is the minimum
# % of dry matter; `per_1000kcal` the minimum g per 1,000 kcal ME on a dry
# matter basis. A formula has to meet the higher of the two.
PROFILES: Dict[str, Dict[str, Any]] = {
    "dog_adult": {"label": "Dog, adult maintenance", "species": "Dog", "stage": "adult maintenance",
                  "dm": {"protein": 18.0, "fat": 5.5}, "per_1000kcal": {"protein": 45.0, "fat": 13.8},
                  "adequacy": "maintenance"},
    "dog_growth": {"label": "Dog, growth and reproduction", "species": "Dog", "stage": "growth and reproduction",
                   "dm": {"protein": 22.5, "fat": 8.5}, "per_1000kcal": {"protein": 56.3, "fat": 21.3},
                   "adequacy": "growth"},
    "cat_adult": {"label": "Cat, adult maintenance", "species": "Cat", "stage": "adult maintenance",
                  "dm": {"protein": 26.0, "fat": 9.0}, "per_1000kcal": {"protein": 65.0, "fat": 22.5},
                  "adequacy": "maintenance"},
    "cat_growth": {"label": "Cat, growth and reproduction", "species": "Cat", "stage": "growth and reproduction",
                   "dm": {"protein": 30.0, "fat": 9.0}, "per_1000kcal": {"protein": 75.0, "fat": 22.5},
                   "adequacy": "growth"},
}

# A label of the carbohydrate share of calories. Descriptive, not a rule: no
# AAFCO profile and no NRC requirement sets a carbohydrate maximum.
BANDS = [
    (15.0, "very low"), (30.0, "low"), (45.0, "moderate"), (60.0, "high"), (100.001, "very high"),
]

# Five analyses a US buyer actually compares, each a label that exists.
PRESETS: Dict[str, Dict[str, Any]] = {
    "dry": {"label": "Dry kibble", "protein": 26, "fat": 15, "fiber": 3, "moisture": 10, "ash": 7,
            "profile": "dog_adult", "unit": "cup", "unit_grams": 110},
    "wet": {"label": "Wet food, can", "protein": 9, "fat": 6, "fiber": 0.7, "moisture": 78, "ash": 2,
            "profile": "dog_adult", "unit": "can", "unit_grams": 85},
    "grainfree": {"label": "Grain-free dry", "protein": 32, "fat": 18, "fiber": 5, "moisture": 10, "ash": 8,
                  "profile": "dog_adult", "unit": "cup", "unit_grams": 110},
    "weight": {"label": "High-fibre weight food", "protein": 25, "fat": 9, "fiber": 10, "moisture": 10, "ash": 7,
               "profile": "dog_adult", "unit": "cup", "unit_grams": 95},
    "homecooked": {"label": "Home-cooked batch", "protein": 10, "fat": 5, "fiber": 1, "moisture": 72, "ash": 1.5,
                   "profile": "dog_adult", "unit": "cup", "unit_grams": 150},
}
PRESET_ORDER = ["dry", "wet", "grainfree", "weight", "homecooked"]

UNIT_NAMES = ("cup", "can", "treat", "piece")


# ------------------------------------------------------------------- rounding

def round_half_up(value: float, step: float) -> float:
    return round(math.floor(value / step + 0.5 + 1e-9) * step, 6)


def round2(value: float) -> float:
    return round_half_up(value, 0.01)


def fmt_pct(value: Optional[float], digits: int = 1) -> str:
    return "—" if value is None else ("%." + str(digits) + "f%%") % value


def fmt_num(value: Optional[float], digits: int = 1) -> str:
    return "—" if value is None else ("%." + str(digits) + "f") % value


def trim(value: Optional[float], digits: int = 2) -> str:
    """A number with trailing zeros removed: 91.00 -> 91, 15.05 -> 15.05."""
    if value is None:
        return "—"
    text = ("%." + str(digits) + "f") % value
    return text.rstrip("0").rstrip(".") if "." in text else text


# ------------------------------------------------------------------ the analysis

def analyse(
    protein: float,
    fat: float,
    fiber: float,
    moisture: float,
    ash: Optional[float] = None,
    basis: str = "as_fed",
    profile: str = "dog_adult",
    unit_grams: Optional[float] = None,
    unit_name: str = "cup",
    guarantee_margin: float = 0.0,
) -> Dict[str, Any]:
    """Guaranteed analysis -> dry matter, NFE, calories and the profile check.

    `basis` says whether the four numbers you typed are as fed or already on a
    dry matter basis. Either way the answer carries both.

    Raises ValueError on an input no label could carry: moisture at or above
    100%, a negative nutrient, a nitrogen-free extract below zero (protein, fat,
    fiber, moisture and ash adding up to more than 100%).
    """
    values = {"protein": protein, "fat": fat, "crude_fiber": fiber, "ash": ash}
    for key, value in values.items():
        if value is None:
            if key == "ash":
                continue
            raise ValueError("%s is required" % key.replace("_", " "))
        if not math.isfinite(float(value)) or float(value) < 0 or float(value) > 100:
            raise ValueError("%s must be between 0 and 100" % key.replace("_", " "))
    if not math.isfinite(float(moisture)) or moisture < 0 or moisture >= 100:
        raise ValueError("moisture must be at least 0 and below 100")
    if basis not in ("as_fed", "dry_matter"):
        raise ValueError("basis must be as_fed or dry_matter")
    if profile not in PROFILES:
        raise ValueError("unknown AAFCO profile: %s (try %s)" % (profile, ", ".join(PROFILES)))

    warnings: List[str] = []
    ash_missing = ash is None
    ash_value = 0.0 if ash_missing else float(ash)
    if ash_missing:
        warnings.append("ash was not supplied, so carbohydrate and calories are computed as "
                        "if ash were 0% — an estimate that reads high, not a measured figure")

    moisture = float(moisture)
    factor = (100.0 - moisture) / 100.0        # dry matter share of the food

    raw = {"protein": float(protein), "fat": float(fat), "crude_fiber": float(fiber), "ash": ash_value}
    as_fed: Dict[str, float] = {}
    dry: Dict[str, float] = {}
    for key, value in raw.items():
        if basis == "dry_matter":
            as_fed[key] = round2(value * factor)
            dry[key] = value
        else:
            as_fed[key] = value
            dry[key] = round_half_up(value / factor, 0.001)

    nfe = 100.0 - (as_fed["protein"] + as_fed["fat"] + as_fed["crude_fiber"] + moisture + as_fed["ash"])
    if nfe < -1e-9:
        raise ValueError(
            "protein, fat, fiber, moisture and ash add up to more than 100%%: the "
            "carbohydrate by difference would be %.1f%%" % nfe)
    nfe = max(0.0, nfe)
    dry["nfe"] = round_half_up(nfe / factor, 0.001)

    kcal_100 = (ATWATER["protein"] * as_fed["protein"] + ATWATER["fat"] * as_fed["fat"]
                + ATWATER["nfe"] * nfe)
    kcal_kg_raw = kcal_100 * 10.0
    kcal_kg = round_half_up(kcal_kg_raw, 10)
    kcal_kg_dm = round_half_up(kcal_kg_raw / factor, 10)

    unit = unit_name if unit_name in UNIT_NAMES else "cup"
    grams = float(unit_grams) if (unit_grams and unit_grams > 0) else None
    if grams is None and unit_grams is not None:
        warnings.append("the weight of one %s was not a positive number, so kcal/%s cannot be stated" % (unit, unit))
    if grams is None and unit_grams is None:
        warnings.append("no weight was given for one %s, so kcal/%s cannot be stated "
                        "(kcal/kg is not kcal/%s)" % (unit, unit, unit))
    kcal_unit = round_half_up(kcal_kg_raw * grams / 1000.0, 1) if grams else None

    prof = PROFILES[profile]
    checks: List[Dict[str, Any]] = []
    for nutrient in ("protein", "fat"):
        actual_dm = dry[nutrient]
        actual_per_1000 = actual_dm * 10000.0 / kcal_kg_dm
        from_energy = prof["per_1000kcal"][nutrient] * kcal_kg_dm / 10000.0
        required = max(prof["dm"][nutrient], from_energy)
        checks.append({
            "nutrient": nutrient,
            "actual_dm": round_half_up(actual_dm, 0.1),
            "actual_per_1000kcal": round_half_up(actual_per_1000, 0.1),
            "profile_dm": prof["dm"][nutrient],
            "profile_per_1000kcal": prof["per_1000kcal"][nutrient],
            "required_dm": round_half_up(required, 0.1),
            "required_from_energy": round_half_up(from_energy, 0.1),
            "binding": "energy" if round_half_up(from_energy, 0.1) > prof["dm"][nutrient] + 1e-9 else "dry_matter",
            "pass": actual_dm + 1e-9 >= required,
            "margin_dm": round_half_up(actual_dm - required, 0.1),
        })
    profile_pass = all(row["pass"] for row in checks)
    if not profile_pass:
        warnings.append("below the %s minimum: the label may only say \"intended for intermittent "
                        "or supplemental feeding\", not that the food meets the profile"
                        % prof["label"])

    # PF5's Total Carbohydrate line counts the crude fiber inside the total.
    total_carb = round_half_up(nfe + as_fed["crude_fiber"], 0.1) + guarantee_margin
    share = (ATWATER["nfe"] * nfe / kcal_100 * 100.0) if kcal_100 > 0 else 0.0
    band = next(word for limit, word in BANDS if share <= limit)

    return {
        "basis": basis,
        "moisture_pct": round2(moisture),
        "dry_matter_factor_pct": round2(factor * 100.0),
        "as_fed": {k: round2(v) for k, v in as_fed.items()},
        "as_fed_nfe": round2(nfe),
        "dry_matter": {k: round_half_up(v, 0.001) for k, v in dry.items()},
        "ash_missing": ash_missing,
        "energy": {
            "kcal_per_100g": round_half_up(kcal_100, 1),
            "kcal_per_kg": round2(kcal_kg),
            "kcal_per_kg_dm": round2(kcal_kg_dm),
            "kcal_per_unit": kcal_unit,
            "unit_name": unit,
            "unit_grams": grams,
            "steps_per_100g": {
                "protein": round_half_up(ATWATER["protein"] * as_fed["protein"], 0.01),
                "fat": round_half_up(ATWATER["fat"] * as_fed["fat"], 0.01),
                "carbohydrate": round_half_up(ATWATER["nfe"] * nfe, 0.01),
            },
        },
        "carbohydrate": {
            "as_fed_pct": round2(nfe),
            "dry_matter_pct": round_half_up(dry["nfe"], 0.001),
            "g_per_100kcal": round_half_up(nfe / kcal_100 * 100.0, 0.1) if kcal_100 else None,
            "g_per_1000kcal": round_half_up(nfe / kcal_100 * 1000.0, 1) if kcal_100 else None,
            "kcal_share_pct": round2(share),
            "band": band,
            "total_carbohydrate_max_pct": round_half_up(total_carb, 0.1),
        },
        "share_of_calories": {
            "protein": round2(ATWATER["protein"] * as_fed["protein"] / kcal_100 * 100.0) if kcal_100 else None,
            "fat": round2(ATWATER["fat"] * as_fed["fat"] / kcal_100 * 100.0) if kcal_100 else None,
            "carbohydrate": round2(share),
        },
        "profile": {"key": profile, "label": prof["label"], "adequacy": prof["adequacy"],
                    "pass": profile_pass, "checks": checks},
        "warnings": warnings,
    }


def label_lines(result: Dict[str, Any], margin: float = 0.0) -> Dict[str, Any]:
    """The two blocks a label needs, as PF5 / guaranteed-analysis text."""
    a, d = result["as_fed"], result["dry_matter"]
    energy = result["energy"]
    ga = [
        "Guaranteed Analysis",
        "Crude Protein (min) %s" % fmt_num(a["protein"], 2).rstrip("0").rstrip(".") + "%",
        "Crude Fat (min) %s" % fmt_num(a["fat"], 2).rstrip("0").rstrip(".") + "%",
        "Crude Fiber (max) %s" % fmt_num(a["crude_fiber"], 2).rstrip("0").rstrip(".") + "%",
        "Moisture (max) %s" % fmt_num(result["moisture_pct"], 2).rstrip("0").rstrip(".") + "%",
    ]
    if not result["ash_missing"]:
        ga.append("Crude Ash (max) %s" % fmt_num(a["ash"], 2).rstrip("0").rstrip(".") + "%")
    pf5 = ["Pet Nutrition Facts"]
    if energy["unit_grams"]:
        pf5.append("1 %s = %s g" % (energy["unit_name"], fmt_num(energy["unit_grams"], 0)))
        pf5.append("Calories per %s (calc): %s" % (energy["unit_name"], fmt_num(energy["kcal_per_unit"], 0)))
    pf5.append("Calories per kg (calc): %s kcal/kg ME" % fmt_num(energy["kcal_per_kg"], 0))
    pf5.append("  From: Protein %s kcal; Fat %s kcal; Carbohydrate† %s kcal (per 100 g)"
               % (fmt_num(energy["steps_per_100g"]["protein"]),
                  fmt_num(energy["steps_per_100g"]["fat"]),
                  fmt_num(energy["steps_per_100g"]["carbohydrate"])))
    pf5.append("Total Carbohydrate† (max) %s%%" % fmt_num(result["carbohydrate"]["total_carbohydrate_max_pct"], 1))
    pf5.append("†calculated value")
    return {"ga": ga, "pf5": pf5}


# ---------------------------------------------------------------------- report

def format_report(result: Dict[str, Any]) -> str:
    a, d, energy, carb, prof = (result["as_fed"], result["dry_matter"], result["energy"],
                                result["carbohydrate"], result["profile"])
    out = io.StringIO()
    w = out.write
    w("AAFCO GUARANTEED ANALYSIS — dry matter, calories, carbohydrate\n")
    w("=" * 66 + "\n")
    w("As fed        protein %s · fat %s · fiber %s · moisture %s · ash %s\n"
      % (fmt_pct(a["protein"]), fmt_pct(a["fat"]), fmt_pct(a["crude_fiber"]),
         fmt_pct(result["moisture_pct"]),
         "not analysed" if result["ash_missing"] else fmt_pct(a["ash"])))
    w("Dry matter    %s of the food is dry matter\n" % fmt_pct(result["dry_matter_factor_pct"]))
    w("\nON A DRY MATTER BASIS (what an AAFCO profile is stated in)\n")
    for key, name in (("protein", "Protein"), ("fat", "Fat"), ("crude_fiber", "Crude fiber"),
                      ("ash", "Ash"), ("nfe", "Carbohydrate (NFE)")):
        if key == "ash" and result["ash_missing"]:
            continue
        w("  %-22s %6s\n" % (name, fmt_pct(d[key])))
    w("\nCALORIES — Modified Atwater (AAFCO PF9), calculated\n")
    w("  %-22s %8s kcal/100 g\n" % ("As fed", fmt_num(energy["kcal_per_100g"], 1)))
    w("  %-22s %8s kcal/kg\n" % ("As fed", fmt_num(energy["kcal_per_kg"], 0)))
    w("  %-22s %8s kcal/kg\n" % ("Dry matter", fmt_num(energy["kcal_per_kg_dm"], 0)))
    if energy["kcal_per_unit"] is not None:
        w("  %-22s %8s kcal per %s (%s g)\n" % ("Per unit", fmt_num(energy["kcal_per_unit"], 0),
                                                energy["unit_name"], fmt_num(energy["unit_grams"], 0)))
    w("  From, per 100 g:  protein %s · fat %s · carbohydrate %s kcal\n"
      % (trim(energy["steps_per_100g"]["protein"]), trim(energy["steps_per_100g"]["fat"]),
         trim(energy["steps_per_100g"]["carbohydrate"])))
    w("\nCARBOHYDRATE — by difference, 100 − (protein + fat + fiber + moisture + ash)\n")
    w("  %-22s %8s as fed, %s dry matter\n" % ("Carbohydrate (NFE)", fmt_pct(carb["as_fed_pct"]), fmt_pct(carb["dry_matter_pct"])))
    w("  %-22s %8s g/100 kcal, %s g/1,000 kcal\n" % ("Per calorie", fmt_num(carb["g_per_100kcal"]),
                                                     fmt_num(carb["g_per_1000kcal"], 0)))
    w("  %-22s %8s of calories — %s\n" % ("Share", fmt_pct(carb["kcal_share_pct"]), carb["band"]))
    w("  %-22s %8s (NFE + crude fiber, the PF5 total)\n" % ("Total carbohydrate max", fmt_pct(carb["total_carbohydrate_max_pct"])))
    w("\nAAFCO PROFILE — %s\n" % prof["label"])
    w("  %-10s %10s %12s %12s %s\n" % ("NUTRIENT", "ACTUAL DM", "REQUIRED DM", "BINDING", "RESULT"))
    for row in prof["checks"]:
        w("  %-10s %10s %12s %12s %s\n"
          % (row["nutrient"], fmt_pct(row["actual_dm"]), fmt_pct(row["required_dm"]),
             row["binding"].replace("_", " "), "meets it" if row["pass"] else "BELOW"))
    w("  Required is the higher of the dry-matter minimum (%s protein / %s fat) and the\n"
      "  energy-based minimum (%s g protein / %s g fat per 1,000 kcal); the binding one is named.\n"
      % (fmt_pct(PROFILES[prof["key"]]["dm"]["protein"]), fmt_pct(PROFILES[prof["key"]]["dm"]["fat"]),
         fmt_num(PROFILES[prof["key"]]["per_1000kcal"]["protein"]),
         fmt_num(PROFILES[prof["key"]]["per_1000kcal"]["fat"])))
    w("\n  %s\n" % ("The formula meets the profile." if prof["pass"]
                    else "Below the minimum: the label may only say \"intended for intermittent or "
                         "supplemental feeding\"."))
    if result["warnings"]:
        w("\nNOTES\n")
        for note in result["warnings"]:
            w("  · %s\n" % note)
    w("\nCalculated, not measured: a lab analysis supersedes every figure above.\n"
      "AAFCO profiles and the 51-state rules: https://feeddocket.pages.dev/\n")
    return out.getvalue()


# ----------------------------------------------------------------------- states

def load_states(path: Optional[Path] = None) -> Dict[str, Any]:
    target = path or (ROOT / "state_rules.json")
    return json.loads(Path(target).read_text(encoding="utf-8"))


def find_state(code: str, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    data = data or load_states()
    code = code.strip().upper()
    for row in data["states"]:
        if row["state"] == code:
            return row
    raise SystemExit("no record for %r — try a two-letter code such as TX, CA or DC" % code)


def format_state(row: Dict[str, Any]) -> str:
    def line(label: str, value: Any) -> str:
        return "  %-24s %s\n" % (label, "—" if value in (None, "") else value)

    out = io.StringIO()
    w = out.write
    w("%s — %s\n" % (row["state_name"], row["state"]))
    w("=" * 66 + "\n")
    w(line("Registration", row["registration_label"]))
    w(line("Fee a product", row["registration_fee_per_product"]))
    w(line("Per brand", row["per_brand"]))
    w(line("Firm licence fee", row["firm_license_fee"]))
    w(line("Tonnage fee / unit", row["tonnage_fee"]))
    w(line("Renewal deadline", row["renewal_deadline"]))
    w(line("Renewal cycle", row["renewal_cycle"]))
    w(line("AAFCO PF5", row["aafco_pf5_status"]))
    w(line("Agency", row["agency"]))
    w(line("Source", row["official_url"]))
    w(line("Checked", row["checked_at"]))
    if row.get("notes"):
        w("\n  %s\n" % row["notes"])
    w("\nOne state is one row. All 51 jurisdictions: python3 petfood_kit.py states\n")
    return out.getvalue()


def states_table(data: Dict[str, Any]) -> str:
    out = io.StringIO()
    out.write("%-4s %-22s %8s %8s %-14s %-10s\n"
              % ("ST", "REGISTRATION", "PRODUCT", "LICENCE", "RENEWAL", "PF5"))
    out.write("-" * 74 + "\n")
    for row in data["states"]:
        out.write("%-4s %-22s %8s %8s %-14s %-10s\n"
                  % (row["state"], (row["registration_label"] or "")[:22],
                     "—" if row["registration_fee_per_product"] is None else row["registration_fee_per_product"],
                     "—" if row["firm_license_fee"] is None else row["firm_license_fee"],
                     (row["renewal_deadline"] or "—")[:14], row["aafco_pf5_status"] or "—"))
    out.write("-" * 74 + "\n")
    out.write("%d jurisdictions, checked %s. Fees in USD as published by the state agency.\n"
              % (data["jurisdictions"], data["checked_at"]))
    return out.getvalue()


def states_csv(data: Dict[str, Any]) -> str:
    buffer = io.StringIO()
    columns = ["state", "state_name", "registration_label", "registration_fee_per_product",
               "per_brand", "firm_license_fee", "tonnage_fee", "small_package_fee",
               "renewal_deadline", "aafco_pf5_status", "agency", "official_url", "checked_at"]
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in data["states"]:
        writer.writerow({key: ("" if row.get(key) is None else row.get(key)) for key in columns})
    return buffer.getvalue()


# -------------------------------------------------------------------------- CLI

def build_analysis_args(args: argparse.Namespace) -> Dict[str, Any]:
    preset = PRESETS.get(args.preset or "dry") if (args.preset or not any(
        [args.protein, args.fat, args.fiber, args.moisture])) else None
    spec: Dict[str, Any] = dict(preset) if preset else {}
    for key in ("protein", "fat", "fiber", "moisture", "ash", "unit_grams", "guarantee_margin"):
        value = getattr(args, key, None)
        if value is not None:
            spec[key] = value
    if args.profile:
        spec["profile"] = args.profile
    if args.unit:
        spec["unit"] = args.unit
    spec.setdefault("profile", "dog_adult")
    spec.setdefault("unit", "cup")
    spec.setdefault("guarantee_margin", 0.0)
    return spec


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="petfood_kit",
        description="AAFCO dry matter, calories and carbohydrate, plus the 51-state filing rules.",
        epilog="8 free online tools and the full app: https://feeddocket.pages.dev/",
    )
    sub = parser.add_subparsers(dest="command")

    ga = sub.add_parser("ga", help="guaranteed analysis -> dry matter, calories, carbohydrate, profile check")
    ga.add_argument("--protein", type=float, help="crude protein, %%")
    ga.add_argument("--fat", type=float, help="crude fat, %%")
    ga.add_argument("--fiber", type=float, help="crude fiber, %%")
    ga.add_argument("--moisture", type=float, help="moisture, %%")
    ga.add_argument("--ash", type=float, help="crude ash, %% (optional; without it carbohydrate reads high)")
    ga.add_argument("--basis", choices=["as_fed", "dry_matter"], default="as_fed",
                    help="are the numbers you typed as fed (default) or already dry matter?")
    ga.add_argument("--profile", choices=list(PROFILES), help="AAFCO profile to check against")
    ga.add_argument("--unit", choices=UNIT_NAMES, help="household measure: cup, can, treat, piece")
    ga.add_argument("--unit-grams", dest="unit_grams", type=float, help="grams in one unit")
    ga.add_argument("--guarantee-margin", dest="guarantee_margin", type=float, default=None,
                    help="rounding pad added to the guaranteed figures (default 0)")
    ga.add_argument("--preset", choices=PRESET_ORDER, help="one of five reference labels")
    ga.add_argument("--label", action="store_true", help="print the label blocks as well")
    ga.add_argument("--json", action="store_true", help="machine-readable output")

    st = sub.add_parser("state", help="one jurisdiction's registration, fees and renewal")
    st.add_argument("code", help="two-letter code, e.g. TX")
    st.add_argument("--json", action="store_true")

    ss = sub.add_parser("states", help="all 51 jurisdictions")
    ss.add_argument("--csv", action="store_true")

    parser.add_argument("--version", action="version", version="petfood_kit " + __version__)

    # `petfood_kit.py --protein 26 ...` should work as well as `... ga --protein 26`:
    # a run whose first word is not a command is an analysis.
    words = list(sys.argv[1:] if argv is None else argv)
    if words and words[0] not in ("ga", "state", "states") and not words[0].startswith("--version"):
        words = ["ga"] + words
    args = parser.parse_args(words if words else ["ga"])

    if args.command == "state":
        row = find_state(args.code)
        print(json.dumps(row, indent=2, ensure_ascii=False) if args.json else format_state(row))
        return 0
    if args.command == "states":
        data = load_states()
        sys.stdout.write(states_csv(data) if args.csv else states_table(data))
        return 0

    spec = build_analysis_args(args)
    try:
        result = analyse(
            protein=spec["protein"], fat=spec["fat"], fiber=spec["fiber"], moisture=spec["moisture"],
            ash=spec.get("ash"), basis=getattr(args, "basis", "as_fed"), profile=spec["profile"],
            unit_grams=spec.get("unit_grams"), unit_name=spec["unit"],
            guarantee_margin=spec.get("guarantee_margin", 0.0),
        )
    except ValueError as exc:
        sys.stderr.write("error: %s\n" % exc)
        return 2
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    sys.stdout.write(format_report(result))
    if getattr(args, "label", False):
        blocks = label_lines(result)
        sys.stdout.write("\nLABEL BLOCKS\n" + "-" * 66 + "\n")
        sys.stdout.write("\n".join(blocks["ga"]) + "\n\n")
        sys.stdout.write("\n".join(blocks["pf5"]) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
