# Upstream notes

Obstacles met in other people's papers, data and code while reproducing TinyAD.
An entry is added when the obstacle is met, with what was seen and what was tried.
Only obstacles actually met are recorded here; our own failures go to
`limitations.md`.

Status values: `open` (evidence still being gathered), `ready` (could be sent),
`sent` (link and date recorded), `answered` (response recorded), `dropped`
(reason recorded).

## U1. No official TinyAD repository found in the sources checked

- **Target**: the paper's authors. No official repository was found to open an
  issue against.
- **Seen**: arXiv:2303.03611v1 contains no code or repository link. A check of
  the corresponding author's public publication list on 2026-12-06 found none
  either.
- **Effect**: every implementation choice here is rebuilt from the paper text;
  see `docs/paper-facts.md`.
- **Status**: open. To be asked together with U2.

## U2. Settings the paper does not fix, and places where it disagrees with itself

- **Target**: the paper's authors, by email.
- **Seen** (details in `docs/paper-facts.md` §3, §6 and §7):
  - which SKAB files and rows make up the 18,161 points;
  - the exact layer list, pooling and fully connected widths per dataset;
  - for the same DW-CNN and the same peak-memory definition, applying the printed
    per-layer rules, patch-only peak memory should fall by at most the factor
    m = 3, but Fig. 8 shows larger drops (Yahoo 289.7 → 86.4 kB, 3.35×; SWaT(2)
    84.2 → 27.5 kB, 3.06×). Recorded as a discrepancy to check with our own
    calculation, not yet as an error;
  - peak-memory reduction stated as 2–5× in the abstract and §IV-B4 but 2–7× in §VI;
  - SWaT(2) DW-CNN peak memory is 84.6 kB in Table IV and 84.2 kB in Fig. 8.
- **Status**: open. Sent by the author, once the first reproduction report exists,
  so the questions can point at concrete numbers.

## U3. SKAB data files were regenerated without a change note we could find

- **Target**: `waico/SKAB`.
- **Seen**: commit `8723346f76` (2021-01-18) and commit `2778b44` (2022-03-26)
  each have 35 CSV files under `data/`. The 26 paths present in both all have
  different Git blobs, and each side has 9 paths the other lacks; the files were
  rewritten on 2022-02-12/13. The repository files and commit messages we checked
  do not explain what changed. The TinyAD paper cites the 2020 release, so it is
  unclear which generation it used.
- **Sample check** (`results/preparation/skab_u3_sample_comparison.json`, two
  paths only): the change is not only formatting or line endings.
  - `data/valve1/1.csv`: the same 1,145 timestamps and labels in both
    generations. Most numeric differences are at the 1e-14 level or below, but
    `Current` and `Voltage` differ beyond tolerance at 2 timestamps each, by up
    to 236.13. The `Volume Flow RateRMS` signal we use changes by at most 2e-15.
  - `data/other/11.csv`: 665 rows in the earlier generation and 1,190 in the
    later one, with no timestamp in common, so the values cannot be aligned.
  - The other 24 shared paths have not been compared.
- **To do before sending**: decide whether to compare the remaining paths;
  search existing issues; read the contribution guidelines.
- **Status**: open.
