import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.data import skab_compare_csv


SCRIPT = Path(skab_compare_csv.__file__).resolve()
HEADER = "datetime;Volume Flow RateRMS;anomaly;changepoint\n"
RUN_START = "2020-03-09 10:34:"


class SKABCompareCSVTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def csv(self, name, body, *, crlf=False):
        raw = (HEADER + body).encode("utf-8")
        if crlf:
            raw = raw.replace(b"\n", b"\r\n")
        path = self.directory / name
        path.write_bytes(raw)
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
        return path, blob

    def test_line_ending_change_keeps_records(self):
        row = f"{RUN_START}33;32.0;0;0\n"
        earlier = self.csv("earlier.csv", row)
        later = self.csv("later.csv", row, crlf=True)
        result = skab_compare_csv.compare_pair("data/valve1/1.csv", *earlier, *later)
        self.assertEqual(result["earlier"]["row_count"], 1)
        self.assertNotEqual(result["earlier"]["git_blob_sha"], result["later"]["git_blob_sha"])
        self.assertTrue(result["equal_after_normalizing_line_endings"])
        self.assertTrue(result["equal_timestamp_sequence"])
        self.assertEqual(result["numeric_changes_at_common_timestamps"]["Volume Flow RateRMS"]
                         ["different_decimal_values"], 0)

    def test_aligns_numeric_changes_and_records_missing_timestamps(self):
        earlier = self.csv("earlier.csv",
                           f"{RUN_START}33;32;0;0\n"
                           f"{RUN_START}35;33;0;0\n"
                           f"{RUN_START}36;34;0;0\n")
        later = self.csv("later.csv",
                         f"{RUN_START}33;32.000000000000001;0;0\n"
                         f"{RUN_START}34;33;0;0\n"
                         f"{RUN_START}36;37;1;1\n")
        result = skab_compare_csv.compare_pair("data/valve1/1.csv", *earlier, *later)
        self.assertEqual(result["earlier"]["adjacent_step_seconds_counts"], {1: 1, 2: 1})
        self.assertEqual(result["later"]["label_counts"]["anomaly"], {"0": 2, "1": 1})
        self.assertEqual(result["common_timestamps"], 2)
        self.assertEqual(result["timestamps_only_earlier"], 1)
        self.assertEqual(result["timestamps_only_later"], 1)
        flow = result["numeric_changes_at_common_timestamps"]["Volume Flow RateRMS"]
        self.assertEqual(flow, {"different_decimal_values": 2,
                                "different_beyond_tolerance": 1, "max_absolute_delta": "3"})

    def test_no_overlap_does_not_compare_values(self):
        earlier = self.csv("earlier.csv", f"{RUN_START}33;32;0;0\n")
        later = self.csv("later.csv", f"{RUN_START}34;32;0;0\n")
        result = skab_compare_csv.compare_pair("data/other/11.csv", *earlier, *later)
        self.assertEqual(result["common_timestamps"], 0)
        self.assertIsNone(result["numeric_changes_at_common_timestamps"])

    def test_rejects_wrong_blob_and_duplicate_timestamp(self):
        row = f"{RUN_START}33;32;0;0\n"
        snapshot = self.csv("duplicated.csv", row + row)
        with self.assertRaisesRegex(ValueError, "Git blob mismatch"):
            skab_compare_csv.read_snapshot(snapshot[0], "0" * 40)
        with self.assertRaisesRegex(ValueError, "duplicate timestamp"):
            skab_compare_csv.read_snapshot(*snapshot)

    def test_cli_writes_byte_identical_multi_pair_receipts(self):
        earlier = self.csv("earlier.csv", f"{RUN_START}33;32;0;0\n")
        later = self.csv("later.csv", f"{RUN_START}34;32;0;0\n")
        files = [str(item) for item in (*earlier, *later)]
        first = self.directory / "first.json"
        second = self.directory / "second.json"
        command = [sys.executable, str(SCRIPT), "--earlier-commit", "1" * 40,
                   "--later-commit", "2" * 40]
        pair_1 = ["--pair", "data/valve1/1.csv", *files]
        pair_2 = ["--pair", "data/other/11.csv", *files]
        subprocess.run([*command, *pair_1, *pair_2, "--output", str(first)], check=True)
        subprocess.run([*command, *pair_2, *pair_1, "--output", str(second)], check=True)
        result = first.read_bytes()
        self.assertEqual(result, second.read_bytes())
        self.assertNotIn(b"\r", result)
        payload = json.loads(result.decode("utf-8"))
        self.assertEqual([sample["path"] for sample in payload["samples"]],
                         ["data/other/11.csv", "data/valve1/1.csv"])
