"""Runs LOOPØ's pulse and RMSSD code on light recorded by a WHOOP 5.0, against the strap's own heart rate and R-R.

Written for https://github.com/Het-Bhavsar/loop0/issues/4. WHOOP records light (R26) in bursts of 40 s, so LP0_HRV_N is set to
40 s in a temporary copy; nothing else in LOOPØ's code changes. There is no motion data with most bursts, so its motion filter
is not tested. Prints aggregates only: no timestamps, identifiers or frames. Needs a C compiler.

Usage: python3 re/loop0_wrist_check.py <loop0 checkout> <folder with frames.jsonl> [more folders]
"""
from __future__ import annotations

import glob
import multiprocessing as mp
import os
import shutil
import statistics as st
import subprocess
import sys
import tempfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "python")]
from validate_own_strap import frames_in  # noqa: E402
from whoop5.decode import decode_frame  # noqa: E402
from whoop5.experimental import hr_from_r26, rmssd_ms  # noqa: E402

SECONDS, HZ = 40, 25
STILL = 0.03  # motion_summary, as in analyze_r26_failure.py
# In: the samples of one burst per line. Out: seconds after the first 8, those with a clear pulse, their mean rate, RMSSD, good_pct.
HARNESS = r"""
#include "lp0_health.h"
#include <stdio.h>
int main(void) {
    static lp0_hrv_t h;
    float v;
    while (scanf("%f", &v) == 1) {
        lp0_ppg_t p;
        double sum = 0;
        int all = 0, clear = 0;
        lp0_ppg_init(&p);
        lp0_hrv_restart(&h);
        for (int i = 0; i < LP0_HRV_N; i++) {
            if (i && scanf("%f", &v) != 1)
                return 1;
            if (lp0_ppg_push(&p, v) && i >= 8 * LP0_PPG_HZ - 1) {
                all++;
                if (p.conf > 0.45f)
                    clear++, sum += p.hr;
            }
            lp0_hrv_push(&h, v, true, p.conf > 0.45f ? p.hr : 0);
        }
        printf("%d %d %f %f %d\n", all, clear, clear ? sum / clear : 0, h.rmssd, h.good_pct);
    }
    return 0;
}
"""


def build(checkout: str, folder: str) -> str:
    firmware = os.path.join(checkout, "firmware")
    kit = os.path.join(firmware, "third_party", "nsx-physiokit")
    core = shutil.copytree(os.path.join(firmware, "core"), os.path.join(folder, "core"))
    header = os.path.join(core, "lp0_health.h")
    with open(header, encoding="utf-8") as f:
        text = f.read()
    minute = "#define LP0_HRV_N (60 * LP0_PPG_HZ)"
    if text.count(minute) != 1:
        sys.exit("LP0_HRV_N is defined differently in this LOOPØ version: check it before trusting the result")
    with open(header, "w", encoding="utf-8") as f:
        f.write(text.replace(minute, f"#define LP0_HRV_N ({SECONDS} * LP0_PPG_HZ)"))
    main_c, out = os.path.join(folder, "main.c"), os.path.join(folder, "harness")
    with open(main_c, "w") as f:
        f.write(HARNESS)
    subprocess.run(["cc", "-O2", "-w", "-I" + core, "-I" + os.path.join(firmware, "tests", "host_dsp"),
                    "-I" + os.path.join(kit, "includes-api"), main_c, *glob.glob(os.path.join(core, "*.c")),
                    *(os.path.join(kit, "src", f"pk_{m}.c") for m in ("ppg", "hrv", "imu", "math", "filter")),
                    "-lm", "-o", out], check=True)
    return out


def read(folder: str) -> tuple[dict, dict]:
    r18, r26 = {}, {}
    for f in frames_in(folder):
        if len(f) not in (124, 88):
            continue
        d = decode_frame(f)
        if d.get("layout") == 18:
            r18.setdefault(d["unix_s"], (d["heart_rate"], d["rr_ms"], d["band_state"]))
        elif d.get("layout") == 26:
            r26.setdefault(d["record_index"], d)
    return r18, r26


def bursts(r18: dict, r26: dict) -> list[dict]:
    by = defaultdict(dict)
    for r in r26.values():
        by[r["unix_s"]].setdefault(r["burst_counter"], r)
    out = []
    for b in hr_from_r26(list(r26.values())):
        span = range(b["start_unix"], b["end_unix"] + 1)
        strap = [r18[t] for t in span if t in r18]
        hr = [h for h, _, _ in strap if 25 <= h <= 230]
        records = [by[t][b["burst_counter"]] for t in span]
        light = [s for r in records for s in r["samples"]]
        if hr and len(span) == SECONDS and len(light) == SECONDS * HZ:
            out.append({"light": light, "hr": st.mean(hr), "rmssd": rmssd_ms([x for _, rr, _ in strap for x in rr]),
                        "asleep_still": st.mode(s for _, _, s in strap) == "SLEEP"
                        and st.mean(r["motion_summary"] for r in records) < STILL})
    return out


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    r18, r26 = {}, {}
    with mp.Pool(min(4, len(sys.argv) - 2)) as pool:
        for a, b in pool.imap(read, sys.argv[2:]):
            r18, r26 = {**a, **r18}, {**b, **r26}
    rows = bursts(r18, r26)
    if not rows:
        sys.exit("no 40 s light bursts with a strap heart rate in these folders")
    with tempfile.TemporaryDirectory() as folder:
        text = subprocess.run([build(sys.argv[1], folder)], input="\n".join(" ".join(map(str, r["light"])) for r in rows),
                              capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(text) == len(rows)
    pulse = []
    for r, line in zip(rows, text):
        seconds, clear, hr, rmssd, good = map(float, line.split())
        r["light_rmssd"], r["good"] = rmssd, good
        if 2 * clear >= seconds:
            pulse.append(abs(hr - r["hr"]))
    print(f"pulse: a value on {len(pulse)} of {len(rows)} bursts"
          + (f", error median {st.median(pulse):.1f}, mean {st.mean(pulse):.1f} bpm" if pulse else ""))
    still = [r for r in rows if r["asleep_still"]]
    both = [r for r in still if r["light_rmssd"] and r["rmssd"]]
    print(f"RMSSD against R-R, asleep with a still wrist: {len(still)} windows")
    for limit in (80, 90, 95, 100):
        kept = [r for r in both if r["good"] >= limit]
        if kept:
            e = [abs(r["light_rmssd"] - r["rmssd"]) for r in kept]
            print(f"  good_pct >= {limit:3d}: {len(kept):4d} with a value, error median {st.median(e):.1f}, mean {st.mean(e):.1f} ms, "
                  f"more than 2x too high {sum(r['light_rmssd'] > 2 * r['rmssd'] for r in kept)}")
    if both:
        print(f"  middle value: light {st.median(r['light_rmssd'] for r in both):.1f}, R-R {st.median(r['rmssd'] for r in both):.1f} ms")


if __name__ == "__main__":
    main()
