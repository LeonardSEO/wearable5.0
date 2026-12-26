# Reverse-engineering analyses

Scripts here run on **real** 5/MG data published by strap owners. Raw corpora are downloaded on
demand into `re/corpus/` (gitignored); only scripts and results are committed.

| Script | Question | Result |
|---|---|---|
| `harvest_frames.py` | Extract every CRC-valid 5/MG frame from a tree of checked-out repos and downloads | de-duplicated JSONL with sources |
| `organize_corpus.py` | Arrange harvested frames and original files into a local corpus with a manifest | `frames/`, `captures/`, `ground_truth/`, `MANIFEST.csv` |
| `prepare_donation.py` | Turn your own archive, logs, HCI capture and WHOOP export into a privacy-safe donation zip | `frames.jsonl`, `whoop_export/`, `MANIFEST.json` |
| `export_noop_db.py` | Export the raw frames NOOP keeps with `enableRawCapture` on (read-only snapshot of its database) | `frames.jsonl`, `whoop.sqlite` |
| `second_wearer.py` | Do another wearer's formulas hold on these nights? ([issue #1](https://github.com/LeonardSEO/wearable5.0/issues/1)) | aggregates on stdout, summarised in FINDINGS §18 |
| `strain_model.py` | Build WHOOP day strain from per-second HR (zones -> TRIMP -> log fit); needs each strain cycle's whole span re-read | fit stats on stdout |
| `compare_noop.py` | Which commands, events and packet types differ between this schema and NOOP's | difference list on stdout |
| `score_search.py` | Search all transforms and combinations of the export's inputs for WHOOP's scores, judged on a holdout and against shuffled scores | verdict per score, `results/score_search_strain_public.txt` |
| `noop_compare.py` | Head-to-head on the same nights: NOOP's own Charge, Rest, sleep need, Effort and zones (through `noop_scores/`, which links an upstream NOOP checkout) and this repository's formulas, each against WHOOP | aggregates on stdout, summarised in NOOP_HANDOFF and FINDINGS §18 |
| `plot_headtohead.py` | Draw the README chart from `noop_compare.py --json` (aggregates only) | `docs/headtohead.svg` |
| `score_formulas.py` | The score formulas in use: sleep need parts, sleep performance, recovery, day strain, zones; self-test on local data | importable; see [SCORE_MODELS.md](SCORE_MODELS.md) |
| `export_diff.py` | What changed between two WHOOP exports: cycles added, removed or rescored | table on stdout |
| `hrr_zones.py` | WHOOP's zones as heart rate reserve from raw HR, and which load fits strain | zone seconds and fits on stdout |
| `loop0_check.py` | Whether our metrics and score formulas run on a LOOPØ band, using its simulator | sleep, HRV, skin temperature, pulse and scores on stdout; `--fixture` rewrites the unit test's recording |
| `loop0_wrist_check.py` | How LOOPØ's pulse and RMSSD code does on light recorded by a WHOOP 5.0 ([loop0 issue 4](https://github.com/Het-Bhavsar/loop0/issues/4)) | aggregates on stdout |
| `whoop_api_fetch.py` | Save your own data from WHOOP's official developer API, read-only, untouched | JSON per run, outside git |
| `api_checks.py` | Check the sleep-need rules and the formulas in use against an API snapshot, and print the next night's debt | hits per rule on stdout |
| `verify_findings.py` | Recompute every claim from the export and API, and fail if one no longer holds | pass or fail per claim, counts only |
| `pipeline.sh` | One command: every metric check against WHOOP's API values, the sleep-need rules, the claim recheck and the head-to-head with NOOP | combined report |
| `validate_own_strap.py` | Every open claim checked on one owner's strap against the WHOOP export, or with `--api=<snapshot>` against WHOOP's official API for every night, with thresholds fixed in advance | `REPORT.md`, `report.json` in the data folder |
| `pklg_extract.py` | Extract 5/MG frames from an iOS PacketLogger (.pklg) or Android btsnoop capture | frames JSONL with direction and ATT handle |
| `analyze_rr_unit.py` | Is R-R in ms or 1/1024 s? (0x2A37 vs R18, phone clock) | `results/rr_unit.txt` — milliseconds |
| `analyze_official_sync.py` | What the official app sends, feature-flag values | `results/official_sync_ios.txt` |
| `analyze_console.py` | Firmware console log reconstruction and inventory | `results/console_inventory.txt` |
| `analyze_overnight_r18.py` | One night of R18 described | `results/overnight_r18.txt` |
| `analyze_r18_b82_windows.py` | Byte-82 SpO₂ measurement windows | `results/r18_b82_windows.txt`, `results/spo2_windows_ios_night.txt` |
| `analyze_r26.py` | R26 contiguity and heart rate vs R18 | `results/r26_analysis.txt` |
| `probe_read_pointer.py` | Re-read trimmed history from your own strap (`fetch`); moves trim, see [REREAD_HISTORY.md](REREAD_HISTORY.md) | `frames.jsonl`, summarised in FINDINGS §17 |
| `analyze_r26_failure.py` | Why R26 heart rate fails awake, and what `hr_from_r26` accepts now | `results/r26_failure.txt`, summarised in FINDINGS §16 |
| `analyze_experimental_metrics.py` | Sleep periods, respiratory rate, skin temperature and R26 HR (library helpers) on a night, vs numpy/scipy | `results/experimental_metrics.txt` |
| `analyze_r20_config.py` | R20 block configuration and two-channel bursts per session | `results/r20_config_bursts.txt` |
| `analyze_r20_hr_sessions.py` | R20 heart rate on every session with a reference | `results/r20_hr_sessions.txt` |
| `analyze_v20_optical.py` | Which R20 channels carry the pulse, and does derived HR track a varying reference? | `results/v20_optical_noop1992.txt`, summarised in FINDINGS §4 |

