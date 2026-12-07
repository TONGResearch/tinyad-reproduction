"""Compare the CSV inventories of three pinned SKAB Git trees."""

import argparse
import json
import re
from pathlib import Path


REPOSITORY = "https://api.github.com/repos/waico/SKAB"
SOURCES = {
    "latest_before_submission_source": {
        "commit": "2778b4473e3057e8271fcad5b686be8a8a588755",
        "committer_date_utc": "2022-03-26T20:33:05Z",
        "tree": "86e431b011f1594926771d45e5d6cc799bc257a5",
        "anchor": {
            "manuscript_submission_date": "2022-09-02",
            "paper": "https://arxiv.org/pdf/2303.03611v1",
            "lookup": f"{REPOSITORY}/commits?until=2022-09-02T23%3A59%3A59Z&per_page=1",
        },
    },
    "candidate_source": {
        "commit": "b2c0d46c2971dcbfe71e26087b6d231998bb91c2",
        "committer_date_utc": "2024-08-11T20:53:38Z",
        "tree": "0b35b39c28cf1e046a3e4ea91e41d4babed89246",
    },
    "known_earlier_generation": {
        "commit": "8723346f76678e30bd72027d70886c8762816001",
        "committer_date_utc": "2021-01-18T06:41:17Z",
        "tree": "7c67fe32bc81777af9fe9f04aabe7022ef246ee5",
    },
}
BLOB_SHA = re.compile(r"[0-9a-f]{40}")


def read_inventory(path, expected_tree):
    listing = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(listing, dict) or listing.get("sha") != expected_tree:
        raise ValueError(f"{path}: expected tree {expected_tree}")
    entries = listing.get("tree")
    if listing.get("truncated") is not False or not isinstance(entries, list):
        raise ValueError(f"{path}: expected a complete recursive tree")

    files = {}
    for entry in entries:
        name = entry["path"]
        if not (name.startswith("data/") and name.endswith(".csv")):
            continue
        if "\\" in name or {"", ".", ".."}.intersection(name.split("/")) or name in files:
            raise ValueError(f"{path}: invalid or repeated CSV path {name!r}")
        sha = entry.get("sha")
        size = entry.get("size")
        if (entry.get("type") != "blob" or entry.get("mode") not in {"100644", "100755"}
                or not isinstance(sha, str) or BLOB_SHA.fullmatch(sha) is None
                or type(size) is not int or size < 0):
            raise ValueError(f"{path}: invalid CSV blob metadata for {name}")
        files[name] = {"blob_sha": sha, "size_bytes": size}

    if not files:
        raise ValueError(f"{path}: no CSV blobs under data/")
    return files


def compare_inventories(left, right):
    identical = []
    changed = []
    for path in sorted(left.keys() & right.keys()):
        if left[path] == right[path]:
            identical.append(path)
        else:
            changed.append(path)

    return {
        "left_csv_count": len(left),
        "right_csv_count": len(right),
        "identical_blob_count": len(identical),
        "identical_paths": identical,
        "changed_paths": changed,
        "left_only_paths": sorted(left.keys() - right.keys()),
        "right_only_paths": sorted(right.keys() - left.keys()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", type=Path, required=True, help="Tree before manuscript submission")
    parser.add_argument("--candidate", type=Path, required=True, help="Tree at the study candidate commit")
    parser.add_argument("--earlier", type=Path, required=True, help="Tree before the 2022 data regeneration")
    parser.add_argument("--output", type=Path, required=True, help="Path to the UTF-8/LF JSON receipt")
    args = parser.parse_args()
    paths = (args.submission, args.candidate, args.earlier)
    if args.output.resolve() in {path.resolve() for path in paths}:
        parser.error("--output must be distinct from all tree inputs")

    sources = {}
    inventories = {}
    try:
        for (label, source), path in zip(SOURCES.items(), paths):
            sources[label] = {
                **source,
                "tree_url": f"{REPOSITORY}/git/trees/{source['tree']}?recursive=1",
            }
            inventories[label] = read_inventory(path, source["tree"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))

    submission = inventories["latest_before_submission_source"]
    candidate = inventories["candidate_source"]
    earlier = inventories["known_earlier_generation"]
    receipt = {
        "scope": "Compare path, blob SHA, and byte size for CSV files under data/. See the input trees for each blob.",
        **sources,
        "latest_before_submission_vs_candidate": compare_inventories(submission, candidate),
        "earlier_generation_vs_latest_before_submission": compare_inventories(earlier, submission),
        "paper_subset_verified": False,
    }
    with args.output.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
