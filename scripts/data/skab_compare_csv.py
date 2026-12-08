"""Verify and compare selected SKAB CSVs from two upstream snapshots."""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


GIT_SHA = re.compile(r"[0-9a-f]{40}")
TIMESTAMP = "datetime"
LABELS = ("anomaly", "changepoint")
RELATIVE_TOLERANCE = Decimal("1e-12")
ABSOLUTE_TOLERANCE = Decimal("1e-12")


def read_snapshot(path, expected_blob):
    raw = path.read_bytes()
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
    if blob != expected_blob:
        raise ValueError(f"{path}: Git blob mismatch (expected {expected_blob}, got {blob})")

    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""),
                            delimiter=";", strict=True)
    columns = reader.fieldnames
    if not columns or TIMESTAMP not in columns or len(columns) < 2:
        raise ValueError(f"{path}: expected datetime and numeric columns")
    if "" in columns or len(columns) != len(set(columns)):
        raise ValueError(f"{path}: empty or duplicated column name")

    rows = {}
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f"{path}:{reader.line_num}: wrong number of fields")
        try:
            timestamp = datetime.fromisoformat(row.pop(TIMESTAMP))
            values = {key: Decimal(value) for key, value in row.items()}
        except (InvalidOperation, ValueError) as error:
            raise ValueError(f"{path}:{reader.line_num}: invalid timestamp or number") from error
        if timestamp.tzinfo is not None or timestamp.microsecond:
            raise ValueError(f"{path}:{reader.line_num}: expected a whole-second timestamp without an offset")
        if timestamp in rows:
            raise ValueError(f"{path}:{reader.line_num}: duplicate timestamp {timestamp}")
        if not all(value.is_finite() for value in values.values()):
            raise ValueError(f"{path}:{reader.line_num}: nonfinite number")
        rows[timestamp] = values
    if not rows:
        raise ValueError(f"{path}: no data rows")

    timestamps = list(rows)
    steps = Counter(int((right - left).total_seconds())
                    for left, right in zip(timestamps, timestamps[1:]))
    summary = {
        "git_blob_sha": blob,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size_bytes": len(raw),
        "columns": columns,
        "row_count": len(rows),
        "min_timestamp": min(rows).isoformat(sep=" "),
        "max_timestamp": max(rows).isoformat(sep=" "),
        "adjacent_step_seconds_counts": dict(sorted(steps.items())),
        "label_counts": {
            name: {str(value.normalize()): count for value, count in sorted(
                Counter(row[name] for row in rows.values()).items())}
            for name in LABELS if name in columns
        },
    }
    return raw, rows, summary


def compare_numbers(earlier, later, common_times, numeric_columns):
    if not common_times or not numeric_columns:
        return None

    comparison = {}
    for column in sorted(numeric_columns):
        exact_changes = 0
        changes_over_tolerance = 0
        max_delta = Decimal(0)
        for time in common_times:
            first = earlier[time][column]
            second = later[time][column]
            delta = abs(first - second)
            tolerance = max(ABSOLUTE_TOLERANCE, RELATIVE_TOLERANCE * max(abs(first), abs(second)))
            exact_changes += first != second
            changes_over_tolerance += delta > tolerance
            max_delta = max(max_delta, delta)
        comparison[column] = {
            "different_decimal_values": exact_changes,
            "different_beyond_tolerance": changes_over_tolerance,
            "max_absolute_delta": str(max_delta.normalize()),
        }
    return comparison


def compare_pair(label, earlier_file, earlier_blob, later_file, later_blob):
    earlier_raw, earlier, earlier_summary = read_snapshot(earlier_file, earlier_blob)
    later_raw, later, later_summary = read_snapshot(later_file, later_blob)
    common_times = earlier.keys() & later.keys()
    columns = (set(earlier_summary["columns"]) & set(later_summary["columns"])) - {TIMESTAMP}
    return {
        "path": label,
        "earlier": earlier_summary,
        "later": later_summary,
        "equal_after_normalizing_line_endings": earlier_raw.splitlines() == later_raw.splitlines(),
        "equal_columns": earlier_summary["columns"] == later_summary["columns"],
        "equal_timestamp_sequence": tuple(earlier) == tuple(later),
        "common_timestamps": len(common_times),
        "timestamps_only_earlier": len(earlier.keys() - later.keys()),
        "timestamps_only_later": len(later.keys() - earlier.keys()),
        "numeric_changes_at_common_timestamps": compare_numbers(earlier, later, common_times, columns),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--earlier-commit", required=True, help="Earlier source commit SHA")
    parser.add_argument("--later-commit", required=True, help="Later source commit SHA")
    parser.add_argument("--pair", required=True, action="append", nargs=5,
                        metavar=("CSV_PATH", "EARLIER_FILE", "EARLIER_BLOB", "LATER_FILE", "LATER_BLOB"),
                        help="Repository-relative CSV path, both local files and their expected blob SHAs")
    parser.add_argument("--output", required=True, type=Path, help="Path to the UTF-8/LF JSON receipt")
    args = parser.parse_args(argv)

    if not all(GIT_SHA.fullmatch(sha) for sha in (args.earlier_commit, args.later_commit)):
        parser.error("source commits must be full lowercase Git SHAs")
    labels = set()
    samples = []
    try:
        for label, earlier_file, earlier_blob, later_file, later_blob in sorted(args.pair):
            if (not label.startswith("data/") or not label.endswith(".csv") or "\\" in label
                    or {"", ".", ".."}.intersection(label.split("/")) or label in labels):
                raise ValueError(f"invalid or repeated CSV path {label!r}")
            if not all(GIT_SHA.fullmatch(sha) for sha in (earlier_blob, later_blob)):
                raise ValueError(f"{label}: expected full lowercase Git blob SHAs")
            earlier_path, later_path = Path(earlier_file), Path(later_file)
            if args.output.resolve() in (earlier_path.resolve(), later_path.resolve()):
                raise ValueError("--output must be distinct from all CSV inputs")
            labels.add(label)
            samples.append(compare_pair(label, earlier_path, earlier_blob, later_path, later_blob))

        receipt = {
            "schema_version": 1,
            "scope": "Selected SKAB paths; the TinyAD sample subset is unverified.",
            "earlier_commit": args.earlier_commit,
            "later_commit": args.later_commit,
            "numeric_tolerance": {"relative": str(RELATIVE_TOLERANCE), "absolute": str(ABSOLUTE_TOLERANCE)},
            "samples": samples,
        }
        with args.output.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(receipt, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except (OSError, ValueError, csv.Error, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
