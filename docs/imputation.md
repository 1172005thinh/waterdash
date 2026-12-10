# Imputation of missing weekly measurements

How waterdash fills gaps in the weekly water-quality series, how the method was
chosen, and what it does **not** do. Numbers below come from the full v2
`weekly.csv` (149 sites, 2007-10-29 → 2018-12-24).

## Problem

Each site reports four indicators (CODMn, NH4N, DO, pH) once a week. On the
complete weekly grid of every site (first to last report) there are 293,612
cells; 217,738 hold a usable real value and **75,874 are empty**:

- whole weeks not reported — the dominant case (125 weeks have no data at any
  site; the longest outages are 2016-05-16 → 2016-12-19 and 2017-02-20 → 2017-07-17);
- an indicator not measured in a reported week (~0.5%);
- values removed as `invalid` by the cleaning rules (13 values).

## Rules

1. **Temporal, per series.** Each site × indicator series is filled on its own,
   using only its own past and future real values.
2. **Only short, bounded gaps.** A run of empty weeks is filled only if it is at
   most **4 weeks** long and has a real value on both sides. Leading/trailing gaps
   and long outages stay empty — the dashboard shows them as missing.
3. **Real data is never changed.** Filled values live in a separate table
   (`imputed_values`) and the API marks them `is_imputed: true` with the method.
   A real value — including `suspect` ones — always wins.
4. **Physically valid output.** Filled values are clipped to each indicator's
   valid range (e.g. DO ≥ 0).

Result: **28,065 values filled (37.0% of empty cells)**; the remaining 63% are
in long outages or at series edges and intentionally stay missing.

## Candidate methods

| Method | Idea |
|---|---|
| `locf` | Repeat the last real value (simplest baseline). |
| `linear` | Straight line between the real values on both sides of the gap. |
| `seasonal` | Fit a yearly cycle `a + b·sin + c·cos` per series (least squares), interpolate the deviation from it linearly, add the cycle back. Falls back to `linear` with < 52 real points. |

## Evaluation (masked)

For every series and gap length L = 1…8 weeks, up to 20 non-overlapping windows
of L **real** values (each with real values on both sides) are hidden; every
method re-fills them; errors are measured against the hidden truth. The yearly
cycle is refitted on the masked series, so hidden values never leak. Seed 42.

Metrics: MAE, RMSE and nMAE (MAE ÷ the indicator's standard deviation over all
sites — a rough scale for comparing indicators; it is pooled across sites, so it
understates error for indicators that vary mostly between sites, like CODMn).

