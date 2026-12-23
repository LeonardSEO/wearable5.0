# Score models

The formulas this repository uses for WHOOP's scores, how they do on data they did not see, and what was tried and ruled out on the
way. Code: `re/score_formulas.py`. Head-to-head with NOOP: `re/noop_compare.py`. Rules against an API snapshot: `re/api_checks.py`.

## Formulas in use

Verdicts follow FINDINGS. Constants marked personal belong to this wearer; a client fills those slots from its own baselines. Results
are leave-one-out unless the row says otherwise.

| Score | Formula | Result |
|---|---|---|
| Sleep need | baseline + debt + strain need − nap asleep | 2.9 min mean against WHOOP's total, chained from its own previous need (28 nights, 26 within 15 min) |
| — baseline | 27834331.1 − 283.8850 k ms, k = UTC days of the onset (personal; refit 25 Nov) | within 2.8 ms on 21 nights, leave-one-out within 3.4 ms. The previous night's value minus 283 or 284 per UTC day is within 1 ms |
| — debt | min(7668000, f (need − asleep)) of the last scored main sleep; f = 9/14 from the seventh main sleep on when its sleep score was 77 or more, else 1/2 | shortfall and cap exact on 31 of 31; the switch right on 22 of 22 deciding nights, found on 19 of them and right on the 3 kept apart |
| — strain need | 6120000 / (1 + e^((17 − s) / 3.5)) ms, s = day strain of the cycle ending at onset. Nothing personal | **Proven**: within 1.1 ms on 30 of 30 nights, strains 4.3 to 16.2 |
| — nap credit | − the nap's asleep time | exact |
| Sleep performance (SP-C2) | 94.81929 − 4.67893 x^−2.88390 + 0.23588 (consistency − 80), x = asleep / need, consistency 0 counts as 80 | leave-one-out on WHOOP's need 25 of 31 within 2 points, mean 1.60. Frozen: 14 of 17 registered nights within 2; the three misses all ran high |
| Recovery | whoop-formulas: a logistic over HRV against its 7- and 30-night medians (linear, squared and over the spread), the spread itself, sleep performance and consistency; constants in `recovery` | never fitted on this wearer: 3.4 points on 21 nights with ten or more before them, 14 within 3, with our own sleep score; fails with less history |
| Day strain (DS-M) | 3.756623 + 8.531223 ln(1 + 0.010644 L), 0 to 21. L = Σ minutes e^(5.991151 (r − 0.5)) for reserve r above 0.323485 (soft edge 0.015) + 2.13351 per minute beyond the first 12 of each lifting or skiing session. r uses the mean resting HR of the last 28 nights and the maximum HR | 0.19 on 30 cycles, 26 within 0.3, worst 1.45; 0.12 on the 21 without skiing or weightlifting. The form was chosen on these cycles |
| Workout strain | the same curve with gate 0.31265 and strap HR − 1.409; muscular load max(0, 2.23425 minutes − 25.96184) | frozen on 18 workouts, scored on 5 withheld ones: 0.23 off, 4 within 0.3 (1.70 without muscular load) |
| Workout zones (ZR-1) | 40/60/70/80/90 % of heart-rate reserve, resting HR 58 (personal), WHOOP's maximum HR | 99.3 % of seconds in WHOOP's zone on the 2 workouts it was chosen on; 86.7 to 100 % on 21 later ones (3.6 % of time misplaced). The frozen bar of 99 % per new workout holds on 4 of 21 |

Leads: the strap's resting HR reads 4.7 bpm below WHOOP's (SD 1.4, 31 nights; 1.1 bpm error after the offset); the band-state sleep
onset lags WHOOP's by 14.1 min on 29 of 31 nights (SD 1.8; 38 and 51 min on the other two).

## Frozen before the night, scored after

