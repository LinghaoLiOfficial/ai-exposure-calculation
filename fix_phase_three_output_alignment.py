#!/usr/bin/env python3

import argparse
import csv
import glob
import json
from pathlib import Path


AI_FIELDS = [
    "ai_usage_rate",
    "ai_irreplaceable_score",
    "fully_based_on_ai",
    "partially_based_on_ai",
    "ai_necessity",
    "ai_necessity_reason",
    "ai_usage_level",
    "ai_usage_level_reason",
]


def is_numeric_or_blank(value: str) -> bool:
    value = (value or "").strip()
    if value == "":
        return True
    try:
        float(value)
        return True
    except ValueError:
        return False


def parse_float(value: str):
    value = (value or "").strip()
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def is_zero(value: str) -> bool:
    number = parse_float(value)
    return number is not None and abs(number) < 1e-12


def is_one(value: str) -> bool:
    number = parse_float(value)
    return number is not None and abs(number - 1.0) < 1e-12


def valid_necessity(value: str) -> bool:
    return (value or "").strip() in {"", "indispensable", "enhancement"}


def valid_usage_level(value: str) -> bool:
    return (value or "").strip() in {"", "fully_based", "partially_based"}


def semantics_score(row: dict) -> int:
    aur = (row["ai_usage_rate"] or "").strip()
    ais = (row["ai_irreplaceable_score"] or "").strip()
    fb = (row["fully_based_on_ai"] or "").strip()
    pb = (row["partially_based_on_ai"] or "").strip()
    an = (row["ai_necessity"] or "").strip()
    aul = (row["ai_usage_level"] or "").strip()

    if aur == ais == fb == pb == an == aul == "":
        return 1

    if an == "" and aul == "" and all(is_zero(v) for v in [aur, ais, fb, pb]):
        return 1

    if an == "indispensable":
        if is_one(aur) and is_one(ais) and is_zero(fb) and is_zero(pb):
            return 1
        return 0

    if aul == "fully_based":
        if is_one(aur) and is_zero(ais) and is_one(fb) and is_zero(pb):
            return 1
        return 0

    if aul == "partially_based":
        aur_num = parse_float(aur)
        if aur_num is not None and 0.0 <= aur_num <= 1.0 and is_zero(ais) and is_zero(fb) and is_one(pb):
            return 1
        return 0

    return 0


def schema_score(row: dict) -> int:
    score = 0
    if is_numeric_or_blank(row["ai_usage_rate"]):
        score += 1
    if is_numeric_or_blank(row["ai_irreplaceable_score"]):
        score += 1
    if is_numeric_or_blank(row["fully_based_on_ai"]):
        score += 1
    if is_numeric_or_blank(row["partially_based_on_ai"]):
        score += 1
    if valid_necessity(row["ai_necessity"]):
        score += 1
    if valid_usage_level(row["ai_usage_level"]):
        score += 1
    score += semantics_score(row)
    return score


def build_shifted_candidate(row: dict) -> dict:
    fixed = dict(row)
    fixed["ai_usage_rate"] = row["ai_necessity"]
    fixed["ai_irreplaceable_score"] = row["ai_necessity_reason"]
    fixed["fully_based_on_ai"] = row["ai_usage_level"]
    fixed["partially_based_on_ai"] = row["ai_usage_level_reason"]
    fixed["ai_necessity"] = row["ai_usage_rate"]
    fixed["ai_necessity_reason"] = row["ai_irreplaceable_score"]
    fixed["ai_usage_level"] = row["fully_based_on_ai"]
    fixed["ai_usage_level_reason"] = row["partially_based_on_ai"]
    return fixed


def should_apply_shift(row: dict) -> tuple[bool, str]:
    current = schema_score(row)
    candidate = build_shifted_candidate(row)
    shifted = schema_score(candidate)

    current_bad_signals = [
        not valid_necessity(row["ai_necessity"]),
        not valid_usage_level(row["ai_usage_level"]),
        not is_numeric_or_blank(row["ai_usage_rate"]),
        not is_numeric_or_blank(row["fully_based_on_ai"]),
    ]
    has_bad_signal = any(current_bad_signals)

    if shifted >= 7 and shifted > current and has_bad_signal:
        return True, "shifted_ai_bundle"

    return False, ""


def fix_file(input_path: Path, output_path: Path) -> dict:
    repaired_rows = 0
    total_rows = 0
    reasons = {}

    with input_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fieldnames = reader.fieldnames
        if not fieldnames:
            raise ValueError(f"No header found in {input_path}")

        rows = []
        for line_no, row in enumerate(reader, start=2):
            total_rows += 1
            apply_shift, reason = should_apply_shift(row)
            if apply_shift:
                row = build_shifted_candidate(row)
                repaired_rows += 1
                reasons.setdefault(reason, []).append(line_no)
            rows.append(row)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return {
        "input_file": str(input_path),
        "output_file": str(output_path),
        "total_rows": total_rows,
        "repaired_rows": repaired_rows,
        "repair_reasons": {k: {"count": len(v), "sample_lines": v[:20]} for k, v in reasons.items()},
    }


def main():
    parser = argparse.ArgumentParser(
        description="Repair phase_three_output_data_part_*.csv rows affected by AI field bundle misalignment."
    )
    parser.add_argument(
        "--input-glob",
        default="phase_three_output_data_part_*.csv",
        help="Glob for input CSV files. Default: phase_three_output_data_part_*.csv",
    )
    parser.add_argument(
        "--output-dir",
        default="fixed_phase_three_output",
        help="Directory to write repaired CSV files and summary report.",
    )
    args = parser.parse_args()

    input_files = sorted(Path(".").glob(args.input_glob))
    if not input_files:
        raise SystemExit(f"No files matched: {args.input_glob}")

    output_dir = Path(args.output_dir)
    summaries = []
    total_repaired = 0
    total_rows = 0

    for input_path in input_files:
        output_path = output_dir / input_path.name
        summary = fix_file(input_path, output_path)
        summaries.append(summary)
        total_repaired += summary["repaired_rows"]
        total_rows += summary["total_rows"]

    report = {
        "input_glob": args.input_glob,
        "output_dir": str(output_dir.resolve()),
        "total_files": len(input_files),
        "total_rows": total_rows,
        "total_repaired_rows": total_repaired,
        "files": summaries,
    }

    report_path = output_dir / "repair_summary.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
