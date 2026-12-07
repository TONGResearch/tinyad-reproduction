import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_readiness  # noqa: E402


def minimal_config():
    """A valid, unfrozen configuration with every tracked item still open."""
    return {
        "schema_version": 1,
        "paper": {"id": "arXiv:2303.03611v1"},
        "dataset": "SKAB",
        "frozen": False,
        "settings": {
            "split_fractions": {
                "value": {"train": 0.6, "validation": 0.1, "test": 0.3},
                "source": "paper",
                "where": "§IV-A2",
            },
            "window_length": {"value": 1200, "source": "paper", "where": "§IV-A2"},
            "precision": {"value": "float32", "source": "paper", "where": "Table IV"},
            "patches": {"value": 3, "source": "paper", "where": "§IV-B4"},
        },
        "unresolved": [
            {"id": item_id, "question": f"{item_id}?", "blocks_phase": phase}
            for item_id, phase in check_readiness.TRACKED_ITEMS.items()
        ],
    }


def resolve(config, *item_ids):
    """Move tracked items from unresolved into settings, as a real decision would."""
    for item_id in item_ids:
        config["unresolved"] = [item for item in config["unresolved"] if item["id"] != item_id]
        config["settings"][item_id] = {"value": "chosen", "source": "decision", "where": "test"}
    return config


def resolve_all(config):
    return resolve(config, *check_readiness.TRACKED_ITEMS)


class ValidateTests(unittest.TestCase):
    def assertInvalid(self, config, message=None):
        self.assertTrue(check_readiness.validate(config), message)

    def test_minimal_config_is_valid(self):
        self.assertEqual(check_readiness.validate(minimal_config()), [])

    def test_repository_config_is_valid(self):
        path = ROOT / "configs" / "study.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(check_readiness.validate(config), [])

    def test_setting_without_source_is_rejected(self):
        config = minimal_config()
        del config["settings"]["window_length"]["source"]
        self.assertInvalid(config)

    def test_unknown_source_is_rejected(self):
        config = minimal_config()
        config["settings"]["window_length"]["source"] = "guess"
        self.assertInvalid(config)

    def test_empty_where_is_rejected(self):
        config = minimal_config()
        config["settings"]["window_length"]["where"] = "  "
        self.assertInvalid(config)

    def test_missing_required_setting_is_rejected(self):
        config = minimal_config()
        del config["settings"]["patches"]
        self.assertInvalid(config)

    def test_invalid_required_values_are_rejected(self):
        bad_values = {
            "window_length": [None, 0, -1, 1.5, True, "1200"],
            "patches": [None, 0, True, 3.0],
            "precision": ["", "int8", None],
            "split_fractions": [
                {"train": 0.9, "validation": 0.9, "test": 0.9},
                {"train": 0.6, "validation": 0.4},
                {"train": 0.6, "validation": 0.1, "test": True},
                {"train": 10**400, "validation": 0.1, "test": 0.3},
                [0.6, 0.1, 0.3],
            ],
        }
        for name, values in bad_values.items():
            for value in values:
                with self.subTest(setting=name, value=value):
                    config = minimal_config()
                    config["settings"][name]["value"] = value
                    self.assertInvalid(config)

    def test_empty_paper_or_dataset_is_rejected(self):
        for key, empty in (("paper", {}), ("paper", {"id": " "}), ("dataset", "")):
            with self.subTest(key=key, value=empty):
                config = minimal_config()
                config[key] = empty
                self.assertInvalid(config)

    def test_duplicate_item_is_rejected(self):
        config = minimal_config()
        config["unresolved"].append(copy.deepcopy(config["unresolved"][0]))
        self.assertInvalid(config)

    def test_item_both_settled_and_open_is_rejected(self):
        config = minimal_config()
        config["settings"]["kilobyte"] = {"value": 1024, "source": "decision", "where": "test"}
        self.assertInvalid(config)

    def test_dropping_a_tracked_item_without_resolving_it_is_rejected(self):
        config = minimal_config()
        config["unresolved"] = [item for item in config["unresolved"] if item["id"] != "kilobyte"]
        self.assertInvalid(config)

    def test_moving_a_tracked_item_to_a_later_phase_is_rejected(self):
        config = minimal_config()
        for item in config["unresolved"]:
            if item["id"] == "layers":
                item["blocks_phase"] = 2
        self.assertInvalid(config)

    def test_resolved_item_with_empty_value_is_rejected(self):
        for empty in (None, "", "   ", {}, []):
            with self.subTest(value=empty):
                config = resolve(minimal_config(), "layers")
                config["settings"]["layers"]["value"] = empty
                self.assertInvalid(config)

    def test_resolved_item_may_be_false_or_zero(self):
        for value in (False, 0):
            with self.subTest(value=value):
                config = resolve(minimal_config(), "fc_in_peak_memory")
                config["settings"]["fc_in_peak_memory"]["value"] = value
                self.assertEqual(check_readiness.validate(config), [])

    def test_extra_untracked_item_is_allowed(self):
        config = minimal_config()
        config["unresolved"].append({"id": "extra", "question": "?", "blocks_phase": 3})
        self.assertEqual(check_readiness.validate(config), [])

    def test_frozen_with_open_items_is_rejected(self):
        config = minimal_config()
        config["frozen"] = True
        self.assertInvalid(config)

    def test_phase_must_be_one_to_three(self):
        for bad in (0, 4, True, "1"):
            with self.subTest(blocks_phase=bad):
                config = minimal_config()
                config["unresolved"].append({"id": "extra", "question": "?", "blocks_phase": bad})
                self.assertInvalid(config)


