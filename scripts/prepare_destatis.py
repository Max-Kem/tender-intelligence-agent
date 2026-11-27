#!/usr/bin/env python3
"""Prepare the 2024 Destatis CPV 48 and 72 procurement aggregates."""

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "raw" / "79994-0011_de_flat.csv"
OUTPUT = ROOT / "data" / "processed" / "destatis_it_2024.csv"

OUTPUT_FIELDS = [
    "year",
    "quarter",
    "buyer_level_code",
    "buyer_level",
    "cpv_division",
    "cpv_label",
    "cpv_mentions",
    "quality_flag",
]

BUYER_LEVELS = {
    "AG-B": ("Auftraggeber Bund", "Federal authorities"),
    "AG-K": ("Auftraggeber Kommune", "Municipal authorities"),
    "AG-L": ("Auftraggeber Land", "State (Länder) authorities"),
    "AG-X": ("Sonstige Auftraggeber", "Other contracting authorities"),
}
QUARTERS = {
    "QUART1": ("1. Quartal", "Q1"),
    "QUART2": ("2. Quartal", "Q2"),
    "QUART3": ("3. Quartal", "Q3"),
    "QUART4": ("4. Quartal", "Q4"),
}
CPV_DIVISIONS = {
    "CPV08-48": (
        "Softwarepaket und Informationssysteme",
        "48",
        "Software packages and information systems",
    ),
    "CPV08-72": (
        "IT-Dienste für Beratung, Software, Internet u.a.",
        "72",
        "IT services: consulting, software, Internet and support",
    ),
}
EXPECTED_QUARTERLY = {
    "48": {"Q1": 1239, "Q2": 1507, "Q3": 1649, "Q4": 2500},
    "72": {"Q1": 1386, "Q2": 1500, "Q3": 1695, "Q4": 2197},
}
EXPECTED_ANNUAL = {"48": 6895, "72": 6778}


def fail(message: str) -> None:
    raise SystemExit(f"Destatis preparation failed: {message}")


def read_source() -> list[dict[str, str]]:
    if not SOURCE.is_file():
        fail(f"input file not found: {SOURCE}")

    try:
        with SOURCE.open("r", encoding="utf-8-sig", newline="") as source_file:
            reader = csv.DictReader(source_file, delimiter=";")
            required = {
                "time",
                "1_variable_attribute_code",
                "1_variable_attribute_label",
                "3_variable_attribute_code",
                "3_variable_attribute_label",
                "4_variable_attribute_code",
                "4_variable_attribute_label",
                "value",
                "value_q",
            }
            missing = required - set(reader.fieldnames or [])
            if missing:
                fail(f"source schema is missing columns: {', '.join(sorted(missing))}")
            return list(reader)
    except (OSError, UnicodeError, csv.Error) as error:
        fail(f"could not read source CSV: {error}")


def prepare(rows: list[dict[str, str]]) -> list[dict[str, object]]:
    prepared: list[dict[str, object]] = []
    seen: set[tuple[str, str, str, str]] = set()

    for row_number, row in enumerate(rows, start=2):
        raw_cpv = row.get("4_variable_attribute_code", "")
        if raw_cpv not in CPV_DIVISIONS:
            continue
        if row.get("time") != "2024":
            continue

        context = f"source row {row_number}"
        cpv_source_label, cpv_division, cpv_label = CPV_DIVISIONS[raw_cpv]
        buyer_code = row.get("3_variable_attribute_code", "")
        quarter_code = row.get("1_variable_attribute_code", "")
        buyer_mapping = BUYER_LEVELS.get(buyer_code)
        quarter_mapping = QUARTERS.get(quarter_code)
        if buyer_mapping is None:
            fail(f"{context}: unknown or missing buyer-level code")
        if quarter_mapping is None:
            fail(f"{context}: unknown or missing quarter code")

        buyer_source_label, buyer_label = buyer_mapping
        quarter_source_label, quarter = quarter_mapping
        checks = (
            ("1_variable_attribute_label", quarter_source_label),
            ("2_variable_attribute_code", "DG"),
            ("3_variable_attribute_label", buyer_source_label),
            ("4_variable_attribute_label", cpv_source_label),
        )
        for field, expected in checks:
            if row.get(field) != expected:
                fail(f"{context}: unexpected or missing {field}")

        raw_value = (row.get("value") or "").strip()
        if not raw_value:
            fail(f"{context}: CPV mentions value is missing")
        if not raw_value.isdecimal():
            fail(f"{context}: invalid CPV mentions value")

        quality_flag = (row.get("value_q") or "").strip()
        if not quality_flag:
            fail(f"{context}: quality flag is missing")

        dimension = ("2024", quarter, buyer_code, cpv_division)
        if dimension in seen:
            fail(f"{context}: duplicate dimension combination {dimension}")
        seen.add(dimension)

        prepared.append(
            {
                "year": "2024",
                "quarter": quarter,
                "buyer_level_code": buyer_code,
                "buyer_level": buyer_label,
                "cpv_division": cpv_division,
                "cpv_label": cpv_label,
                "cpv_mentions": int(raw_value),
                "quality_flag": quality_flag,
            }
        )

    if len(prepared) != 32:
        fail(f"expected 32 selected rows, found {len(prepared)}")

    expected_dimensions = {
        ("2024", quarter, buyer_code, cpv)
        for quarter in ("Q1", "Q2", "Q3", "Q4")
        for buyer_code in BUYER_LEVELS
        for cpv in ("48", "72")
    }
    if seen != expected_dimensions:
        fail("selected rows do not cover the expected year, quarters, buyers and CPV divisions")

    ordered_quarters = {f"Q{number}": number for number in range(1, 5)}
    prepared.sort(
        key=lambda item: (
            item["year"],
            ordered_quarters[str(item["quarter"])],
            str(item["buyer_level_code"]),
            int(str(item["cpv_division"])),
        )
    )
    validate_totals(prepared)
    return prepared


def validate_totals(rows: list[dict[str, object]]) -> None:
    totals = {cpv: {quarter: 0 for quarter in ("Q1", "Q2", "Q3", "Q4")} for cpv in ("48", "72")}
    for row in rows:
        cpv = str(row["cpv_division"])
        quarter = str(row["quarter"])
        totals[cpv][quarter] += int(row["cpv_mentions"])

    if totals != EXPECTED_QUARTERLY:
        fail(f"quarterly totals differ from audited values: {totals}")
    annual = {cpv: sum(quarters.values()) for cpv, quarters in totals.items()}
    if annual != EXPECTED_ANNUAL:
        fail(f"annual totals differ from audited values: {annual}")


def write_output(rows: list[dict[str, object]]) -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    try:
        with OUTPUT.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.DictWriter(
                output_file,
                fieldnames=OUTPUT_FIELDS,
                delimiter=",",
                lineterminator="\n",
            )
            writer.writeheader()
            writer.writerows(rows)
    except (OSError, csv.Error) as error:
        fail(f"could not write output CSV: {error}")


def main() -> None:
    rows = prepare(read_source())
    write_output(rows)
    print(f"Wrote {len(rows)} rows to {OUTPUT.relative_to(ROOT)}")
    for cpv, quarters in EXPECTED_QUARTERLY.items():
        print(f"CPV {cpv}: quarterly={quarters}; annual={EXPECTED_ANNUAL[cpv]}")


if __name__ == "__main__":
    main()
