# Pet food AAFCO compliance kit — dry matter, calories, carbohydrate, 51-state rules

**The two things a US pet food label is checked on, and the paperwork around them.** A free CLI and a single-page calculator for guaranteed analysis → dry matter basis, Modified Atwater calories (kcal/kg, kcal/cup), carbohydrate by difference, and the four AAFCO nutrient profiles — plus a summary of every state's registration model, fees and renewal, as published by each state agency.

[![tests](https://github.com/gjsdly1-star/pet-food-aafco-compliance-kit/actions/workflows/test.yml/badge.svg)](https://github.com/gjsdly1-star/pet-food-aafco-compliance-kit/actions/workflows/test.yml)
[![MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)
[![python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](petfood_kit.py)

```
$ python3 petfood_kit.py ga --preset dry
AAFCO GUARANTEED ANALYSIS — dry matter, calories, carbohydrate
==================================================================
As fed        protein 26.0% · fat 15.0% · fiber 3.0% · moisture 10.0% · ash 7.0%
Dry matter    90.0% of the food is dry matter

ON A DRY MATTER BASIS (what an AAFCO profile is stated in)
  Protein                 28.9%
  Fat                     16.7%
  Crude fiber              3.3%
  Ash                      7.8%
  Carbohydrate (NFE)      43.3%

CALORIES — Modified Atwater (AAFCO PF9), calculated
  As fed                    355.0 kcal/100 g
  As fed                     3550 kcal/kg
  Dry matter                 3940 kcal/kg
  Per unit                    391 kcal per cup (110 g)
  From, per 100 g:  protein 91 · fat 127.5 · carbohydrate 136.5 kcal

CARBOHYDRATE — by difference, 100 − (protein + fat + fiber + moisture + ash)
  Carbohydrate (NFE)        39.0% as fed, 43.3% dry matter
  Per calorie                11.0 g/100 kcal, 110 g/1,000 kcal
  Share                     38.5% of calories — moderate
  Total carbohydrate max    42.0% (NFE + crude fiber, the PF5 total)

AAFCO PROFILE — Dog, adult maintenance
  NUTRIENT    ACTUAL DM  REQUIRED DM      BINDING RESULT
  protein         28.9%        18.0%   dry matter meets it
  fat             16.7%         5.5%   dry matter meets it
```

## Why dry matter, and why the calorie figure changes the answer

The label states everything **as fed** — with the water still in. A 78%-moisture pâté that says "9% protein" is 40.9% protein once the water is taken out; a 10%-moisture kibble that says "26% protein" is 28.9%. Comparing the two label numbers compares water, so every AAFCO nutrient profile is stated on a **dry matter** basis:

```
dry matter % = as fed % × 100 / (100 − moisture)
```

The same trap sits in the minimums. AAFCO states the protein and fat minimum **twice** — as % of dry matter *and* as grams per 1,000 kcal of metabolizable energy — and a formula has to meet the higher of the two. That second figure is what makes an energy-dense food need more protein than its dry-matter percentage suggests:

| Formula (as fed) | Protein on DM | kcal/kg DM | Minimum that binds | Result |
|---|---:|---:|---:|---|
| 20% protein, 10% moisture | 22.2% | 3,590 | 18.0% of DM | meets it |
| 20% protein, 20% fat, 5% moisture | 21.1% | 4,370 | 19.7% of DM (energy) | meets it — just |
| the same, with a growth claim | 21.1% | 4,370 | 24.6% of DM (energy) | **fails** |

Run it yourself: `python3 petfood_kit.py ga --protein 20 --fat 20 --fiber 1 --moisture 5 --ash 4 --profile dog_growth`.

### Five labels, checked against the engine

Every figure below is printed by the CLI and reproduced by the calculator page. They are also the output of [FeedDocket](https://feeddocket.pages.dev/)'s own engine for the same analyses, and `tests/test_petfood_kit.py` asserts this file still reaches the same digit:

| Label | As fed (P/F/fiber/moisture/ash) | Dry matter protein | kcal/kg | kcal/unit | Carb (DM) | Carb share |
|---|---|---:|---:|---:|---:|---:|
| Dry kibble | 26 / 15 / 3 / 10 / 7 | 28.9% | 3,550 | 391 kcal/cup | 43.3% | 38.5% |
| Wet food, can | 9 / 6 / 0.7 / 78 / 2 | 40.9% | 980 | 83 kcal/can | 19.5% | 15.4% |
| Grain-free dry | 32 / 18 / 5 / 10 / 8 | 35.6% | 3,600 | 395 kcal/cup | 30.0% | 26.3% |
| High-fibre weight food | 25 / 9 / 10 / 10 / 7 | 27.8% | 3,010 | 285 kcal/cup | 43.3% | 45.4% |
| Home-cooked batch | 10 / 5 / 1 / 72 / 1.5 | 35.7% | 1,140 | 171 kcal/cup | 37.5% | 32.2% |

## Quick start

Python 3.9 or newer, standard library only. No `pip install`, no account, no key, no network call.

```bash
git clone https://github.com/gjsdly1-star/pet-food-aafco-compliance-kit.git
cd pet-food-aafco-compliance-kit

python3 petfood_kit.py ga --preset dry            # the analysis above
python3 petfood_kit.py ga --preset wet --label    # plus the two label blocks
python3 petfood_kit.py ga --protein 26 --fat 15 --fiber 3 --moisture 10 --ash 7

# a cat food, typed already on a dry matter basis, with a 0.5% label rounding pad
python3 petfood_kit.py ga --protein 35 --fat 18 --fiber 2 --moisture 10 --ash 8 \
    --basis dry_matter --profile cat_adult --unit can --unit-grams 85 --guarantee-margin 0.5

python3 petfood_kit.py state TX                   # one jurisdiction
python3 petfood_kit.py states                     # all 51
python3 petfood_kit.py states --csv > states.csv
```

`--json` prints the whole result for a spreadsheet or another script. Without `--ash` the tool still answers, but it tells you the carbohydrate figure it produced reads high — never a zero that looks measured.

### The browser version

Open [`index.html`](index.html) — double-click it, no server, no build. Same arithmetic, five one-click labels, the four AAFCO profiles, and a searchable 51-state filing snapshot. It talks to no server and stores nothing.

## The 51-state snapshot

[`state_rules.json`](state_rules.json) holds one record per state and the District of Columbia: registration model, per-product fee, per-brand fee, firm licence fee, tonnage fee, small-package threshold, renewal deadline and cycle, AAFCO PF5 status, agency, source URL, and the date each record was checked. [`state_rules.csv`](state_rules.csv) is the same data flattened for a spreadsheet.

What the records say, as checked on 2026-12-06:

- **35** jurisdictions list a per-product registration fee — from **$2** to **$120** a product (New Hampshire the highest, Vermont at $105).
- **6** price registration per brand rather than per product.
- **28** also charge a firm or facility licence fee, and **29** charge on tonnage as well.
- **16** list no per-product fee: either the state registers the facility instead, or it has no pet food registration at all (Alaska and DC are the two with no programme).
- **5** jurisdictions make AAFCO PF5 adoption mandatory, **4** treat it as discretionary, and **42** are recorded as unverified — the honest status where the state's own page does not say, rather than a guess.

```bash
python3 tools/build_state_rules.py --source /path/to/records --out .
```

The builder only regroups the per-state records and adds a short English label for each registration-model code; it adds no rule of its own, and it refuses to write a file that is not exactly 51 jurisdictions.

## What is computed, and where the numbers come from

| Figure | Formula | Source |
|---|---|---|
| Dry matter % | `as fed × 100 / (100 − moisture)` | AAFCO PFLM, nutrient profile basis |
| Carbohydrate (NFE) | `100 − (protein + fat + crude fiber + moisture + ash)` | by difference — the label panel does not require it |
| ME, Modified Atwater | `kcal/100 g = 3.5 × protein + 8.5 × fat + 3.5 × NFE`, all as fed | AAFCO PF9 (calculated calorie statement) |
| kcal per unit | `kcal/kg × grams in one cup/can/treat / 1000` | the household measure a feeding chart uses |
| Protein/fat minimum | higher of `% of dry matter` and `g per 1,000 kcal × kcal/kg DM / 10,000` | AAFCO Dog and Cat Food Nutrient Profiles, 2016 revision |
| Total carbohydrate (PF5) | `NFE + crude fiber`, plus any label rounding pad | AAFCO PF5 label format |

Profile minimums used here (only protein and fat, the two on which a startup's first reformulation turns):

| Profile | Protein, % DM | Protein, g/1,000 kcal | Fat, % DM | Fat, g/1,000 kcal |
|---|---:|---:|---:|---:|
| Dog, adult maintenance | 18.0 | 45.0 | 5.5 | 13.8 |
| Dog, growth and reproduction | 22.5 | 56.3 | 8.5 | 21.3 |
| Cat, adult maintenance | 26.0 | 65.0 | 9.0 | 22.5 |
| Cat, growth and reproduction | 30.0 | 75.0 | 9.0 | 22.5 |

## What this free kit does not do

It checks **protein and fat** against a profile; the full table a state reviewer opens has 30-odd lines (calcium, phosphorus and their ratio, taurine for cats, the fat-soluble vitamins). Also outside this kit:

- the printable PF5 / guaranteed-analysis **label** with its feeding directions and adequacy statement
- the ingredient panel check (descending weight including water, split ingredients, front-of-package naming)
- product-name and claim rules ("with chicken" vs "chicken flavour", "natural", "human grade")
- the registration worksheet and renewal calendar across every state you sell into

All of that is in [FeedDocket's 8 free tools](https://feeddocket.pages.dev/) — each one no account and no card:

| Free online tool | What it adds to this kit |
|---|---|
| [Guaranteed analysis & calorie label generator](https://feeddocket.pages.dev/tools/guaranteed-analysis-generator) | the printable guaranteed analysis block and the PF5 panel |
| [Carbohydrate & calorie calculator](https://feeddocket.pages.dev/tools/pet-food-carb-calorie-calculator) | carbohydrate per 100 kcal and per cup, with the band |
| [AAFCO PF5 label checker](https://feeddocket.pages.dev/tools/aafco-pf5-label-checker) | the full nutrient table, not just protein and fat |
| [Label claim & naming checker](https://feeddocket.pages.dev/tools/label-claim-checker) | "with chicken" vs "chicken flavour", natural, human grade |
| [Ingredient panel checker](https://feeddocket.pages.dev/tools/ingredient-panel-checker) | descending weight including water, split ingredients |
| [Pet treat exemption checker](https://feeddocket.pages.dev/tools/pet-treat-exemption-checker) | whether a treat needs its own registration |
| [Registration fee across all 51](https://feeddocket.pages.dev/tools/registration-fee-calculator) | what filing one product everywhere costs |
| [State renewal deadlines](https://feeddocket.pages.dev/tools/state-renewal-deadlines) | every date, and the calendar file |

The paid app carries the whole filing: all 51 jurisdictions with sources, an `.ics` renewal calendar, filed-mark records and printed reports for **$19/month** ([gumroad.com/l/feeddocket-pro](https://gjsdly.gumroad.com/l/feeddocket-pro)), or a **$39 one-time pack** for one product ([gumroad.com/l/feeddocket-pack](https://gjsdly.gumroad.com/l/feeddocket-pack)).

## Contributing

Rules change, and states move their forms. A correction to a state record is a one-line change in `state_rules.json` and `state_rules.csv` plus the same value in the page's snapshot — the test names whichever one you missed — and it is far more useful with the agency page that changed it. An AAFCO figure that is wrong goes in `petfood_kit.py` and `index.html` together, and the reference table in `tests/test_petfood_kit.py` is what holds them.

## Licence and disclaimer

[MIT](LICENSE). Calculated values, not a laboratory analysis: a lab result supersedes every figure here, and a state reviewer reads the full nutrient table, not just protein and fat. The state records are a summary checked on the dates in the file — confirm on the agency's own page before filing.