| Model | Nights within tolerance |
|---|---|
| Debt | 1/2 or 9/14 of the shortfall, within 1 ms, on every night |
| Baseline | the previous night's value minus 283 or 284 per UTC day: within 1 ms on every night (two steps of 282 since). The line refit on 25 Nov is 3.3 to 6.8 ms off on the 5 nights since: every step there was 283, so it drifts about 0.9 ms per day |
| SN-PE | 18 of 20 within 60 s; both misses ran high above every strain it was fitted on (up to 13.1): +255 s at 16.2, +156 s at 15.6 |
| SP-C2 | 14 of 17 within 2 points; the misses ran high: +6.8 on a night with consistency 67, then +6.3, +3.1 and +2.1 on the three nights of 1–4 Dec |
| REC-PS (no RHR term) | 0 of 4 within 3; retired 17 Nov |
| REC-RHR (multiplicative, with RHR) | 4 of 7 within 3; the three misses all ran high (+3.7, +7.0, +14.3) as HRV rose; retired 25 Nov |
| REC-L | 1 of 9 within 3 (+15.4, −3.1, +1.7, +4.3, +11.9, +9.1, +22.1, +18.5, +22.0); eight of nine ran high |

## A second wearer

[issue #1](https://github.com/LeonardSEO/wearable5.0/issues/1): one WHOOP MG wearer, 660 cycles and 387 workouts, their own numbers. Mean off WHOOP:

| Score | Ours as shipped | Ours refitted to them | Theirs |
|---|---:|---:|---:|
| Recovery (REC-L), points | 11.9 | 9.8 | 4.3 |
| Sleep performance (SP-C2), points | 4.3 | 2.1 | 1.6 |
| Day strain (DS-E) | 1.48 | 1.43 | 1.10 |
| Workout zones (ZR-1), % of time | 16.1 | 4.2 | 3.2 |

The other way round, their formulas with their constants on our nights (`re/second_wearer.py`, WHOOP's inputs on both sides):

| Score | Theirs, never fitted here | Ours |
|---|---|---|
| Recovery, 21 nights with 10 or more before them | 3.2 points, 16 within 3 | REC-L 7.6, 7 within 3 |
| Recovery, the 9 nights REC-L had not seen | 3.1 points, 6 within 3 | REC-L 12.1, 2 within 3 (see below) |
| Sleep performance, 31 nights | 2.1 points, 19 within 2 | SP-C2 1.2, 26 within 2, partly fitted on these nights |

REC-L has 2 of 9 here and 1 of 9 in the table above. Leaving the wearer's first night out of the history gives that table's errors to
within 0.14, and moves one borderline night from −3.0 to −3.1.

What REC-L lacks is a lead, not a result: their formula differs in several terms at once (7- and 30-night HRV medians, HRV variability,
consistency, no resting HR), and no single one was tested alone. Their debt switch, 9/14 when the last sleep performance was above
74 %, is right on 18 of our 22 deciding nights and on about 75 % of theirs. Ours, from 77 and the seventh night on, is right on 22 of 22
here and untested on them.

REC-L and DS-E are retired. `recovery_lead` stays in `re/score_formulas.py` as the record of what was frozen. SN-PE, the earlier strain-need fit, is
replaced by the logistic.

## Head-to-head with NOOP

`re/noop_compare.py` runs NOOP's own scorers through `re/noop_scores` (built against upstream `ryanbr/noop` `main` at `2a1de760`)
and this repository's formulas on the same nights, cycles and workouts. NOOP gets what its app path uses; where it gets WHOOP's own
values (sleep consistency, maximum HR, and in one row WHOOP's sleep performance) that favours NOOP. Each side uses its own sleep-need
model; both start from zero debt and leave out the first 3 nights. NOOP's Effort is on a 0–100 scale and is multiplied by 21/100.

| Score | NOOP, mean off WHOOP | This repository, mean off WHOOP | Same |
|---|---|---|---|
| Recovery, ten or more earlier nights | Charge with its own Rest: 8.82 (5 within 3) | 3.42 (14 within 3) | 21 nights |
| Recovery | Charge with its own Rest: 9.42 (7 within 3). With WHOOP's sleep performance: 10.85 (4 within 3) | 6.38 (14 within 3), worst 48 with little history | 27 nights |
| Sleep performance | Rest: 10.62 (1 within 2) | SP-C2 on its own need: 1.62 (22 within 2) | 28 nights |
| Sleep need | 15.6 min (16 within 15 min) | 2.9 min (26 within 15 min) | 28 nights |
| Day strain | Effort: 2.37 (1 within 0.3) | DS-M: 0.19 (26 within 0.3) | 30 cycles |
| Day strain without skiing or weightlifting | Effort: 2.13 (1 within 0.3) | DS-M: 0.12 (19 within 0.3) | 21 cycles |
| Workout zones, time in a different zone than WHOOP | %HRmax 50/60/70/80/90: 62.1 % | ZR-1: 3.6 % | 21 workouts after ZR-1 was frozen |

## Standalone chain

Every input from the strap and this repository's decoders; WHOOP's values only score the result (12 nights, not rerun on the 31; a local script over the owner's data). HRV 11 of 12 within
3 ms. Day strain 9 of 11 within 0.3. Asleep time 16 min mean off. Sleep performance 4.6 points mean off, recovery 5.0 (worst 11.2).
Asleep time and the missing stress input carry most of that error.

## Rules settled by the official API

In milliseconds, against every night of an API snapshot (`re/api_checks.py`, `re/verify_findings.py`).

| Rule | Cases |
|---|---:|
| strain need = 6120000 / (1 + e^((17 − s) / 3.5)) | 30 of 30 within 2 ms |
| need = baseline + debt + recent-strain need + nap credit | every night: the API reports these four parts |
| debt = min(7668000, f × (need − asleep)) of the last scored main sleep, f = 1/2 or 9/14; a nap or a day without a sleep record holds it | 31 of 31 within 1 ms |
| nap credit = −(the nap's asleep time) | 1 of 1 |
| export minutes = the API's milliseconds rounded down | every value checked |

## Zone rule ZR-1, frozen (`re/hrr_zones.py`)

Zones are percentages of heart-rate reserve, (HR − rest) / (max − rest), with edges at **40, 60, 70, 80 and 90 %**, WHOOP's maximum HR from the
API and a resting HR of 58 (personal). Rest and edges were chosen on two workouts: one reproduced in all 6 zones to the second (1379 of 1379 s),
the other at 98.69 %. Frozen there, the rule put 86.7 to 100 % of seconds in WHOOP's zone on 21 later workouts (median 97.0 %), so the stricter bar of
99 % per new workout holds on 4 of 21. NOOP's zones, starting at 50 % of maximum HR, misplace 62.1 % of the same time. The match also shows that
R18 heart rate and its clock line up with what WHOOP scored.

## Ruled out

- **The first candidates** (frozen 5 to 7 November from the first cycles: SP-Q, SP-E, SP-M, SP-M2, SP-L, SP-U, SD-R, SD-A, SD-CAP, DS-C,
  DS-LOG, DS-LIN, DS-POW, R-SLEEP, R-HRV, SN-Q, BL-L, BL-UTC). Each fitted the nights that shaped it and missed the first nights it had
  not seen; the formulas above replaced them.
- **Sleep performance as plain asleep/need,** or as any concave function of asleep/need alone.
- **Day strain proportional to Edwards TRIMP,** or one rising function of it for day and workout strain alike; also any sum of
  non-negatively weighted zone seconds followed by one rising curve.
- **Recovery as a fixed function of HRV, resting HR and sleep performance** without a personal baseline: from one night to the next all
  three worsened and recovery rose.
- A REM threshold as the switch between 1/2 and 9/14: two nights with little REM took 9/14. REM share, deep share, strain need,
  asleep/need and the source night's own debt do not separate the two groups either.
- Recovery as a z-score or deviation against the own baseline with 50 at the baseline: at best 3 of 9 within 3.
- Recovery from HRV and sleep alone (REC-PS): four registered nights in a row came out 16 to 21 too high when resting HR rose.
- Standalone asleep time better than in-bed time × 0.95 from band state, HR or R-R: band state marks the whole window asleep, and
  trimming edges by HR makes it worse. Awake time before rising cannot be seen without accelerometer data.

## Measured along the way

- Time in bed in the export is the API's value rounded down to whole minutes.
- Efficiency equals asleep / in bed on most sleeps and is slightly higher on some; the difference is unexplained.
- The app's sleep-stress hours add up to time in bed. Sleep stress is not in the API, so no formula here uses it.
- An early zone fit with a maximum HR of 214 and an 11-minute time shift was wrong: it came from assuming zones start at 50 % of maximum HR.
