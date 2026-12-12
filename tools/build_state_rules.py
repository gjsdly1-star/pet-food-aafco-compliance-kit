#!/usr/bin/env python3
"""Build state_rules.json / state_rules.csv from the state records.

The records are one JSON file per jurisdiction, each checked against the state
agency's own page on the date in `checked_at`. This script only reorganises
them: it adds no rule and drops no jurisdiction, and every field it copies is
copied unchanged apart from `registration_label`, which is a short English
label for the `registration_model` code.

    python3 tools/build_state_rules.py --source ../states --out .
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any, Dict, List

VERSION = "1.0.0"

# A short label for each registration_model code in the records. The code stays
# in the output; this is only the sentence a reader can scan.
LABELS: Dict[str, str] = {
    "firm_license_plus_product_registration_small_packages_only":
        "Firm licence + product registration (small packages only)",
    "per_product_registration_no_firm_license": "Per-product registration, no firm licence",
    "facility_license_only_no_product_registration": "Facility licence only, no product registration",
    "per_brand_product_registration_no_firm_license": "Per-brand registration, no firm licence",
    "per_product_registration_no_firm_license_no_tonnage": "Per-product registration, no firm licence, no tonnage fee",
    "no_feed_or_pet_food_registration": "No feed or pet food registration",
    "facility_license_or_registration_only_no_product_registration":
        "Facility licence or registration only, no product registration",
    "company_registration_plus_small_package_product_registration":
        "Company registration + small-package product registration",
    "per_product_registration_plus_ct_facility_registration":
        "Per-product registration + facility registration",
    "no_enacted_feed_or_pet_food_registration": "No enacted feed or pet food registration",
    "master_registration_per_distributor_tonnage_banded_no_product_registration":
        "Master registration per distributor, tonnage-banded, no product registration",
    "firm_license_tonnage_banded_plus_product_registration_small_packages":
        "Firm licence (tonnage-banded) + small-package registration",
    "pet_food_exempt_from_commercial_feed_registration":
        "Pet food exempt from commercial feed registration",
    "firm_license_plus_product_registration_small_packages_inspection_fee":
        "Firm licence + small-package registration + inspection fee",
    "company_registration_plus_per_label_registration_with_optional_flat_specialty_fee":
        "Company registration + per-label registration (optional specialty fee)",
    "per_brand_product_registration_no_firm_license_no_tonnage":
        "Per-brand registration, no firm licence, no tonnage fee",
    "facility_license_no_product_registration_labels_preapproved":
        "Facility licence, no product registration (labels pre-approved)",
    "facility_registration_plus_product_registration_under_10lb":
        "Facility registration + product registration under 10 lb",
    "per_product_registration_pet_food_only_plus_feed_license_for_manufacturers":
        "Per-product registration (pet food only) + feed licence for manufacturers",
    "per_product_registration_no_manufacturer_license_needed_for_pet_food":
        "Per-product registration, no manufacturer licence for pet food",
    "facility_registration_only_no_product_registration": "Facility registration only, no product registration",
    "per_product_registration_with_small_package_inspection_fee":
        "Per-product registration + small-package inspection fee",
    "firm_registration_only_no_product_registration": "Firm registration only, no product registration",
    "firm_license_only_no_product_registration": "Firm licence only, no product registration",
    "dog_and_cat_food_exempt_from_commercial_feed_law":
        "Dog and cat food exempt from the commercial feed law",
    "license_per_guarantor_and_pa_facility_no_product_registration":
        "Licence per guarantor + PA facility, no product registration",
    "per_brand_registration_no_firm_license": "Per-brand registration, no firm licence",
    "firm_license_plus_small_package_registration": "Firm licence + small-package registration",
    "facility_license_plus_product_registration_small_packages_only":
        "Facility licence + product registration (small packages only)",
    "firm_license_plus_product_registration_small_packages":
        "Firm licence + product registration (small packages)",
    "per_product_registration_two_year_cycles": "Per-product registration, two-year cycles",
    "license_per_premises_no_product_registration": "Licence per premises, no product registration",
    "pet_food_product_registration_by_package_size_no_firm_permit_for_pet_food_only":
        "Product registration by package size, no firm permit (pet food only)",
}

FIELDS = [
    "state", "state_name", "registration_model", "registration_label",
    "registration_fee_per_product", "registration_fee_notes", "per_brand",
    "firm_license_fee", "firm_license_fee_notes", "tonnage_fee", "tonnage_min_fee",
    "tonnage_fee_notes", "small_package_threshold_lb", "small_package_fee",
    "renewal_deadline", "renewal_cycle", "late_penalty", "aafco_pf5_status",
    "pf5_notes", "agency", "official_url", "checked_at", "next_check_due", "notes",
]


def load(source: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for path in sorted(source.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        row = {key: record.get(key) for key in FIELDS}
        urls = record.get("official_urls") or []
        row["official_url"] = urls[0] if urls else None
        row["registration_label"] = LABELS.get(record.get("registration_model"),
                                               record.get("registration_model"))
        rows.append(row)
    rows.sort(key=lambda r: r["state"] or "")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the 51-jurisdiction rules file.")
    parser.add_argument("--source", required=True, help="folder of one JSON record per state")
    parser.add_argument("--out", default=".", help="output folder")
    args = parser.parse_args()

    rows = load(Path(args.source))
    if len(rows) != 51:
        raise SystemExit("expected 51 jurisdictions, found %d" % len(rows))

    out = Path(args.out)
    payload = {
        "schema_version": VERSION,
        "jurisdictions": len(rows),
        "checked_at": max(r["checked_at"] or "" for r in rows),
        "note": ("One record per US state and the District of Columbia, read from the state "
                 "agency's own page. A null fee means the jurisdiction charges none or does "
                 "not require that filing — see the notes field before relying on it."),
        "states": rows,
    }
    (out / "state_rules.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    columns = ["state", "state_name", "registration_label", "registration_fee_per_product",
               "per_brand", "firm_license_fee", "tonnage_fee", "small_package_fee",
               "renewal_deadline", "aafco_pf5_status", "agency", "official_url", "checked_at"]
    with (out / "state_rules.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: ("" if row.get(key) is None else row.get(key)) for key in columns})

    print("wrote %d jurisdictions to %s" % (len(rows), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
