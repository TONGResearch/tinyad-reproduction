import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.data import skab_provenance


SCRIPT = Path(skab_provenance.__file__).resolve()
TREE = "0" * 40


def csv_entry(path="data/run.csv", sha="1" * 40, size=24):
    return {"path": path, "mode": "100644", "type": "blob", "sha": sha, "size": size}


def write_tree(path, entries, *, tree=TREE, truncated=False):
    listing = {"sha": tree, "truncated": truncated, "tree": entries}
    path.write_text(json.dumps(listing), encoding="utf-8", newline="\n")


class SKABProvenanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.tree_file = self.directory / "tree.json"

    def test_identical_inventory(self):
        write_tree(self.tree_file, [csv_entry()])
        inventory = skab_provenance.read_inventory(self.tree_file, TREE)
        diff = skab_provenance.compare_inventories(inventory, inventory)
        self.assertEqual(diff["identical_blob_count"], 1)
        self.assertEqual(diff["identical_paths"], ["data/run.csv"])
        self.assertFalse(diff["changed_paths"] or diff["left_only_paths"] or diff["right_only_paths"])

    def test_changed_blob_and_paths_present_on_one_side(self):
        left_path = self.directory / "left.json"
        write_tree(left_path, [csv_entry(), csv_entry("data/left.csv")])
        write_tree(self.tree_file, [csv_entry(sha="2" * 40), csv_entry("data/right.csv")])
        left = skab_provenance.read_inventory(left_path, TREE)
        right = skab_provenance.read_inventory(self.tree_file, TREE)
        diff = skab_provenance.compare_inventories(left, right)
        self.assertEqual(diff["identical_blob_count"], 0)
        self.assertEqual(diff["changed_paths"], ["data/run.csv"])
        self.assertEqual(diff["left_only_paths"], ["data/left.csv"])
        self.assertEqual(diff["right_only_paths"], ["data/right.csv"])

    def test_rejects_truncated_tree(self):
        write_tree(self.tree_file, [csv_entry()], truncated=True)
        with self.assertRaisesRegex(ValueError, "complete recursive tree"):
            skab_provenance.read_inventory(self.tree_file, TREE)

    def test_rejects_wrong_tree_sha(self):
        write_tree(self.tree_file, [csv_entry()], tree="f" * 40)
        with self.assertRaisesRegex(ValueError, "expected tree"):
            skab_provenance.read_inventory(self.tree_file, TREE)

    def test_rejects_path_escape_or_duplicates(self):
        for entries in [
            [csv_entry("data/../escape.csv")],
            [csv_entry("data/dir\\escape.csv")],
            [csv_entry(), csv_entry()],
        ]:
            with self.subTest(entries=entries):
                write_tree(self.tree_file, entries)
                with self.assertRaisesRegex(ValueError, "invalid or repeated CSV path"):
                    skab_provenance.read_inventory(self.tree_file, TREE)

    def test_cli_writes_identical_utf8_lf_receipts(self):
        argv = [sys.executable, str(SCRIPT)]
        for flag, source in zip(("submission", "candidate", "earlier"), skab_provenance.SOURCES.values()):
            fixture = self.directory / f"{flag}.json"
            write_tree(fixture, [csv_entry("data/café.csv")], tree=source["tree"])
            argv.extend([f"--{flag}", str(fixture)])
        first = self.directory / "first.json"
        second = self.directory / "second.json"
        subprocess.run([*argv, "--output", str(first)], check=True)
        subprocess.run([*argv, "--output", str(second)], check=True)
        content = first.read_bytes()
        self.assertEqual(content, second.read_bytes())
        self.assertNotIn(b"\r", content)
        self.assertIn("café.csv".encode("utf-8"), content)
        self.assertFalse(content.startswith(b"\xef\xbb\xbf"))
        self.assertFalse(json.loads(content)["paper_subset_verified"])