class MainTests(unittest.TestCase):
    def run_main(self, config, *args):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "study.json"
            if isinstance(config, str):
                path.write_text(config, encoding="utf-8")
            else:
                path.write_text(json.dumps(config), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = check_readiness.main(["--config", str(path), *args])
        return code, output.getvalue()

    def test_repository_config_is_blocked_in_phase_one(self):
        config = json.loads((ROOT / "configs" / "study.json").read_text(encoding="utf-8"))
        code, output = self.run_main(config, "--phase", "1")
        self.assertEqual(code, 2)
        self.assertIn("3 open item(s)", output)

    def test_later_phase_is_blocked_by_earlier_items(self):
        code, output = self.run_main(minimal_config(), "--phase", "2")
        self.assertEqual(code, 2)
        self.assertIn("kilobyte", output)
        self.assertIn("objective", output)

    def test_resolving_phase_one_items_unblocks_only_phase_one(self):
        config = resolve(minimal_config(), "layers", "kilobyte", "fc_in_peak_memory")
        code, output = self.run_main(config, "--phase", "1")
        self.assertEqual(code, 0)
        self.assertIn("ready for phase 1", output)
        code, _ = self.run_main(config, "--phase", "2")
        self.assertEqual(code, 2)

    def test_unfrozen_study_is_not_ready_overall(self):
        code, _ = self.run_main(resolve_all(minimal_config()))
        self.assertEqual(code, 2)

    def test_frozen_study_with_everything_resolved_is_ready(self):
        config = resolve_all(minimal_config())
        config["frozen"] = True
        code, _ = self.run_main(config)
        self.assertEqual(code, 0)

    def test_emptied_frozen_config_is_not_ready(self):
        # Regression: an emptied but frozen configuration used to pass as ready.
        config = minimal_config()
        config.update(paper={}, dataset="", settings={}, unresolved=[], frozen=True)
        code, _ = self.run_main(config)
        self.assertEqual(code, 1)

    def test_frozen_config_with_invalid_values_is_not_ready(self):
        # Regression: invalid values with no open items used to pass as ready.
        config = resolve_all(minimal_config())
        config["frozen"] = True
        settings = config["settings"]
        settings["window_length"]["value"] = None
        settings["patches"]["value"] = 0
        settings["precision"]["value"] = ""
        settings["split_fractions"]["value"] = {"train": 0.9, "validation": 0.9, "test": 0.9}
        code, _ = self.run_main(config)
        self.assertEqual(code, 1)

    def test_dropping_open_items_does_not_make_a_phase_ready(self):
        # Regression: deleting phase 1 items without resolving them used to return 0.
        config = minimal_config()
        config["unresolved"] = [item for item in config["unresolved"] if item["blocks_phase"] != 1]
        code, _ = self.run_main(config, "--phase", "1")
        self.assertEqual(code, 1)

    def test_phase_one_resolved_with_empty_values_is_not_ready(self):
        # Regression: phase 1 items moved to settings with empty values used to return 0.
        config = resolve(minimal_config(), "layers", "kilobyte", "fc_in_peak_memory")
        config["settings"]["layers"]["value"] = None
        config["settings"]["kilobyte"]["value"] = " "
        config["settings"]["fc_in_peak_memory"]["value"] = {}
        code, _ = self.run_main(config, "--phase", "1")
        self.assertEqual(code, 1)

    def test_huge_integer_fraction_exits_with_one(self):
        # Regression: a huge JSON integer used to raise OverflowError instead of exiting 1.
        config = minimal_config()
        config["settings"]["split_fractions"]["value"]["train"] = 10**400
        code, _ = self.run_main(config)
        self.assertEqual(code, 1)

    def test_invalid_config_exits_with_one(self):
        config = minimal_config()
        config["frozen"] = "no"
        code, output = self.run_main(config)
        self.assertEqual(code, 1)
        self.assertIn("frozen", output)

    def test_unreadable_json_exits_with_one(self):
        code, _ = self.run_main("{not json")
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