| Indicator | Gap (weeks) | n | LOCF MAE | Linear MAE | Seasonal MAE | Linear vs LOCF | Linear RMSE | Linear nMAE |
|---|---|---|---|---|---|---|---|---|
| CODMn | 1 | 2951 | 0.830 | 0.642 | 0.642 | -23% | 2.010 | 0.104 |
| CODMn | 2 | 5810 | 0.962 | 0.757 | 0.758 | -21% | 2.289 | 0.123 |
| CODMn | 3 | 8514 | 1.046 | 0.764 | 0.765 | -27% | 2.206 | 0.124 |
| CODMn | 4 | 11116 | 1.058 | 0.836 | 0.836 | -21% | 2.540 | 0.136 |
| CODMn | 5 | 13765 | 1.088 | 0.861 | 0.862 | -21% | 2.557 | 0.140 |
| CODMn | 6 | 16062 | 1.168 | 0.882 | 0.883 | -24% | 2.489 | 0.143 |
| CODMn | 7 | 17878 | 1.263 | 0.916 | 0.918 | -27% | 2.570 | 0.149 |
| CODMn | 8 | 19960 | 1.287 | 0.997 | 0.998 | -23% | 3.076 | 0.162 |
| NH4N | 1 | 2952 | 0.223 | 0.168 | 0.168 | -25% | 0.716 | 0.079 |
| NH4N | 2 | 5826 | 0.256 | 0.193 | 0.193 | -25% | 0.816 | 0.090 |
| NH4N | 3 | 8496 | 0.262 | 0.203 | 0.203 | -23% | 0.772 | 0.095 |
| NH4N | 4 | 11128 | 0.276 | 0.218 | 0.219 | -21% | 0.843 | 0.102 |
| NH4N | 5 | 13760 | 0.301 | 0.226 | 0.226 | -25% | 0.893 | 0.106 |
| NH4N | 6 | 16044 | 0.310 | 0.231 | 0.232 | -26% | 0.838 | 0.108 |
| NH4N | 7 | 17850 | 0.334 | 0.247 | 0.248 | -26% | 0.971 | 0.116 |
| NH4N | 8 | 19840 | 0.366 | 0.276 | 0.276 | -25% | 1.036 | 0.129 |
| DO | 1 | 2941 | 0.731 | 0.544 | 0.544 | -26% | 0.878 | 0.211 |
| DO | 2 | 5802 | 0.856 | 0.632 | 0.632 | -26% | 1.001 | 0.245 |
| DO | 3 | 8496 | 0.927 | 0.667 | 0.667 | -28% | 1.060 | 0.259 |
| DO | 4 | 11136 | 1.009 | 0.727 | 0.726 | -28% | 1.124 | 0.282 |
| DO | 5 | 13740 | 1.084 | 0.771 | 0.771 | -29% | 1.206 | 0.299 |
| DO | 6 | 16002 | 1.154 | 0.823 | 0.822 | -29% | 1.277 | 0.320 |
| DO | 7 | 17864 | 1.211 | 0.852 | 0.849 | -30% | 1.309 | 0.331 |
| DO | 8 | 19776 | 1.275 | 0.901 | 0.897 | -29% | 1.375 | 0.350 |
| pH | 1 | 2950 | 0.151 | 0.116 | 0.116 | -23% | 0.183 | 0.212 |
| pH | 2 | 5818 | 0.177 | 0.138 | 0.138 | -22% | 0.205 | 0.252 |
| pH | 3 | 8493 | 0.205 | 0.151 | 0.152 | -26% | 0.230 | 0.277 |
| pH | 4 | 11108 | 0.209 | 0.160 | 0.161 | -23% | 0.240 | 0.293 |
| pH | 5 | 13750 | 0.222 | 0.172 | 0.172 | -23% | 0.256 | 0.314 |
| pH | 6 | 16044 | 0.239 | 0.180 | 0.181 | -25% | 0.264 | 0.330 |
| pH | 7 | 17878 | 0.251 | 0.188 | 0.188 | -25% | 0.274 | 0.343 |
| pH | 8 | 19928 | 0.268 | 0.197 | 0.198 | -26% | 0.286 | 0.361 |

MAE/RMSE are in the indicator's unit (mg/L; pH units for pH). The same table is
served live by `GET /api/v1/imputation`.

## Findings

- **Linear interpolation beats LOCF by 21–30% MAE** for every indicator and gap length.
- **The seasonal model adds nothing for short gaps**: its mean MAE over 1–4 week
  gaps is within ±0.1% of linear for all indicators. A 1–4 week gap is too short
  for the yearly cycle to bend the line. Its largest advantage is for DO gaps of
  7–8 weeks, still under 0.5%, and those gaps are not filled anyway.
- **Selection rule:** per indicator, the simplest method whose mean MAE over gaps
  1–4 is within 1% of the best. Result: **`linear` for all four indicators**.
- **Error grows with gap length** (linear MAE at 4 weeks is 30–38% above 1 week),
  which is why filling stops at 4 weeks. 4 weeks also covers about three quarters
  of the site-specific gap runs.
- **RMSE ≫ MAE for CODMn and NH4N**: occasional pollution spikes cannot be
  predicted by interpolation. Filled values represent the typical level, not spikes.

## Limitations

- No spatial information: neighbouring sites are not used (many gaps are
  network-wide, so neighbours are usually missing too).
- Long outages (e.g. most of 2016–2017) are not reconstructed.
- `suspect` values are used as interpolation anchors as published.
- Forecasting (`ml/`) still trains on real values only; using filled values
  there is a separate decision for the ML owner.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.load_weekly                          # evaluate + fill
.\.venv\Scripts\python.exe -m backend.scripts.load_weekly --impute-method seasonal  # force a method
.\.venv\Scripts\python.exe -m backend.scripts.load_weekly --no-impute               # real data only
```

Code: `backend/app/domain/imputation.py` (methods), `backend/app/domain/imputation_eval.py`
(evaluation and selection), `backend/scripts/impute.py` (pipeline step).
