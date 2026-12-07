# TinyAD paper: verified facts and reproduction gaps

**Paper**: Y. Sun, T. Chen, Q. V. H. Nguyen, H. Yin, *TinyAD: Memory-efficient anomaly
detection for time series data in Industrial IoT*, arXiv:2303.03611v1 (7 Mar 2023).
The arXiv comment says it was accepted by IEEE Transactions on Industrial Informatics.
Only v1 exists on arXiv.

**Read**: full text of arXiv v1, 2026-12-06. Section, table and figure numbers below refer to v1.

**Legend**: *NOT STATED* = the paper does not say it; anything we choose for it must be
listed as our decision in the report's Deviations section. *INCONSISTENT* = two places in
the paper disagree, or a value disagrees with the paper's own formula.

---

## 1. What the paper actually measured

| Item | What the paper says | Where |
| --- | --- | --- |
| Physical hardware | None. The target class is "MCU with ≤1 MB Flash and ≤64 kB SRAM"; NodeMCU is named only as an example device class. | §I, §IV-B4 |
| Latency | MCU inference is **simulated** (single-thread and multi-thread pipelines) and compared with on-CPU inference. CPU model NOT STATED. Flash read cost (25 µs per 8 kB page) is taken from a JPL report, not measured. | §IV-C, Table V, ref. [19] |
| Peak memory | Called "peak activation size", reported in kB for **float32**. Per-layer formulas are given (Fig. 4, Fig. 6) and they **include the current layer's weights** (s_k terms). How the numbers were obtained (formula vs. instrumented run) is NOT STATED; we treat them as paper-reported values whose generation method is unspecified. | §I, §III, Fig. 4, Fig. 6, Table IV |
| Inference framework / compiler | NOT STATED. No TFLite Micro, X-CUBE-AI or CMSIS-NN. Weights are stored per layer in a file (".json" given as an example); convolution via im2col. | §I, §III |
| Numeric precision | float32, stated in the header of Table IV's peak-memory column. Quantization appears only in related work. | Table IV, §V |
| Energy | Not reported. | — |
| Code | No official public code was found in the sources checked (arXiv v1 text; the corresponding author's public publication list, 2026-12-06). The paper contains no repository link. | whole paper |

**Consequence for this repository.** The reproduction target for memory, MACs and model
size is the paper-reported values, whose generation method is unspecified; we recompute them
from the printed formulas. Measurements on our STM32F407 are an extension the paper did not
do. They must be reported as "measured on hardware vs. the paper-reported value", never as
"matching the paper's board results".

## 2. Memory model as printed

Notation: N channels, K depthwise multiplier, s_i / s_o activation size of one input / output
channel, s_k size of one kernel, m number of patches. Peak memory = maximum over layers.

| Layer | No rescheduling | In-place | Patch-by-patch + in-place (TinyAD) | Where |
| --- | --- | --- | --- | --- |
| Regular conv (1 → N) | s_i + N(s_o + s_k) | not applicable | (s_i + N·s_o)/m + N·s_k | Fig. 4 |
| Depthwise conv (N → KN) | N·s_i + NK·s_o + NK·s_k | (N+1)·max(s_i, K·s_o) + KN·s_k | (N+1)·max(s_i, K·s_o)/m + KN·s_k | §III-A, §III-C, Fig. 6 |
| Pointwise conv (N → 1) | N(s_i + s_k) + s_o | not applicable | (N·s_i + s_o)/m + N·s_k | Fig. 4 |
| Fully connected | NOT STATED | — | — | — |

- Fig. 4's depthwise row is printed for K = 1: original N(s_i + s_o + s_k), TinyAD (N·s_i + s_o)/m + N·s_k.
- Experiments use **K = 2** (the experiment reported in §IV-B2; per-layer SKAB settings are not
  given) and **m = 3** patches (§IV-B4, Table IV caption).
- Patch sizes are given only for Yahoo (60, 20) and SWaT(3) (421, 1), described as the largest
  patches that fit a 64 kB SRAM budget (§IV-B4).
- Bound implied by these formulas: for every layer, the patched value is at least
  1/m of the unpatched value, so **patch-only peak ≥ unscheduled peak / m**. See §6, item 1.

## 3. Datasets and inputs

| Dataset | Series used | Size | Window L | Model input | Where |
| --- | --- | --- | --- | --- | --- |
| SWaT [16] | sensors FIT 401, LIT 101, LIT 301 → SWaT(1), (2), (3) | ~450,000 points each, 1 Hz, 5–6 days, ~1 % anomalies | 1200 (20 min) | SWaT(1): tri-domain features, 2D CNN. SWaT(2), (3): raw series, 1D CNN | §IV-A1, §IV-A2, §IV-B1, Table IV |
| SKAB [17] | one signal, "RateRMS" | 18,161 points over 5 h, ~50 % anomalies | 1200 | raw series, 1D CNN | same |
| Yahoo Webscope S5, A1 [18] | A1 benchmark (real series) | ~1,500 points per series, 0.2–1 % anomalies | 200 | tri-domain features, 2D CNN | same |

- Split: 60 % train / 10 % validation / 30 % test (§IV-A2).
- Features (§II-B): 12 time-domain statistics (Table I), 4 frequency-domain statistics
  (Table II), DWT wavelet energy at levels 1–3 with db1 and db2.
- NOT STATED: window stride; normalisation; whether the split is chronological; how a window's
  label is derived from point labels; sampling rate of SKAB and Yahoo; shape of the 2D
  tri-domain input (features × time steps).
- Window duration vs. data continuity. The "20 min" given for L = 1200 (§IV-A2) is a
  nominal conversion at one sample per second. Whether the raw series are continuous is a
  separate question. Our observation, not from the paper: SKAB timestamps have one-second
  resolution but contain gaps. At SKAB commit `2778b44`, `data/valve1/1.csv` has 1,145 rows
  between 10:34:33 and 10:54:33 (1,200 s): 1,088 steps of 1 s and 56 steps of 2 s. A
  1,200-sample SKAB window therefore does not always span 20 minutes. The paper does not
  say how gaps are handled.
- Access (our note, not from the paper; confirm when applying): SKAB is public; SWaT is
  distributed by iTrust (SUTD) on request; Yahoo S5 is distributed through Yahoo Webscope
  under a data agreement.

## 4. Model

- Layer sequence of the DW-CNN: Conv1 (regular) → pooling → Conv2 (depthwise) → pooling →
  Conv3 (pointwise) → FC1 → FC2 (Fig. 4, Fig. 9 layer labels, §IV-B).
- 1D kernels for raw series, 2D kernels for tri-domain features (§IV-B).
- Table III (kernel size; number of filters for regular / depthwise models):

| Dataset | Kernel | Regular | Depthwise |
| --- | --- | --- | --- |
| Yahoo | (4, 4) | 32 | 32 |
| SWaT(1) | (5, 5) | 64 | 64 |
| SWaT(2) | 3 | 32 | 64 |
| SWaT(3) | 3 | 64 | 128 |
| SKAB | 3 | 16 | 32 |

- NOT STATED: which layer(s) Table III's filter count applies to; the RG-CNN layer list;
  pooling type and size; stride and padding; FC widths; activations; output head; loss;
  anomaly score and threshold; optimiser, learning rate, epochs, batch size; random seeds;
  number of runs. Hyper-parameters are said to be tuned per dataset, but the search
  procedure is not described (§IV-A2).

## 5. Reproduction targets

### 5.1 Table IV (m = 3; peak memory in kB, float32)

| Dataset | Model | F1 | MACs (M) | Model size (kB) | Peak memory (kB) | Fits 64 kB |
| --- | --- | --- | --- | --- | --- | --- |
| Yahoo (2D) | RG-CNN | 0.691 | 1.80 | 60.2 | 149.3 | no |
| | DW-CNN | 0.707 | 1.02 | 22.4 | 289.7 | no |
| | DW-CNN + TinyAD | 0.707 | 1.02 | 22.4 | 54.0 | yes |
| SWaT(1) (2D) | RG-CNN | 0.891 | 1.12 | 110.8 | 47.1 | yes |
| | DW-CNN | 0.842 | 0.45 | 18.4 | 92.9 | no |
| | DW-CNN + TinyAD | 0.842 | 0.45 | 18.4 | 41.7 | yes |
| SWaT(2) (1D) | RG-CNN | 0.887 | 0.52 | 22.8 | 84.6 | no |
| | DW-CNN | 0.879 | 0.09 | 11.5 | 84.6 | no |
| | DW-CNN + TinyAD | 0.879 | 0.09 | 11.5 | 27.5 | yes |
| SWaT(3) (1D) | RG-CNN | 0.838 | 3.79 | 110.08 | 161.3 | no |
| | DW-CNN | 0.836 | 0.18 | 13.3 | 161.3 | no |
| | DW-CNN + TinyAD | 0.836 | 0.18 | 13.3 | 57.0 | yes |
| SKAB (1D) | RG-CNN | 0.902 | 0.96 | 45.1 | 119.9 | no |
| | DW-CNN | 0.902 | 0.11 | 39.3 | 119.9 | no |
| | DW-CNN + TinyAD | 0.902 | 0.11 | 39.3 | 28.4 | yes |

### 5.2 Fig. 8 (DW-CNN peak memory in kB per strategy, m = 3; RG-CNN for reference)

| Dataset | No rescheduling | In-place | Patch-by-patch | TinyAD (both) | RG-CNN |
| --- | --- | --- | --- | --- | --- |
| Yahoo | 289.7 | 185.5 | 86.4 | 54.0 | 149.3 |
| SWaT(1) | 92.9 | 92.9 | 41.7 | 41.7 | 47.1 |
| SWaT(2) | 84.2 | 84.2 | 27.5 | 27.5 | 84.2 |
| SWaT(3) | 161.3 | 161.3 | 57.0 | 57.0 | 161.3 |
| SKAB | 119.9 | 84.0 | 40.5 | 28.4 | 119.9 |

Text claims tied to Fig. 8 (§IV-B2–4): in-place alone cuts 30–36 % where depthwise
dominates and nothing where regular conv dominates; patch-only cuts 2–3×; TinyAD cuts 2–5×.

### 5.3 Observation that matters for the project plan

Depthwise separable convolution reduces parameters and MACs, but **not** peak memory:
peak memory rises by +93.9 % (Yahoo) and +97.2 % (SWaT(1)) and is unchanged elsewhere
(Fig. 1, Table IV), because the DW models use more filters and, for three datasets, the
regular Conv1 layer dominates the peak. All peak reductions come from the rescheduling.

## 6. Inconsistencies found

1. **Patch-only reduction exceeds the m-fold bound of the paper's own formulas.** With m = 3,
   §2 implies patch-only peak ≥ unscheduled peak / 3. Fig. 8 reports Yahoo 289.7 → 86.4 kB
   (3.35×; the bound is ≥ 96.6 kB) and SWaT(2) 84.2 → 27.5 kB (3.06×; the bound is ≥ 28.1 kB).
   To be re-checked by our calculator in Phase 1 before we call it an error.
2. Peak-memory reduction range: 2–5× (abstract, §IV-B4) vs. 2–7× (§VI). No row in Table IV
   exceeds 5.4×.
3. SWaT(2) DW-CNN peak memory: 84.6 kB in Table IV vs. 84.2 kB in Fig. 8.
4. Printed model-size ratios in Table IV vs. the printed values: Yahoo "×3" (60.2 / 22.4 = 2.7),
   SWaT(1) "×5" (110.8 / 18.4 = 6.0), SWaT(3) "×9" (110.08 / 13.3 = 8.3).
5. Table V, SWaT(2): printed multi-thread gain 25 %, computed 1 − 39.83 / 52.01 = 23.4 %.
6. Dataset count: "4 industrial and 1 commercial" (§IV-A1) vs. "five industrial datasets"
   (Fig. 1 caption).
7. The symbol N means parameter count in §II-A and channel count in §III.

## 7. Open questions (answer, or disclose our choice, before the phase that needs it)

| # | Question | Needed in |
| --- | --- | --- |
| Q1 | Training objective: forecasting with an error threshold (the paper cites DeepAnT [4]) or direct window classification? | Phase 2 (F1) |
| Q2 | How is a window labelled from point labels, and what is the window stride? | Phase 2 |
| Q3 | Exact layer list, pooling and FC widths per dataset. Plan: back-solve from Table IV params, MACs and peak memory. | Phase 1 |
| Q4 | Is 1 kB = 1000 or 1024 bytes? | Phase 1 |
| Q5 | Do FC layers count toward peak memory, and with how much of their weights resident? | Phase 1 |
| Q6 | Shape of the 2D tri-domain input for Yahoo and SWaT(1). | Phase 1 |

Asking the authors for code or settings would settle Q1–Q6. Whether and when to contact them
is the project owner's decision.

## 8. Phases this implies

| Phase | Work | Machine | Data | Board |
| --- | --- | --- | --- | --- |
| 1 | Implement §2 formulas; back-solve architectures; reproduce Table IV MACs, model size and peak memory and Fig. 8 for all five datasets (these depend only on architecture and input shape) | Windows, CPU | none | no |
| 2 | Train RG-CNN and DW-CNN, 3 seeds, F1 vs. Table IV; SKAB first | Windows (CPU or RTX 4060) | SKAB; SWaT / Yahoo once access is granted | no |
| 3 | Implement no-rescheduling / in-place / patch / both in C on STM32F407; measure peak RAM and DWT cycles; compare with Phase 1 numbers | Windows + F407 | from Phase 2 | yes |

STM32F407ZGT6 has 128 kB of contiguous SRAM (SRAM1 112 kB + SRAM2 16 kB) plus 64 kB CCM
(CPU-only). The paper's criterion is 64 kB, so Phase 3 enforces a 64 kB budget for the
"fits" column and reports which region each buffer lives in.
