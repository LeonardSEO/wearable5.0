# What NOOP can take from this repository

Checked against [ryanbr/noop](https://github.com/ryanbr/noop) `main` at `2a1de760` (2026-10-25). Each item says what to change,
the evidence, and where it goes. NOOP's rules apply to all of it: facts only, no WHOOP code, and scoring claims follow
`docs/VALIDATION_PROTOCOL.md`. Metric thresholds were fixed before the data (`CRITERIA` in `re/validate_own_strap.py`).

## Scores: closer to WHOOP on the same nights

NOOP's own scorers and this repository's formulas, run on the same nights, cycles and workouts of one WHOOP 5.0 and scored against
WHOOP's values for them. NOOP's code is called unchanged through `re/noop_scores`. Every number of ours is out-of-sample: leave-one-out
with the constants refitted per fold, or a rule frozen before the data. The exception is sleep need: its baseline and recent-strain constants were fitted on these nights, but they account for at most seconds of its error (baseline line within 13 ms on 30 nights, strain need 28 of 30 within 60 s; the two misses, 156 and 255 s high, are the only days above the strain of 13.1 it was fitted on); its minutes come from the debt chain.

| Score | NOOP, mean off WHOOP | This repository, mean off WHOOP | Same |
|---|---|---|---|
| Recovery | Charge: **9.4** points (7 of 27 within 3) | **7.4** (5 of 27 within 3); 7.4 with every constant refitted per fold (6 within 3). Frozen, on 9 unseen nights: 1 of 9 within 3. Closer on the mean, but NOOP has more nights within 3 | 27 nights |
| Sleep performance | Rest: **10.6** points (1 of 28 within 2) | **1.8** (18 of 28 within 2) | 28 nights |
| Sleep need | **15.6** min (16 of 28 within 15 min) | **9.3** min (18 of 28 within 15 min) | 28 nights |
| Day strain | Effort: **2.37** (1 of 30 within 0.3) | **0.74** (7 of 30 within 0.3); **0.47** on the 21 cycles without skiing or weightlifting (5 within 0.3) | 30 cycles |
| Workout zones | **62.1 %** of workout time in a different zone than WHOOP | **3.6 %** (worst 13.3 %) | 21 workouts |

How it was run, so it can be checked:

- `python re/noop_compare.py <API snapshot> <strap data>` reproduces the whole table. It needs `re/noop_scores` built against an
  upstream NOOP checkout (instructions in the script).
- NOOP gets what its app uses: HRV, resting HR, respiration and skin temperature per night, sleep totals for Rest, and per-second
  strap heart rate. Where it gets WHOOP's own value instead (sleep consistency, maximum HR), that favours NOOP. With WHOOP's sleep
  performance in place of Rest, Charge is 10.9 off.
- Each side uses its own sleep-need model. Both start from zero debt, skip days without a sleep record, get the same naps, and leave
  out the first 3 nights.
- Effort is on NOOP's 0–100 scale and is multiplied by 21/100 here.
- The WHOOP side comes from the owner's own data through WHOOP's official developer API, read-only. Scope: one wearer, 27 to 31
  nights, 30 cycles, 23 workouts, strap data re-read through 4 December.

## Score changes NOOP can make

Formulas and constants are in `re/score_formulas.py` and [re/SCORE_MODELS.md](re/SCORE_MODELS.md). **Take the structure, not the
constants.** A second wearer ran them on 660 cycles ([issue #1](https://github.com/LeonardSEO/wearable5.0/issues/1)): the zone edges of S1 and the sleep-need structure of S2 carried
over, the constants of S3, S4 and S5 did not (sleep performance 4.3 points off as shipped and 2.1 after a refit, recovery 11.9 and 9.8,
day strain 1.48 and 1.43). NOOP needs to fit them per user or on more wearers. The formulas are fits, so clamp what they return, as
`re/score_formulas.py` does: S3 falls below 0 under about a third of the sleep need, and S5 passes 21 on long hard days.

| # | Change in NOOP | Evidence | Where in NOOP |
|---|---|---|---|
| S1 | Zones on heart-rate reserve: 40/60/70/80/90 % of (max HR − resting HR) above resting HR, with time below 40 % as zone 0 | 3.6 % of workout time misplaced against NOOP's 62.1 % on 21 workouts the rule had not seen; 86.7–100 % of seconds in WHOOP's zone per workout, so the frozen 99 % per-workout bar holds on 4 of 21 | `HRZones.swift` (`zoneEdges` are % of max HR from 50 %) |
| S2 | Sleep need = baseline + debt + recent-strain need − nap asleep. Debt = min(7668000 ms, f × (need − asleep)) of the last scored main sleep, f = 1/2 or 9/14; a nap or a day without a sleep record leaves it unchanged. Recent-strain need = 25995.16 s^0.72809 e^(0.16742 s) ms for day strain s. Baseline is personal | 9.3 min off WHOOP's total against 15.6. Shortfall, cap and nap credit exact on every night (`re/verify_findings.py`); which factor applies is open; "9/14 when the last sleep performance was above 74 %", found by the second wearer, is right on 18 of our 22 deciding nights, against 15 for a REM threshold | `SleepDebt.swift` (fixed 8 h, 55 % carry), `Rest.personalizedNeedHours` |
| S3 | Sleep performance = 94.82 − 4.679 x^−2.884 + 0.2359 (consistency − 80), x = asleep / need | 1.8 points off against Rest's 10.6; leave-one-out on WHOOP's own need 25 of 31 nights within 2; frozen, 14 of 17 unseen nights within 2 | `AnalyticsEngine.Rest.composite` |
| S4 | **Use the structure in [whoop-formulas](https://github.com/majcheradam/whoop-formulas) (MIT) instead of ours: 3.2 points off on 21 nights here, on a second wearer it was never fitted to.** It compares HRV with the medians of the last 7 and 30 nights and adds HRV variability, sleep performance and consistency; it needs no resting HR. Ours, for reference: recovery = 100 / (1 + e^−z), z = 1.579 + 2.455 ln(HRV / B) + 0.200 (SP − mean SP)/10 − 0.115 (RHR − 60), B a shrunken running mean of ln HRV. The HRV prior and the resting-HR reference of 60 are personal | Theirs, with constants fitted only on the other wearer: 3.2 points off on 21 of our nights, 16 within 3; 3.1 on the 9 nights ours had not seen (`re/second_wearer.py`). Ours on the same nights, given the same WHOOP inputs: 7.6 and 12.1. Two wearers so far. Ours against NOOP: 7.4 points off against Charge's 9.4 on 27 nights, but 5 within 3 against Charge's 7. After the freeze, on 9 nights it had not seen: 1 of 9 within 3, eight of nine high, the last five by 9 to 22: a term is still missing. | `RecoveryScorer.recovery` |
| S5 | Day strain = 0.781 L^0.4086, L = Σ over minutes with mean HR ≥ 94 of e^(0.065 (HR − 100)) | 0.74 off against Effort's 2.37 on 30 cycles; 0.47 against 2.13 on the 21 cycles without skiing or weightlifting. The largest misses (up to 1.8) are on muscular days | `StrainScorer.strain` |

## Protocol: ready now

The pull requests below were closed unmerged on 20 November; their branches still show the change.

| # | Change in NOOP | Evidence | Where in NOOP | Closed PR |
|---|---|---|---|---|
| 1 | Pass `feedsSync: true` for 5/MG, reading the newest-page clock at body offset 57 | 589 replies from 21 sessions, FINDINGS §3 | `Strand/BLE/BLEManager.swift`, `handleDataRangeResponse` | [#2824](https://github.com/ryanbr/noop/pull/2824) |
| 2 | Stop the history auto-continue at 0 pages behind | backlog = write − trim, FINDINGS §3 | `Strand/BLE/BLEManager.swift` | [#2823](https://github.com/ryanbr/noop/pull/2823) |
| 3 | Name commands 146, 147 and 155–159; mark 10 and 11 deprecated; add events 109 and 123 | `re/compare_noop.py`, same in app 5.473.0 and 5.475.0 | `Resources/whoop_protocol.json` | 155–159 in [#2828](https://github.com/ryanbr/noop/pull/2828) |
| 4 | Add R26 heart rate from autocorrelation, with the acceptance filter | 1.85 bpm on 862 of 2585 bursts, 6.84 for a shuffled control. Asleep only. FINDINGS §16, §18 | new; NOOP has no R26 heart rate | none |

## The WHOOP app and the raw data from the same night

A strap gives each record to the first client that acknowledges it, then trims it, so a night WHOOP's app has synced is lost to every
other client. The strap keeps trimmed pages on flash until the ring overwrites them, about 3 weeks at the normal rate.

| # | Change in NOOP | Evidence | Where in NOOP |
|---|---|---|---|
| 8 | An opt-in "fetch nights the WHOOP app already took": start `SEND_HISTORICAL_DATA` (22), and after the first HISTORY_END send `HISTORICAL_DATA_RESULT` (23) with `01 + page u32 + wrap u32` of the older start page. Trim moves there and the strap serves from it. Acknowledge chunks as usual, then send 23 once more with the original trim and `ABORT_HISTORICAL_TRANSMITS` (20) | One strap, firmware 50.43.2.0: four spans of 6 to 8 hours re-read completely at about 120× realtime (a night in 3 to 4 minutes), then one of 9 days; trim restored each time, and WHOOP's app synced on normally. Firmware 50.44.1.0: the strap moves trim but answers that transfer with no records; a second `SEND_HISTORICAL_DATA` without a new seek serves from the moved trim. 20 days, 1,778,209 records at about 133× realtime, trim restored. The firmware log confirms the page-plus-wrap format. `FORCE_TRIM` (25) is not needed. Find the start page with `SET_READ_POINTER` (33), which exposes each page's stored time ([§17](FINDINGS.md#17-re-reading-trimmed-history-an-older-acknowledgement-during-a-burst-moves-trim-back-own-strap), [guide](re/REREAD_HISTORY.md)) | the 5/MG history sync in `Strand/BLE/BLEManager.swift` |

Costs seen: pairing another device takes the strap's bond from the phone; a run that does not restore trim makes the strap re-send
those pages to WHOOP's app (WHOOP did not rescore the re-sent day). Whether WHOOP scores older pages it has never seen is untested.

## Metrics on 31 paired nights

Our values from the strap against WHOOP's on the same nights, with the thresholds fixed in advance (`re/validate_own_strap.py`,
WHOOP's side from its official API).

| Metric | Result | Verdict | Where in NOOP |
|---|---|---|---|
| HRV (RMSSD) | 1.69 ms mean off, r = 0.91 | Proven on 31 nights | `HRVAnalyzer` |
| Respiratory rate from R-R | 0.17 per min mean off, r = 0.86 | Proven on 31 nights | `SleepStager.respRateFromRR` |
| Skin temperature | 0.10 °C mean off, r = 0.89 | Proven on 29 nights | skin-temperature path in `AnalyticsEngine` |
| Sleep onset from band state | 14.2 min median off; on 29 of 31 nights the lag is a near-constant 14.1 min (SD 1.8), on 2 it is 38 and 51 min, so subtracting it is the next test | Proven on 31 nights | `SleepStager` |
| Resting HR | 4.7 bpm low, r = 0.82; nearly all of it a constant offset (SD 1.4): 1.1 bpm after the shift | Failed at the 3 bpm bar; the offset is a lead | `PrimarySessionRestingHR` |
| Wake time | 9.8 min median off, once sleep segments under 2 h apart count as one night; 4 of 31 nights miss by 31 to 57 min | Proven on 31 nights | `SleepStager`, `WakeMotionRefinement` |
| SpO₂ from R18 byte 82 | Byte 82 is the strap's SpO₂ reading (measurement windows on 3 straps, FINDINGS §13). Against WHOOP: 0.72 % mean off, r = 0.81; of all R18 bytes it tracks WHOOP best (r = 0.94) | Proven on 31 nights | `Interpreter.swift`, `spo2_candidate_82`; PRs [#2825](https://github.com/ryanbr/noop/pull/2825), [#2826](https://github.com/ryanbr/noop/pull/2826) |

## Candidates, not sent to a strap yet

| # | Item | Evidence | Where in NOOP |
|---|---|---|---|
| 7 | Request bodies for alarms, haptics, wrist and optical commands | read from the app, FINDINGS §19 | `docs/PROTOCOL_ALARMS.md`, `docs/PROTOCOL_COMMANDS.md` |

## Not here

- Firmware images and the flashing commands. The update flow is documented only, in `re/RE_OPPORTUNITIES.md` §1.
- Anything already settled in NOOP, such as R-R in milliseconds and the 84, 98, 151, 121 and 128 probes.
- Stress and sleep stages: NOOP has `StressIndex` and `SleepStager`; this repository has nothing better to offer yet.