```bash
re/fetch_corpus.sh                       # needs the GitHub CLI
python3 -m venv .venv && .venv/bin/pip install numpy scipy
.venv/bin/python re/analyze_v20_optical.py re/corpus/v20_frames/rejected_history.jsonl \
    re/corpus/v20_ground_truth/ground_truth_window.csv
```

## Corpus regression

`WHOOP5_CORPUS=<folder built by organize_corpus.py> python3 -m unittest tests.test_corpus` (from
`python/`) decodes every frame of the local corpus. It is skipped when the variable is unset, so CI
never needs the data.

## What else to reverse-engineer

[RE_OPPORTUNITIES.md](RE_OPPORTUNITIES.md) ranks what is left: the firmware-update protocol (app side mapped, strap side not automated), unexercised commands, the app and API, and the current gaps.

## Validating on your own strap

Put NOOP snapshots (`export_noop_db.py`), re-read frames ([REREAD_HISTORY.md](REREAD_HISTORY.md)), HCI captures of the
official app (`.pklg`, `btsnoop_hci.log`) and the WHOOP export (`physiological_cycles.csv` or the export .zip) in one folder, then:

```bash
.venv/bin/python -I re/validate_own_strap.py <folder>
```

Each check reports PASS, FAIL or WAITING against the `CRITERIA` at the top of the script. Night checks
need at least 5 nights that appear in both the frames and the export. A night synced by NOOP never reaches
WHOOP's servers, so let the official app sync first and re-read the night afterwards.

## Weekly loop to add paired nights

Every check and score model gets stronger with more nights that have both our values and WHOOP's. Each round:

1. Wear the strap overnight; let the official WHOOP app sync, and export your data from the app.
2. Re-read the same night(s) raw from the strap: `re/refetch.sh <WhoopProbe.app> <venv-site-packages> <out> "<start>" "<stop>"` (see REREAD_HISTORY.md). It stores where trim was and puts it back. The strap keeps ~3 weeks, so a batch of nights re-reads in one pass.
3. Save an API snapshot with `re/whoop_api_fetch.py` and run `re/pipeline.sh <data-folder> <api-snapshot> [export.zip]`.

`validate_own_strap.py` reports a verdict from 5 paired nights on.

## Donating data

```bash
python3 re/prepare_donation.py <archive / logs / capture / WHOOP export ...> --out my-donation
```

Most useful, in order:
1. One or more **overnight** history offloads (NOOP's `rejected_history.jsonl`, strap logs, or an HCI
   capture of the official app) together with the WHOOP data export for the same nights.
2. Sessions with R21 IMU or R22 records (none are public yet).
3. Firmware versions other than 50.37–50.44.

The tool keeps only CRC-valid 5/MG frames of listed types (see its docstring); firmware console text and battery-pack
packets stay out, because they can name the strap or hold a serial. Dates stay in, because they are what lines frames up with the export. Read `MANIFEST.json`
before you share the zip.
