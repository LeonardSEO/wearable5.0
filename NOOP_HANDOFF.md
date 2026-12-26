# What NOOP can take from this repository

Checked against [ryanbr/noop](https://github.com/ryanbr/noop) `main` at `2a1de760` (2026-10-25). Each item says what to change,
the evidence, and where it goes. NOOP's rules apply to all of it: facts only, no WHOOP code, and scoring claims follow
`docs/VALIDATION_PROTOCOL.md`. Metric thresholds were fixed before the data (`CRITERIA` in `re/validate_own_strap.py`).

## Scores: closer to WHOOP on the same nights

NOOP's own scorers and this repository's formulas, run on the same nights, cycles and workouts of one WHOOP 5.0 and scored against
WHOOP's values for them. NOOP's code is called unchanged through `re/noop_scores`. Sleep score and day strain are leave-one-out with
the fitted constants refitted per fold; recovery uses constants that never saw this wearer; the zone rule was frozen before the
workouts. Sleep need is the exception: its baseline line and debt switch were found on these nights.

- Each side uses its own sleep-need model. Both start from zero debt, skip days without a sleep record, get the same naps, and leave
  out the first 3 nights.
- Effort is on NOOP's 0–100 scale and is multiplied by 21/100 here.
- The WHOOP side comes from the owner's own data through WHOOP's official developer API, read-only. Scope: one wearer, 27 to 31
  nights, 30 cycles, 23 workouts, strap data re-read through 4 December.

## Score changes NOOP can make

Formulas and constants are in `re/score_formulas.py` and [re/SCORE_MODELS.md](re/SCORE_MODELS.md). A second wearer ([issue #1](https://github.com/LeonardSEO/wearable5.0/issues/1))
supplied the recovery formula and the strain curve. Their check of our earlier constants on 660 cycles showed that the zone edges and
the sleep-need structure carry over and that the sleep-performance constants do not (4.3 points off as shipped, 2.1 after a refit),
so fit S3 per user. Clamp S3 to 0–100 and S5 to 0–21, as `re/score_formulas.py` does.

| # | Change in NOOP | Evidence | Where in NOOP |
|---|---|---|---|
| S1 | Zones on heart-rate reserve: 40/60/70/80/90 % of (max HR − resting HR) above resting HR, with time below 40 % as zone 0 | 3.6 % of workout time misplaced against NOOP's 62.1 % on 21 workouts the rule had not seen; 86.7–100 % of seconds in WHOOP's zone per workout, so the frozen 99 % per-workout bar holds on 4 of 21 | `HRZones.swift` (`zoneEdges` are % of max HR from 50 %) |
| S2 | Sleep need = baseline + debt + strain need − nap asleep. **Strain need = 6120000 / (1 + e^((17 − s) / 3.5)) ms** for the day strain s of the cycle ending at sleep onset. Debt = min(7668000 ms, f × (need − asleep)) of the last scored main sleep; f = 9/14 from the seventh main sleep on when its sleep score was 77 or more, else 1/2. A nap or a day without a sleep record leaves debt unchanged. Baseline is personal | Strain need: **Proven**, within 1.1 ms on 30 of 30 nights, no personal constant (`re/api_checks.py`). Shortfall, cap and nap credit exact on every night. The debt switch is right on 22 of 22 deciding nights of one wearer. Total: 2.9 min off against 15.6 | `SleepDebt.swift` (fixed 8 h, 55 % carry), `Rest.personalizedNeedHours` |
| S3 | Sleep performance = 94.82 − 4.679 x^−2.884 + 0.2359 (consistency − 80), x = asleep / need | 1.6 points off against Rest's 10.6; leave-one-out on WHOOP's own need 25 of 31 nights within 2; frozen, 14 of 17 unseen nights within 2. Lead: nights with sleep efficiency under 90 % read too high | `AnalyticsEngine.Rest.composite` |
| S4 | Recovery from [whoop-formulas](https://github.com/majcheradam/whoop-formulas) (MIT): HRV against the medians of the last 7 and 30 nights and its spread, plus sleep performance and consistency; no resting HR. `recovery` in `re/score_formulas.py`. Show it from the eleventh night on | Fitted on the other wearer alone, then run on ours: 3.4 points off against Charge's 8.8 on 21 nights with our own sleep score; 3.2 with WHOOP's (`re/second_wearer.py`). Two wearers | `RecoveryScorer.recovery` |
| S5 | Day strain = 3.757 + 8.531 ln(1 + 0.01064 L), 0 to 21. L = Σ over minutes of e^(5.991 (r − 0.5)) for heart-rate reserve r above 0.3235, plus 2.134 per minute beyond the first 12 of each lifting or skiing session. Reserve uses the mean resting HR of the last 28 nights and WHOOP's maximum HR. `day_strain`; `activity_strain` for one workout | 0.19 off against Effort's 2.37 on 30 cycles, 0.12 against 2.13 on the 21 without skiing or weightlifting; gate and muscular load refitted without the scored day. Workouts: 0.23 off on 5 kept apart, 4 within 0.3. The curve is from whoop-formulas; the muscular part rests on one wearer | `StrainScorer.strain` |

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
| Sleep onset from band state | Take 14.1 min off the moment the strap raises SLEEP: 0.6 min median off instead of 14.2 (0.8 with the delay taken from the other half of the nights). 3 of 31 nights stay more than 5 min off, at most 37. One wearer; naps untested. `sleep_periods`, `fell_asleep_unix` | Proven on 31 nights | `SleepStager` |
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
