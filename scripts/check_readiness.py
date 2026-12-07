"""Report whether the study settings a phase depends on are fixed.

Every item tracked in TRACKED_ITEMS must appear in configs/study.json either
as a resolved setting or as an unresolved item that blocks its phase. A phase
is ready when every tracked item for that phase or an earlier one is resolved.
"Ready" means the settings are recorded; it does not by itself make a result
comparable with the paper.

Exit codes:
  0  ready
  2  the configuration is valid, but items for the phase are still open
  1  the configuration is missing, incomplete or invalid
"""

import argparse
import json
import math
import sys
from pathlib import Path

SOURCES = ("paper", "inferred", "decision", "author")
PHASES = (1, 2, 3)
TOP_LEVEL_KEYS = ("schema_version", "paper", "dataset", "frozen", "settings", "unresolved")
SETTING_KEYS = {"value", "source", "where"}
ITEM_KEYS = {"id", "question", "blocks_phase"}
SPLIT_KEYS = {"train", "validation", "test"}
SUPPORTED_PRECISIONS = ("float32",)

# Settings the paper states outright; without them no result is comparable.
REQUIRED_SETTINGS = ("split_fractions", "window_length", "precision", "patches")

# Decisions the paper leaves open, and the phase whose results depend on each.
# An item may only leave `unresolved` by moving into `settings`.
TRACKED_ITEMS = {
    "layers": 1,
    "kilobyte": 1,
    "fc_in_peak_memory": 1,
    "skab_subset": 2,
    "objective": 2,
    "window_labels_and_stride": 2,
    "split_order": 2,
    "normalisation": 2,
    "training": 2,
    "score_threshold_f1": 2,
    "board_toolchain": 3,
}


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    # Integers are always finite; math.isfinite would overflow on huge JSON integers.
    return _is_int(value) or (isinstance(value, float) and math.isfinite(value))


def _is_empty(value):
    """True for values that record no decision: null, blank text, empty containers."""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False


def _is_phase(value):
    return _is_int(value) and value in PHASES


def _non_empty_text(value):
    return isinstance(value, str) and value.strip() != ""


def _check_required_value(name, value):
    """Return a problem with a required setting's value, or None."""
    if name in ("window_length", "patches"):
        if not _is_int(value) or value < 1:
            return f"setting {name}: value must be a positive integer"
    elif name == "precision":
        if value not in SUPPORTED_PRECISIONS:
            return f"setting {name}: value must be one of {', '.join(SUPPORTED_PRECISIONS)}"
    elif name == "split_fractions":
        if not isinstance(value, dict) or set(value) != SPLIT_KEYS:
            return f"setting {name}: value must map exactly train, validation and test"
        parts = list(value.values())
        if not all(_is_number(part) and 0 < part < 1 for part in parts):
            return f"setting {name}: each fraction must be a number between 0 and 1"
        if not math.isclose(sum(parts), 1.0, abs_tol=1e-9):
            return f"setting {name}: fractions must sum to 1"
    return None


def validate(config):
    """Return a list of problems; an empty list means the configuration is valid."""
    if not isinstance(config, dict):
        return ["configuration must be a JSON object"]
    missing = [key for key in TOP_LEVEL_KEYS if key not in config]
    if missing:
        return [f"missing top-level key: {key}" for key in missing]

    errors = []
    if config["schema_version"] != 1:
        errors.append("schema_version must be 1")
    if not isinstance(config["frozen"], bool):
        errors.append("frozen must be true or false")
    paper = config["paper"]
    if not isinstance(paper, dict) or not _non_empty_text(paper.get("id")):
        errors.append("paper must be an object with a non-empty id")
    if not _non_empty_text(config["dataset"]):
        errors.append("dataset must be non-empty text")

    settings = config["settings"]
    if not isinstance(settings, dict):
        errors.append("settings must be an object")
        settings = {}
    for name in REQUIRED_SETTINGS:
        if name not in settings:
            errors.append(f"setting {name}: required")
    for name, entry in settings.items():
        if not isinstance(entry, dict) or set(entry) != SETTING_KEYS:
            errors.append(f"setting {name}: needs exactly value, source and where")
            continue
        if entry["source"] not in SOURCES:
            errors.append(f"setting {name}: source must be one of {', '.join(SOURCES)}")
        if not _non_empty_text(entry["where"]):
            errors.append(f"setting {name}: where must say where the value comes from")
        if name in REQUIRED_SETTINGS:
            problem = _check_required_value(name, entry["value"])
            if problem:
                errors.append(problem)
        elif name in TRACKED_ITEMS and _is_empty(entry["value"]):
            errors.append(f"setting {name}: a resolved item needs a non-empty value")

    unresolved = config["unresolved"]
    if not isinstance(unresolved, list):
        errors.append("unresolved must be a list")
        unresolved = []
    seen = set()
    for position, item in enumerate(unresolved):
        if not isinstance(item, dict) or not ITEM_KEYS <= set(item):
            errors.append(f"unresolved[{position}]: needs id, question and blocks_phase")
            continue
        item_id = item["id"]
        if not _non_empty_text(item_id):
            errors.append(f"unresolved[{position}]: id must be non-empty text")
            continue
        if item_id in seen:
            errors.append(f"unresolved item {item_id}: listed twice")
        seen.add(item_id)
        if item_id in settings:
            errors.append(f"unresolved item {item_id}: also present in settings")
        if not _non_empty_text(item["question"]):
            errors.append(f"unresolved item {item_id}: question must be non-empty text")
        if not _is_phase(item["blocks_phase"]):
            errors.append(f"unresolved item {item_id}: blocks_phase must be 1, 2 or 3")
        elif item_id in TRACKED_ITEMS and item["blocks_phase"] != TRACKED_ITEMS[item_id]:
            errors.append(
                f"unresolved item {item_id}: blocks_phase must be {TRACKED_ITEMS[item_id]}"
            )

    for item_id in TRACKED_ITEMS:
        if item_id not in settings and item_id not in seen:
            errors.append(f"item {item_id}: neither resolved in settings nor listed as unresolved")

    if config["frozen"] is True and unresolved:
        errors.append("frozen is true but unresolved items remain")
    return errors


def open_items(config, phase=None):
    """Items that block the given phase (or any phase when phase is None)."""
    return [
        item
        for item in config["unresolved"]
        if phase is None or item["blocks_phase"] <= phase
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/study.json", help="path to the study configuration")
    parser.add_argument("--phase", type=int, choices=PHASES, help="check one phase instead of the whole study")
    args = parser.parse_args(argv)

    try:
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"invalid: cannot read {args.config}: {exc}")
        return 1

    errors = validate(config)
    if errors:
        print(f"invalid: {args.config}")
        for error in errors:
            print(f"  - {error}")
        return 1

    blocking = open_items(config, args.phase)
    scope = f"phase {args.phase}" if args.phase is not None else "the whole study"
    if blocking:
        print(f"not ready for {scope}: {len(blocking)} open item(s)")
        for item in blocking:
            print(f"  - [phase {item['blocks_phase']}] {item['id']}: {item['question']}")
        return 2
    if args.phase is None and not config["frozen"]:
        print("not ready for the whole study: settings are not frozen")
        return 2
    print(f"ready for {scope}: every tracked setting is recorded as resolved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
