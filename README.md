# tinyad-reproduction

An independent reproduction of

> Y. Sun, T. Chen, Q. V. H. Nguyen, H. Yin. *TinyAD: Memory-efficient anomaly
> detection for time series data in Industrial IoT.* arXiv:2303.03611, 2023.

This repository is not affiliated with the authors. No official code release
has been found, so everything here is rebuilt from the paper text.

**Question.** TinyAD reports that rescheduling a depthwise CNN lets an anomaly
detector fit in 64 kB of microcontroller SRAM. Can its memory figures be
recomputed from the paper alone, do the paper's own formulas support them, and
does the saving hold when measured on a real STM32F407? The paper itself
reports no hardware measurement.

## Status

The paper has been audited and the study settings are recorded. No model or
memory figure has been reproduced yet.

| Phase | Work | State |
| --- | --- | --- |
| 0 | Audit the paper; record every setting it leaves open; pin the dataset | done |
| 1 | Implement the per-layer peak-memory formulas; back-solve the SKAB architecture; reproduce the Table IV memory columns | next |
| 2 | Train RG-CNN and DW-CNN on SKAB; compare F1 with Table IV | planned |
| 3 | Run the four memory schedules on an STM32F407 and measure peak RAM | planned |

## Findings so far

- **The paper leaves 11 settings open**, including the layer list, whether
  1 kB is 1000 or 1024 bytes, and whether fully connected layers count toward
  peak memory. Each is listed in [`configs/study.json`](configs/study.json)
  with the phase it blocks; [`scripts/check_readiness.py`](scripts/check_readiness.py)
  refuses to call a phase ready while any of its items is open.
- **Two Fig. 8 values exceed the bound of the paper's own formulas.** Under
  the printed per-layer rules, patching with m = 3 can lower peak memory by at
  most 3×, but Fig. 8 reports 3.35× (Yahoo) and 3.06× (SWaT(2)). This will be
  re-checked with our own calculator in Phase 1 before it is called an error.
  See [`docs/paper-facts.md`](docs/paper-facts.md) §6.
- **The SKAB data was regenerated in 2022, and the paper does not say which
  version it used.** No CSV file is byte-identical between the 2021 and 2022
  snapshots. In the two files compared, some values and row sets differ, not
  only formatting. See [`limitations.md`](limitations.md) and U3 in
  [`upstream_notes.md`](upstream_notes.md).

## Requirements

CPython 3.12 on Windows x64, standard library only; see
[`environment/win-x64-requirements.txt`](environment/win-x64-requirements.txt).

## How to rerun

From the repository root:

```powershell
python -B -m unittest tests.test_readiness tests.test_skab_provenance tests.test_skab_compare_csv
python -B scripts/check_readiness.py --phase 1
```

The readiness check exits with 2 and lists the three settings that still block
Phase 1. The SKAB receipts in `results/preparation/` are regenerated with
`scripts/data/skab_provenance.py` and `scripts/data/skab_compare_csv.py`; each
script's `--help` lists its inputs.

## Results table

Empty until Phase 1 writes its first files under `results/raw/`.

## Contributions and license

See [`docs/contributions.md`](docs/contributions.md). Code is MIT-licensed;
see [LICENSE](LICENSE).
