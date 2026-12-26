# wearable5.0 · WHOOP 5.0 & MG raw data and score formulas

**Already synced with the WHOOP app?** On one WHOOP 5.0 we read back **20 days of raw data** after sync.
Pair those records with your official scores to see how closely you can reproduce Recovery, Strain and Sleep Performance on your own data.

<p align="center">
  <img alt="Device" src="https://img.shields.io/badge/device-WHOOP%205.0%20%2F%20MG-222">
  <img alt="Python" src="https://img.shields.io/badge/python-3.9%2B%20%C2%B7%20stdlib%20only-3776AB">
  <img alt="Swift" src="https://img.shields.io/badge/swift-5.9%2B%20%C2%B7%20no%20CoreBluetooth-F05138">
  <img alt="Kotlin" src="https://img.shields.io/badge/Kotlin-JVM-7F52FF">
  <img alt="License" src="https://img.shields.io/badge/license-MITNC--1.0-green">
  <img alt="Status" src="https://img.shields.io/badge/status-research%20preview-orange">
</p>

| I want to… | Start here |
|---|---|
| Read WHOOP history after sync | [Re-read guide](re/REREAD_HISTORY.md) · [What worked over 20 days](#the-whoop-app-and-the-raw-data-from-the-same-night) |
| Understand how WHOOP scores work | [Try a formula](#how-much-sleep-does-strain-add) · [Test results from a second wearer](#a-second-wearer) |
| Build a WHOOP app or data pipeline | [Python, Swift and Kotlin decoders](#getting-started) · [Bluetooth LE protocol](protocol/whoop5_protocol.json) |
| Compare results with WHOOP and NOOP | [Benchmarks](#at-a-glance) · [Reproduce the comparison](#reproduce-it) · [NOOP integration](NOOP_HANDOFF.md) |

> [!IMPORTANT]
> Independent research, unaffiliated with WHOOP, Inc. This is a developer toolkit, not a medical device.
> The decoder libraries work offline. The separate history tools connect over Bluetooth and change the strap's sync position.
> Read the [re-read guide](re/REREAD_HISTORY.md) and [disclaimer](DISCLAIMER.md) before using them on your own strap.

## Read raw WHOOP data after the app has synced

The 20-day transfer returned **1,778,209 records** on firmware 50.44.1.0. We restored the original sync position afterwards.
At normal recording rates the strap held about three weeks. Raw capture fills that space much faster. Once the strap overwrites a page, this method cannot retrieve it.

### The WHOOP app and the raw data from the same night

After the app acknowledges a record, the strap marks it as read. A normal sync skips it.
The [re-read tool](re/REREAD_HISTORY.md) temporarily moves that marker back so the strap sends the records again.
Use the guide's `--restore saved` option and verify that the marker returns to its original position.
[See the transfer logs and firmware differences](FINDINGS.md#17-re-reading-trimmed-history-an-older-acknowledgement-during-a-burst-moves-trim-back-own-strap).

<details>
<summary>How the transfer works and what we tested</summary>

- **The trigger.** During a history transfer, after the first HISTORY_END, a `HISTORICAL_DATA_RESULT` (23) that acknowledges an
  **older** page sets trim back to that page, and the strap serves from there. Outside a transfer the same frame does nothing. The
  firmware's own log confirms the position format, page u32 plus wrap count u32.
- **What it gives.** Four separate spans of 6 to 8 hours across the ring re-read completely, at about 120× realtime: a night takes
  3 to 4 minutes. Longer runs read 9 days and then 20 days (1,778,209 records) in one go. The ring holds about 3 weeks at the normal rate of 245 pages an hour, so a wearer can sleep, let WHOOP's app sync,
  and fetch the raw nights later in one batch.
- **After the transfer.** A final acknowledgement puts trim back where it was, and the app syncs on from there. After one run
  that left trim moved, the strap re-sent those pages to the app; WHOOP's API shows the day was not rescored.
- **Scope.** One strap, firmware 50.43.2.0 and 50.44.1.0. On 50.44.1.0 the strap moves trim but serves nothing in that transfer; a
  second transfer without a new seek serves from the moved trim (20 days, 1,778,209 records, about 133× realtime, trim restored).
  `FORCE_TRIM` (25) is not needed and was never sent. Whether WHOOP scores older pages it
  has never seen, when they are sent later, is not tested.

Client: [`re/probe_read_pointer.py`](re/probe_read_pointer.py) (`fetch --span … --restore saved`). Step-by-step guide and costs:
[re/REREAD_HISTORY.md](re/REREAD_HISTORY.md).

</details>

## Rebuild WHOOP scores with your own data

WHOOP computes its scores on its servers. These Python models estimate them from measurements and score pairs.
You can try the math without a strap, then compare the results with your own [official API data](re/whoop_api_fetch.py).
The [model notes](re/SCORE_MODELS.md) explain which inputs and constants depend on the wearer.

### How much sleep does strain add?

A Day Strain of **17** adds **51 minutes** to Sleep Need in this model. Try another value from 0 to 21.
Run this from the repository root with Python 3.9 or later. No packages, account or Bluetooth connection required.

```bash
python3 - <<'PYTHON'
import sys
sys.path.insert(0, "re")
from score_formulas import strain_need_ms

for strain in (10, 17, 20):
    print(f"Day Strain {strain} adds {strain_need_ms(strain) / 60_000:.1f} minutes")
PYTHON
```

The [formula](re/score_formulas.py) matched the **strain component alone** within 1.1 milliseconds on all 30 nights
from one wearer using full-precision API values. Rounded exports lose that precision. Total Sleep Need also includes
a personal baseline, sleep debt and credit for naps.

### A second wearer

[majcheradam](https://github.com/majcheradam) tested an earlier version of these formulas on a dataset of **660 cycles and 387 workouts** ([issue #1](https://github.com/LeonardSEO/wearable5.0/issues/1)) and published [whoop-formulas](https://github.com/majcheradam/whoop-formulas) (MIT).

- **Carried over to them:** the zone edges at 40/60/70/80/90 % of heart-rate reserve, and sleep need as baseline + strain + debt − nap.
- **Did not carry over:** our constants. As shipped, recovery was 11.9 points off, sleep performance 4.3 and day strain 1.48.
  Refitted to them: 9.8, 2.1 and 1.43.
- **Their recovery formula works here,** with their constants, fitted on them alone: 3.2 points from WHOOP on 21 of our nights given
  WHOOP's sleep score, 16 within 3. Our own earlier formula was 7.6 off. It is now [`recovery`](re/score_formulas.py).
- **Their strain curve is the base of our day strain.** It leaves muscular load out, which this repository adds.
- **Not tested on them yet:** the strain-need logistic, the debt switch and the muscular load.

The two datasets use different inputs, including Apple Watch heart rate outside workouts for the second wearer.
Compare models within each dataset. To test their formulas on your own API snapshot, use [`re/second_wearer.py`](re/second_wearer.py).

## How the score model fits together

```mermaid
flowchart LR
  HR["Strap heart rate<br/>(R18, per second)"] --> RR["R-R intervals"]
  RR --> HRV["HRV (RMSSD)"]
  HR --> RHR["Resting HR"]
  HR --> SLEEP["Sleep period<br/>(band state)"]
  HR --> STRAIN["Day strain<br/>(heart-rate reserve<br/>+ muscular load)"]
  HR --> ZONES["Workout zones<br/>(% of HR reserve)"]
  STRAIN --> NEED["Sleep need<br/>baseline + debt + strain − nap"]
  SLEEP --> NEED
  SLEEP --> SP["Sleep performance<br/>(SP-C2)"]
  NEED --> SP
  HRV --> REC["Recovery<br/>(HRV against<br/>7 and 30 nights)"]
  RHR --> STRAIN
  RHR --> ZONES
  SP --> REC
```

All of it is in [`re/score_formulas.py`](re/score_formulas.py), standard library only.

## Build a WHOOP 5.0 or MG app

The [versioned BLE schema](protocol/whoop5_protocol.json) defines the records that the Python, Swift and Kotlin decoders share.
Use the [code examples](#getting-started) to turn Bluetooth notifications into heart rate, R-R intervals, SpO₂ and other measurements.
The decoders share test vectors, and the Python corpus tests cover 31,489 frames. For WHOOP 4.0, see
[johnmiddleton12/wearable](https://github.com/johnmiddleton12/wearable).

### LOOPØ, an open band (preview)

[LOOPØ](https://github.com/Het-Bhavsar/loop0) is an open design for a band like the WHOOP 5.0. No band has been built yet. The Python package already
reads its data, tested only on its simulator with made-up signals ([`whoop5.loop0`](python/whoop5/loop0.py), protocol 5). LOOPØ's own SDK does the connecting:

```python
from loop0 import Band, BleTransport               # LOOPØ's SDK
from whoop5 import loop0 as adapter
from whoop5.experimental import sleep_periods

async with Band(BleTransport()) as band:
    adapter.check_protocol(await band.info())
    rows = adapter.minutes(await band.sync())      # heart rate, HRV, skin temperature, asleep
nights = sleep_periods(adapter.as_r18(rows), flag_delay_s=0)  # the WHOOP strap's delay does not apply
```

- **Runs on the simulator:** sleep periods, nightly HRV, skin temperature, heart rate at rest from raw light, and the inputs for day strain and sleep performance.
- **Not there:** SpO₂ (LOOPØ has the LEDs but no firmware for it) and breathing rate (it sends no R-R intervals).
- **Not tested:** any value on a wrist. The score constants are fitted on WHOOP data.

Check it against a LOOPØ checkout with [`re/loop0_check.py`](re/loop0_check.py).

## At a glance

How close do the models get to WHOOP? On one wearer's data, they had lower mean error than
[NOOP](https://github.com/ryanbr/noop) at `2a1de760` on all five measures. Both sides used WHOOP inputs such as
nightly HRV and resting heart rate alongside strap data. Shorter bars mean closer agreement.

<p align="center">
  <img src="docs/headtohead.svg" width="820" alt="How far each score lands from WHOOP, which is the zero line, as a percentage of each score's scale. Recovery after ten nights: this repository 3.4 %, NOOP 8.8 %. Sleep performance: 1.6 % against 10.6 %. Day strain: 0.9 % against 11.3 %. Sleep need: 0.5 % against 2.7 %. Workout zones: 3.6 % against 62.1 %.">
</p>

Scope, stated plainly: one WHOOP 5.0 wearer; 27 to 31 nights, 30 cycles and 23 workouts (strap data re-read through 4 December) with WHOOP's scores from the official
developer API; NOOP `main` at `2a1de760`. NOOP's code runs unchanged. Sleep score and day strain are leave-one-out with the fitted
constants refitted per fold, recovery uses constants that never saw this wearer, and the zone rule was frozen first. The form of the
strain formula was chosen on these cycles. The baseline and debt
switch of sleep need were found on these nights. Full method and every
caveat: [NOOP_HANDOFF.md](NOOP_HANDOFF.md).

<a id="what-noop-does-today-and-what-this-repository-adds"></a>

## WHOOP score and protocol comparison with NOOP

NOOP descriptions are read from its source at `2a1de760`. Each row links to the code that computes our side.

### Scores

| | NOOP at `2a1de760` | This repository | Mean off WHOOP, NOOP → ours |
|---|---|---|---|
| **Recovery** | Charge: logistic (k = 1.6) over weighted z-scores: HRV 0.55, resting HR 0.20, sleep 0.15, respiration 0.05, skin temperature 0.05 | HRV against its own 7- and 30-night medians and spread, plus the sleep score ([`recovery`](re/score_formulas.py), from [whoop-formulas](https://github.com/majcheradam/whoop-formulas)) | 8.8 → **3.4** points on the 21 nights with ten or more before them, no constant fitted on this wearer. Counting earlier nights too (27): 9.4 → 6.4, worst miss 48 |
| **Sleep performance** | Rest: 0.50 duration against need + 0.20 efficiency + 0.20 deep and REM share + 0.10 consistency | A power of asleep/need plus consistency ([`sleep_performance`](re/score_formulas.py)) | 10.6 → **1.6** points |
| **Sleep need** | 8 h (raised for long sleepers) plus 55 % of unmet need carried forward | Baseline + debt + strain need − nap. Strain need is a logistic, exact to about 1 ms; debt is 1/2 or 9/14 of the last scored shortfall, capped at 7,668,000 ms ([`debt_ms`, `strain_need_ms`](re/score_formulas.py)) | 15.6 → **2.9** min |
| **Day strain** | Edwards TRIMP on 50–90 % HRR zones, then 100 · ln(TRIMP + 1) / ln 7201 | Exponential load on heart-rate reserve, plus muscular load for lifting and skiing sessions over 12 minutes ([`day_strain`](re/score_formulas.py)) | 2.37 → **0.19**; 2.13 → **0.12** without skiing or weightlifting |
| **Workout zones** | 50/60/70/80/90 % of maximum HR | 40/60/70/80/90 % of heart-rate reserve, frozen before the workouts it was tested on ([ZR-1, `re/hrr_zones.py`](re/hrr_zones.py)) | 62.1 % → **3.6 %** of workout time in another zone (21 workouts); the frozen 99 % per-workout bar holds on 4 of 21 |

Rules and constants, with what was tried and ruled out: [re/SCORE_MODELS.md](re/SCORE_MODELS.md). Evidence:
[FINDINGS §18](FINDINGS.md#18-our-values-and-whoops-scores-on-the-same-nights-own-strap--official-api). What NOOP would change, file by
file: [NOOP_HANDOFF.md](NOOP_HANDOFF.md#score-changes-noop-can-make).

### Sync and protocol

| | NOOP at `2a1de760` | This repository | Evidence |
|---|---|---|---|
| **Newest-page clock** in GET_DATA_RANGE | timestamp scan, not fed to 5/MG sync | read field-exact at body offset 57 | 589 replies, 21 sessions ([§3](FINDINGS.md#3-what-the-official-app-does-on-the-phone-apk)); [PR #2824](https://github.com/ryanbr/noop/pull/2824), closed unmerged |
| **History auto-continue** | keeps going at 0 pages behind | stops, because backlog = write − trim | [§3](FINDINGS.md#3-what-the-official-app-does-on-the-phone-apk); [PR #2823](https://github.com/ryanbr/noop/pull/2823), closed unmerged |
| **Command table** | 80 commands | 87, including the new clock pair 146/147 and 155–159 (certificate transfer, `LOCK_DEVICE`), plus events 109 and 123 | the official app 5.473.0 and 5.475.0; [PR #2828](https://github.com/ryanbr/noop/pull/2828), closed unmerged |
| **Re-reading a night after WHOOP's app synced it** | not possible: a trimmed night is gone for every client | an older acknowledgement during a transfer moves trim back; re-read completely in 4 short spans and spans of 9 and 20 days, at 120–133× realtime, trim restored | [§17](FINDINGS.md#17-re-reading-trimmed-history-an-older-acknowledgement-during-a-burst-moves-trim-back-own-strap); [guide](re/REREAD_HISTORY.md) |
| **R26 heart rate** | none | autocorrelation with an acceptance filter: 1.85 bpm on 862 of 2,585 bursts asleep, against 6.84 for a shuffled control | [§16](FINDINGS.md#16-r26-heart-rate-fails-awake-cause-and-quality-filter-own-strap) |
| **Where the scores come from** | — | proven computed on WHOOP's servers: no formula in the app | [§3](FINDINGS.md#3-what-the-official-app-does-on-the-phone-apk) |

### Metrics checked against WHOOP

Thresholds fixed before the data ([`CRITERIA`](re/validate_own_strap.py)); 31 nights paired with WHOOP's values from its official API.

| Metric | Mean off WHOOP | Verdict |
|---|---|---|
| SpO₂ (R18 byte 82) | 0.72 %, r = 0.81; byte 82 tracks WHOOP better than any other R18 byte | Proven |
| HRV (RMSSD) | 1.69 ms, r = 0.91 | Proven |
| Respiratory rate from R-R | 0.17 per min, r = 0.86 | Proven |
| Skin temperature | 0.10 °C, r = 0.89 (29 nights) | Proven |
| Sleep onset | 0.6 min median once the strap's 14.1 min delay is taken off; 3 of 31 nights more than 5 min off | Proven |
| Wake time | 9.8 min median | Proven |
| Resting HR | 4.7 bpm low, r = 0.82: almost all of it a constant offset | Failed at 3 bpm; the offset is a lead |

## Reproduce it

Use a fresh checkout with Swift installed. Set `API_SNAPSHOT` to your [API snapshot folder](re/whoop_api_fetch.py)
and `STRAP_DATA` to your [strap data folder](re/REREAD_HISTORY.md). Keep both outside the repository.

```bash
# NOOP's own scorers, from upstream main (a fork or feature branch would score a modified NOOP)
git clone https://github.com/ryanbr/noop ../noop-upstream && git -C ../noop-upstream checkout --detach 2a1de760
(cd re/noop_scores && swift build -c release)

# your own data: an API snapshot (re/whoop_api_fetch.py) and a folder of your strap's frames
out=$(mktemp -d)
python3 re/noop_compare.py "${API_SNAPSHOT:?}" "${STRAP_DATA:?}" --json "$out/comparison.json"
python3 re/plot_headtohead.py "$out/comparison.json" "$out/comparison.svg"
echo "$out/comparison.svg"
```

Every claim from the WHOOP export and API is rechecked by [`re/verify_findings.py`](re/verify_findings.py), which fails loudly when
one stops holding. Every analysis script is listed in [re/README.md](re/README.md).

## Features

| | |
|---|---|
| **Canonical schema** | [`protocol/whoop5_protocol.json`](protocol/whoop5_protocol.json): GATT, envelope, 87 commands (82 from the current official app plus 5 firmware-only ones documented by NOOP), 58 events, 16 packet types, response bodies and record layouts. Every entry is tagged with where the fact comes from. |
| **Byte-exact framing** | CRC16-Modbus header, CRC32 body, 4-byte padding, BLE fragment reassembly. Reproduces the strap's CLIENT_HELLO and history ACK byte for byte. |
| **Metrics** (SpO₂, HRV, sleep, breathing, temperature, R26 HR) | `spo2_percent` from R18 byte 82 and `spo2_windows()` for one value per overnight measurement window; `rmssd_ms()` on R18 R-R; `sleep_periods()` (onset/offset, HR min/mean), `respiratory_rate()` from R-R (14.1 breaths/min on the captured night), `skin_temp_baseline()` (nightly mean/min/max, deviation), `hr_from_r26()` (1.85 bpm vs R18 on accepted bursts, asleep; §16). SpO₂, HRV, breathing, skin temperature, sleep onset and wake meet the bar fixed in advance against WHOOP on 31 nights ([status](#status-settled-did-not-hold-still-open)). In Python (`whoop5.experimental`, stdlib only), Swift and Kotlin (`Whoop5Experimental`); the three agree on the captured night to the last bit except trigonometry rounding in the last digit; see [§15](FINDINGS.md#15-metrics-sleep-periods-breathing-skin-temperature-r26-heart-rate-corpus). |
| **Record decoders** | Live HR + R-R (packet 40), R18 biometric summary, R20 optical blocks, R21 six-axis IMU, R22 v9 channels, R26 compact optical, R16/R17 MG ECG, IMU streams 51/52, events with payloads, console log text, history metadata. Unknown layouts are preserved raw, never dropped. |
| **Sync support** | Field-exact `GET_DATA_RANGE` (page backlog and newest-page clock) and the `HISTORICAL_DATA_RESULT` ACK built from the verbatim HISTORY_END token. |
| **Safety list** | The commands that can brick, wipe or lock a strap are flagged `destructive` in the schema, which every language exposes. |
| **Three languages, one truth** | Python (stdlib only), a Swift package and a Kotlin/JVM library. Parity is enforced by golden vectors in CI for all three; Python and Swift also agree on 30,559 real 5/MG frames (190,883 field checks). |
| **Tested on real data** | An opt-in regression runs every decoder over a 31,489-frame 5/MG corpus rebuilt from public sources (`re/`). |
| **New research** | R-R is in **milliseconds**, not 1/1024 s ([§8](FINDINGS.md#8-r-r-intervals-are-in-milliseconds-corpus)); heart rate from raw R26 and R20 optical data ([§11](FINDINGS.md#11-r26-compact-optical-corpus), [§4](FINDINGS.md#4-r20-optical-the-pulse-channels-corpus)); the official app's sync cadence and feature-flag values ([§10](FINDINGS.md#10-what-the-official-app-sends-corpus)); overnight **SpO₂** decoded from R18 byte 82 ([§13](FINDINGS.md#13-spo-in-r18-byte-82-corpus)). |

## Repository layout

```
protocol/                 whoop5_protocol.json: the single source of truth (edit only this)
python/whoop5/            reference decoder (framing, decode, synthetic frames)
python/tests/             unit tests, including real frames from 5/MG straps
Package.swift             Swift package manifest
Packages/Whoop5Protocol/  Swift sources, tests and the whoop5-decode CLI
kotlin/                   Kotlin/JVM library (no Android dependency), for Android apps such as NOOP's
fixtures/golden.json      cross-language parity vectors (generated)
re/                       reverse-engineering analyses and their results
docs/                     the head-to-head chart (generated by re/plot_headtohead.py)
scripts/sync-schema.sh    copies the schema to every consumer and regenerates vectors
FINDINGS.md               the protocol write-up and evidence
```

## Getting started

**Python**

```bash
pip install "git+https://github.com/LeonardSEO/wearable5.0#subdirectory=python"
cd python && python3 -m unittest discover -s tests   # from a checkout
```

```python
from whoop5 import Reassembler, decode_frame, history_ack

r = Reassembler()
for notification in notifications:              # bytes from fd4b0003 / fd4b0004 / fd4b0005
    for frame in r.feed(notification):
        packet = decode_frame(frame)
        if packet.get("meta_name") == "HISTORY_END":
            ack = history_ack(bytes.fromhex(packet["end_token_hex"]))   # send only after you persisted the chunk

from whoop5.experimental import spo2_windows, rmssd_ms   # experimental, see FINDINGS §13
nightly_spo2 = spo2_windows(r18_records)                 # [{"start_unix", "spo2_percent", ...}, ...]
from whoop5.experimental import sleep_periods, respiratory_rate, skin_temp_baseline, hr_from_r26  # FINDINGS §15
nights = sleep_periods(r18_records)                      # [{"fell_asleep_unix", "onset_unix", "offset_unix", "hr_mean", ...}]
```

**Swift** (the package manifest is at the repository root)

```swift
.package(url: "https://github.com/LeonardSEO/wearable5.0", branch: "main")
// target dependency: .product(name: "Whoop5Protocol", package: "wearable5.0")
```

```swift
import Whoop5Protocol

var reassembler = Whoop5Reassembler()
for frame in reassembler.feed(notificationBytes) {
    switch try Whoop5Decoder.decode(frame) {
    case .record(_, .biometric(let r18)):  print(r18.heartRate, r18.rrMs, r18.skinTempC ?? .nan)
    case .commandResponse(let c):          print(c.commandName, c.dataRange?.pagesBehind ?? 0)
    default:                               break
    }
}
```

```bash
swift test                                                # requires Xcode (XCTest)
swift run whoop5-decode --parity fixtures/golden.json   # works with Command Line Tools only
swift run whoop5-decode aa0108000001e67123019101363e5c8d
```

**Kotlin** (not published to a repository; use the checkout as a composite build)

```kotlin
// settings.gradle.kts
includeBuild("../wearable5.0/kotlin")
// build.gradle.kts
dependencies { implementation("io.github.leonardseo:whoop5-protocol") }
```

**Changing the protocol:** edit `protocol/whoop5_protocol.json`, run `scripts/sync-schema.sh`,
then run both test suites. CI fails if the copies drift.

## Status: settled, did not hold, still open

The library is complete for framing, history sync and record structure. Beyond that, each item below is in one of three states.
"Settled" means the evidence met the bar fixed in advance, on one owner's WHOOP 5.0 (firmware 50.43) unless the row says
otherwise; the last column names the scope still to cover. Item numbers stay stable because FINDINGS refers to them.

### Settled

| # | Item | Evidence | Scope still to cover |
|---|---|---|---|
| H1 | Full connect → bond → hello → sync session | Done on macOS with this library's framing | iOS and Android (below) |
| H4 | HISTORY_END token, second word | The firmware calls it the wrap count; pages above the write head are one lower (§17) | Other firmware |
| H5 | R21 accelerometer scale, 4096 LSB/g | 1.003 g over 71,019 still seconds (§18) | Gyro scale (below) |
| H9 | Re-reading trimmed history | An older `HISTORICAL_DATA_RESULT` during a transfer moves trim back; 4 short spans and spans of 9 and 20 days re-read completely at 120–133× realtime, trim restored, the official app syncs on; on 50.44.1.0 serving needs a second transfer ([§17](FINDINGS.md#17-re-reading-trimmed-history-an-older-acknowledgement-during-a-burst-moves-trim-back-own-strap), [guide](re/REREAD_HISTORY.md)) | Firmware other than 50.43.2.0 and 50.44.1.0, other straps |
| D2 | SpO₂ from R18 byte 82 | Byte 82 is the strap's reading: 30 s windows every 20 min during sleep on 3 straps, and the firmware's console text (§13). Against WHOOP on 31 nights: 0.72 %, r = 0.81, and no other R18 byte tracks WHOOP better (§18) | More wearers |
| D3 | Sleep onset and wake from R18 band state | Onset 0.6 min (less the flag's 14.1 min delay) and wake 9.8 min median from WHOOP on 31 nights (§15, §18) | Sleep stages (below) |
| D4 | Heart rate from R26, asleep | 1.85 bpm from R18 on the 862 of 2,585 bursts `hr_from_r26` accepts, against 6.84 for a shuffled control (§16, §18) | Awake did not hold (below) |
| D5 | Dense overnight HRV | R18 delivers 92 % of beats overnight with R-R in ms (§12); 1.69 ms from WHOOP, r = 0.91, on 31 nights (§18) | More wearers |
| D6 | Respiratory rate from R-R sinus arrhythmia | 0.17 per min from WHOOP, r = 0.86, on 31 nights (§15, §18) | More wearers |
| D7 | Skin temperature, R18 `u16@73 / 100 °C` | Agrees across three sources; 0.10 °C from WHOOP, r = 0.89, on 29 nights (§18) | Firmware other than 50.37–50.43 |

Settled earlier and listed under [Evidence levels for the protocol](#evidence-levels-for-the-protocol): R-R in milliseconds (§8), the GET_DATA_RANGE
newest-page clock (§3), that WHOOP computes its scores on its servers (§3), and the strain part of sleep need (§18). The rest of the
score model is Measured and closer to WHOOP than NOOP on the mean of every score ([above](#whoop-score-and-protocol-comparison-with-noop)).

### Tested, did not hold

| # | Item | Result | Bar fixed in advance |
|---|---|---|---|
| — | Resting HR (lowest 5-minute mean asleep) | 4.7 bpm below WHOOP on 31 nights, r = 0.82. Nearly all of it is a constant offset: 1.1 bpm after the shift, a lead (§18) | ≤ 3 bpm |
| D4 | Heart rate from R26, awake and moving | Motion noise defeats it (§16) | — |
| D4 | Heart rate from R20 outside one resting session | 12–28 bpm off on a second, awake session with a sparse reference (§14) | — |

### Still open

**Needs a strap (live interaction)**

| # | Item | Current state | How to settle it |
|---|---|---|---|
| H1 | Full session on iOS and Android | macOS done; iOS and Android not run | Same session through a client on those platforms |
| H2 | Bonding refusals on some Android phones | Strap refuses SMP pairing in an HCI capture (NOOP #1635); cause open | Controlled pairing attempts with HCI logging |
| H5 | R21 gyro scale (±2000 °/s) and 100 Hz rate | Gyro samples present, scale unconfirmed | One timed 360° rotation |
| H6 | Dedicated IMU stream packets 51/52 | Layout documented, never observed | Enable IMU streaming and capture |
| H7 | Command bodies for LED/TIA config, and the strap's responses | Feature-flag and device-config writes documented from the official app (§10); alarm and haptic bodies decoded from the app (§19) | Capture the official app setting an alarm or LED; read back the responses |
| H8 | Format-2 envelope | Exists, negotiation unknown | Observe a session that switches format |

**Needs more data (a strap, or donated captures)**

| # | Item | Current state | Data that settles it |
|---|---|---|---|
| D1 | R20 LED wavelengths (which source is green, red, infrared) | Source codes 1–4 seen; identity unknown | Captures across a toggle of the `ir_hw_switching` feature flag, or with a known light source |
| D3 | Sleep stages | None yet; the API gives WHOOP's stage totals per night | A stage model checked against those totals |
| D4 | R20 heart rate with motion | Works on one resting session (r ≈ 0.8, ~2 bpm) | R20 with motion and a dense reference; more wearers |
| D8 | R18 provisional fields | Status words 77/79 tied to the 20-minute measurement windows; bytes 106–113 characterised but unexplained (§12, §13) | Correlation against a WHOOP export over many nights |
| D9 | R22 v9 channel meaning and R26 sample units | Structure only | Captures with the related feature flags toggled |
| D10 | Event payloads | Header, payload length and BATTERY_LEVEL payload decoded; 8 unnamed event numbers seen; other payloads opaque (§9) | More captures of each event |

**Scores**

| Item | Current state | What settles it |
|---|---|---|
| When debt is 1/2 and when 9/14 | "9/14 from the seventh night on, when the last sleep score was 77 or more" is right on 22 of 22 deciding nights of one wearer; it was found on 19 of them and right on the 3 kept apart | The same rule on a second wearer |
| Stress from heart rate | Not attempted standalone; WHOOP's sleep stress is in the app only | Owner-logged stress minutes as labels |
| The 27-night bar for a score model | Reached: 27 to 31 nights. The strain part of sleep need is Proven. Recovery works on two wearers; day strain has one wearer and 9 days with lifting or skiing | Day strain and the debt switch on a second wearer |

### Evidence levels for the protocol

Every fact in the schema carries one of these levels:

| Level | Meaning |
|---|---|
| **corpus** | Verified in this repository on frames captured from real 5/MG straps. |
| **own strap** | Measured on the owner's strap against that owner's WHOOP values for the same nights. |
| **apk** | Read from static analysis of the official Android app (5.473.0 and 5.475.0), facts only. |
| **community** | Documented by NOOP, goose, OpenStrap or Johga; partly hardware-confirmed by them. |
| **constructed** | An arithmetic or structural rule with no physical validation. |

| Area | Level |
|---|---|
| Envelope, CRCs, padding, reassembly | corpus |
| CLIENT_HELLO, HISTORY_END token, history ACK | corpus + own strap |
| Command / event / packet-type numbers, destructive set, device families | apk |
| GET_DATA_RANGE cursor fields and newest-page clock | corpus (589 replies, 21 sessions) + apk |
| R18 heart rate, R-R (ms), steps, skin temperature, band state | corpus + own strap (0 undecodable in 3,977,396 frames) |
| R-R unit (R18, 0x2A37; packet 40 moderate) | corpus (beat-for-beat match + phone clock) + own strap |
| R20 block layout and which channels carry the pulse | corpus |
| R26 contiguity and heart rate | corpus + own strap (862 of 2,585 bursts) |
| R16/R17 MG ECG structure, event payloads, console text | corpus + community |
| Feature-flag keys and the official app's values | corpus |
| R21 accelerometer scale | own strap |
| R21 gyro, R22, packets 51/52 | community |

## How it compares

Protocol rows checked on 2026-10-19 against the source of each project; score rows on 2026-11-19 against NOOP `main` at
`2a1de760`. Goose and NOOP are full apps; this repository is a protocol library with score formulas, so the comparison leaves
out what only an app has.

| | wearable5.0 | [goose](https://github.com/b-nnett/goose) (archived) | [NOOP](https://github.com/ryanbr/noop) 5/MG path |
|---|---|---|---|
| Format-1 framing, CRCs, reassembly | ✅ strict (rejects bad CRC) | ✅ lenient (keeps truncated / bad-CRC frames with warnings) | ✅ |
| Command table | 87, with source per entry | 75, with risk gates | 80 |
| Commands 146–147, 155–159 (new clock pair, certificates, `LOCK_DEVICE`) | ✅ | — | — |
| Event table | 58 | 33 | 58 |
| HISTORY_END token and ACK | ✅ | ✅ | ✅ |
| GET_DATA_RANGE backlog in pages | ✅ | ✅ | ✅ (diagnostic only) |
| GET_DATA_RANGE newest-page clock (field-exact) | ✅ | — | — (timestamp scan, not fed to 5/MG sync) |
| R18 fields (HR, R-R, gravity, steps, skin temp, band state) | ✅ | header + HR byte | ✅ |
| R-R unit | ✅ ms (proven on captures) | — | ✅ ms (fixed in #2046 / #2195) |
| MG ECG R16/R17 | ✅ | — | ✅ |
| Event payloads, console text | ✅ | names only | ✅ (console), partial events |
| R20 optical blocks, all ten channels | ✅ | — | ✅ |
| R21 IMU arrays, R26 delta reconstruction, R22 v9 | ✅ | summaries | ✅ |
| HR from raw optical (R26, R20) | ✅ R26 asleep: 1.85 bpm with a shuffled control (§16); awake and R20 limited (§14) | — | ✅ PPG heart rate |
| Official app's feature-flag values and sync cadence | ✅ | — | flag keys only |
| SpO₂ (R18 byte 82) | ✅ per-window helper and measurement schedule; 0.72 % from WHOOP, r = 0.81, on 31 nights | — | 🟡 tri-mode candidate, not shown as a metric |
| Device-family table incl. battery-pack service | ✅ | partial | `1150…` listed as unsupported |
| Machine-readable schema with evidence per fact | ✅ | — | ✅ (no per-fact source) |
| Python + Swift + Kotlin with enforced parity | ✅ | Rust + Swift | Swift + Kotlin |
| Score formulas checked against WHOOP's own values | ✅ closer than NOOP on the mean of every score ([above](#whoop-score-and-protocol-comparison-with-noop)) | — | own scorers (Charge, Effort, Rest) |
| WHOOP's workout zones (% of heart-rate reserve from 40 %) | ✅ | — | % of max HR from 50 % |
| BLE client, storage, UI | — (out of scope) | ✅ | ✅ |

Most protocol offsets here were first documented by NOOP and goose; this repository consolidates
them, adds the current app's tables, and contributes findings from real captures: the GET_DATA_RANGE
newest-page clock on 589 replies, the official app's feature-flag values and sync cadence, the byte-82
measurement schedule, and independent confirmation of results NOOP reached first (R-R in ms, byte 82
as SpO₂, optical heart rate). Since then it adds the reverse-engineered score model and its head-to-head with NOOP. Other community
decoders exist, for example [whoop-local](https://github.com/a9eelsh/whoop-local) (single-file
Python, derives HRV from R26).

## Using it from NOOP

This project began as research for [NOOP](https://github.com/ryanbr/noop). [NOOP_HANDOFF.md](NOOP_HANDOFF.md) lists each change NOOP can take: the score formulas with their
head-to-head against NOOP's own scorers, the protocol fixes, and the metrics on 31 paired nights. Each row says what to change, the
evidence, and where it goes in NOOP. The ten pull requests opened from here were closed unmerged on 20 November; none is open.

## Contributing data

**Test a formula on your own data.** [Open an issue](https://github.com/LeonardSEO/wearable5.0/issues/new) with the model version,
sample size, inputs, mean absolute error and whether you refitted any constants. [Issue #1](https://github.com/LeonardSEO/wearable5.0/issues/1)
shows how a comparison like this changed the Recovery model. Aggregate results are enough.

If you also want to contribute 5.0 or MG captures, prepare a filtered archive locally:

```bash
python3 re/prepare_donation.py rejected_history.jsonl noop-strap-log-*.txt my_whoop_data.zip --out my-donation
```

It accepts NOOP's raw history archive (`rejected_history.jsonl`), NOOP strap logs and captures, an
iOS `.pklg` or Android `btsnoop_hci.log`, and the WHOOP data export (zip or folder). It keeps only
CRC-valid 5/MG frames of listed types (records, live heart rate, history, events, selected commands), so names,
serials, battery-pack traffic and firmware console text stay out. It drops the journal and every notes column of the export, and writes
`my-donation.zip` with a `MANIFEST.json` that lists what was kept and removed. Review the contents locally. The archive can still contain sensitive health data. Keep it private unless you intend to make those data public.

Most valuable: **one night** of data plus the WHOOP export for that same night. It lets SpO₂, HRV,
sleep and skin temperature be compared directly with the official values. See [re/README.md](re/README.md)
for the analysis workflow.

## Credits

This work stands on the community's protocol research. With thanks to:

- [ryanbr/noop](https://github.com/ryanbr/noop) and its contributors, for the most complete public 5/MG
  documentation and test vectors; @p3LZ3r for the v20 corpus and ground truth in #1992; and every
  strap owner who attached logs to its issues.
- [digitalerdude](https://github.com/digitalerdude/noop/releases/tag/whoop5-hci-capture-2026-07-10)
  for the overnight iOS HCI capture, and [megablocks/openwhoop](https://github.com/megablocks/openwhoop)
  for the WHOOP MG btsnoop capture.
- [tanarchytan/whoop-rs](https://github.com/tanarchytan/whoop-rs), [Asherlc/dofek](https://github.com/Asherlc/dofek),
  [sennnen/maverick](https://github.com/sennnen/maverick) and
  [Sophonbot0/whoop-vault](https://github.com/Sophonbot0/whoop-vault) for published real frames.
- [b-nnett/goose](https://github.com/b-nnett/goose), the first public 5.0 BLE client.
- [OpenStrap/protocol](https://github.com/OpenStrap/protocol) and
  [Johga's Gadgetbridge branch](https://codeberg.org/Johga/Gadgetbridgefork/src/branch/whoop).
- tazjin, [Gadgetbridge #5731](https://codeberg.org/Freeyourgadget/Gadgetbridge/issues/5731).
- [majcheradam](https://github.com/majcheradam/whoop-formulas), for testing the score formulas on a second wearer.
- [johnmiddleton12/wearable](https://github.com/johnmiddleton12/wearable), whose WHOOP 4.0 method this
  repository follows.

Released under the [MITNC-1.0 License](LICENSE).
