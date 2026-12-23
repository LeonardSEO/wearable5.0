"""Head-to-head: NOOP's own scorers and this repository's formulas against WHOOP, on the same nights, cycles and workouts.

NOOP runs through re/noop_scores, a small program that links a NOOP checkout (nothing of NOOP is copied here):
  git -C <noop clone> worktree add --detach ../noop-upstream upstream/main      # upstream ryanbr/noop, not a fork branch
  (cd re/noop_scores && NOOP_DIR=<that worktree> swift build -c release)
  python re/noop_compare.py <API snapshot folder> <own strap data folder> [--noop-dir DIR] [--hr-cache FILE] [--per-night]

Inputs: an API snapshot from re/whoop_api_fetch.py (sleeps, recoveries, cycles, workouts, body_measurement) and a folder of
the owner's strap frames (per-second R18 heart rate). Output is aggregates only; --per-night adds dated rows for local use.

Choices fixed before the first run (tier a: WHOOP's measured inputs go into both sides):
- NOOP gets what its app path uses: WHOOP's HRV, resting HR, respiration and skin temperature per night; sleep totals for its
  Rest; per-second strap HR with the night's resting HR per cycle. Charge runs twice: with NOOP's own Rest (the app path)
  and with WHOOP's sleep performance. WHOOP's consistency into Rest and WHOOP's maximum HR into the zones favour NOOP.
- Sleep need: each side its own model. Both start from zero debt, skip days without a sleep record, get the same naps and
  leave out the first WARMUP nights. Ours chains baseline + debt + recent-strain need - nap asleep from its own previous need.
- Ours: sleep score and day strain are leave-one-out with the fitted constants refitted per fold; recovery uses constants of another
  wearer; the zone rule ZR-1 was frozen before the later workouts. The baseline line and debt switch of sleep need were found on
  these nights. NOOP never saw this data.
"""
from __future__ import annotations

import argparse
import bisect
import datetime as dt
import json
import math
import os
import statistics as st
import subprocess
import sys
from collections import defaultdict

from scipy.optimize import least_squares, minimize_scalar

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hrr_zones import ZONE_KEYS, zone_seconds  # noqa: E402
from score_formulas import (activity_strain, baseline_ms, cardio_load, debt_ms, recovery, sleep_performance,  # noqa: E402
                            strain_from_load, strain_need_ms)

BINARY = os.path.join(HERE, "noop_scores", ".build", "release", "noop-scores")
WARMUP = 3            # nights not scored for sleep need and sleep score while both debt models start from zero
FIRST_RECOVERY = 4    # WHOOP calibrates the first recoveries; scoring starts after them
ZR1_REST = 58         # zone rule ZR-1, frozen on the workouts before ZR1_FROZEN_UTC (re/hrr_zones.py)
ZR1_FROZEN_UTC = "2026-11-05T18:00:00+00:00"
MUSCULAR = {"skiing", "weightlifting"}   # these add muscular load; cycles with them are also reported apart
WITHHELD_WORKOUTS = 5
RECOVERY_HISTORY = 10  # earlier nights the recovery formula is meant to have


def parse(t: str) -> dt.datetime:
    return dt.datetime.fromisoformat(t.replace("Z", "+00:00"))


def load_api(folder: str):
    def load(name):
        x = json.load(open(os.path.join(folder, f"{name}.json")))
        return x.get("records", x) if isinstance(x, dict) and "records" in x else x
    return {n: load(n) for n in ("sleeps", "recoveries", "cycles", "workouts", "body_measurement")}


def asleep(s: dict) -> int:
    t = s["score"]["stage_summary"]
    return t["total_light_sleep_time_milli"] + t["total_slow_wave_sleep_time_milli"] + t["total_rem_sleep_time_milli"]


def summary(label: str, pairs, tol: float, unit: str = "") -> dict:
    e = [abs(a - b) for a, b in pairs]
    out = {"label": label, "n": len(e), "mean": float(st.mean(e)), "max": float(max(e)), "within": int(sum(x <= tol for x in e)), "tol": tol}
    print(f"  {label:58s} n={out['n']:2d}  mean {out['mean']:6.2f}{unit}  worst {out['max']:6.2f}{unit}  within {tol:g}: {out['within']}")
    return out


def covered(secs: list[int], b0: float, b1: float) -> list[int] | None:
    """The strap seconds inside [b0, b1), or None when they cover less than 80 % of it."""
    part = secs[bisect.bisect_left(secs, b0):bisect.bisect_left(secs, b1)]
    return part if len(part) >= 0.8 * (b1 - b0) else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("api")
    ap.add_argument("strap")
    ap.add_argument("--noop-dir", default=os.environ.get("NOOP_DIR", os.path.join(HERE, "..", "..", "noop-upstream")))
    ap.add_argument("--hr-cache", help="JSON file to keep the per-second HR between runs (local, never commit)")
    ap.add_argument("--per-night", action="store_true", help="also print dated rows (local use only)")
    ap.add_argument("--json", help="write the aggregates here")
    a = ap.parse_args()

    api = load_api(a.api)
    if a.hr_cache and os.path.exists(a.hr_cache):
        hr = {int(k): v for k, v in json.load(open(a.hr_cache)).items()}
    else:
        from strain_model import hr_by_second
        hr = hr_by_second(a.strap)
        if a.hr_cache:
            json.dump(hr, open(a.hr_cache, "w"))
    secs = sorted(hr)
    by_minute = defaultdict(list)
    for t in secs:
        by_minute[t // 60].append(hr[t])
    minute_hr = {m: round(sum(v) / len(v), 2) for m, v in by_minute.items()}
    commit = subprocess.run(["git", "-C", a.noop_dir, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()

    allsleeps = sorted(api["sleeps"], key=lambda s: s["start"])
    mains = [s for s in allsleeps if not s["nap"]]
    rec = {r["sleep_id"]: r["score"] for r in api["recoveries"]}
    cycles = sorted(api["cycles"], key=lambda c: c["start"])
    max_hr = api["body_measurement"]["max_heart_rate"]
    nap_after: dict = {}
    for s in allsleeps:
        if s["nap"]:
            before = [m for m in mains if m["start"] < s["start"]]
            if before:
                nap_after[before[-1]["id"]] = nap_after.get(before[-1]["id"], 0) + asleep(s)

    # ---- NOOP side
    nights = []
    for s in mains:
        sc, r, t = s["score"], rec.get(s["id"]) or {}, s["score"]["stage_summary"]
        nights.append({"hrv": r.get("hrv_rmssd_milli"), "rhr": r.get("resting_heart_rate"), "resp": sc.get("respiratory_rate"),
                       "sleepPerf": sc["sleep_performance_percentage"], "skinTemp": r.get("skin_temp_celsius"),
                       "tst": asleep(s) / 1000, "inBed": t["total_in_bed_time_milli"] / 1000,
                       "efficiency": sc["sleep_efficiency_percentage"] / 100,
                       "restorative": (t["total_slow_wave_sleep_time_milli"] + t["total_rem_sleep_time_milli"]) / 1000,
                       "deep": t["total_slow_wave_sleep_time_milli"] / 1000, "consistency": sc["sleep_consistency_percentage"] / 100,
                       "creditedSleepMin": (asleep(s) + nap_after.get(s["id"], 0)) / 60000})
    rhr_at = {s["start"][:16]: rec[s["id"]]["resting_heart_rate"] for s in mains if s["id"] in rec}
    peak = max(hr.values())
    resting = lambda t: st.mean([rec[s["id"]]["resting_heart_rate"] for s in mains
                                 if s["id"] in rec and parse(s["start"]).timestamp() <= t + 120][-28:])
    cyc_in, cyc_rows = [], []
    for c in cycles:
        if not c.get("end"):
            continue
        b0, b1 = parse(c["start"]).timestamp(), parse(c["end"]).timestamp()
        inside = covered(secs, b0, b1)
        if inside is None:
            continue
        sports = {w["sport_name"] for w in api["workouts"] if c["start"] <= w["start"] < c["end"]}
        cyc_in.append({"hr": [[t, hr[t]] for t in inside], "restingHR": rhr_at.get(c["start"][:16]), "maxHR": peak})
        cyc_rows.append({"start": c["start"], "end": c["end"], "strain": c["score"]["strain"], "muscular": bool(sports & MUSCULAR), "rest": resting(b0),
                         "sessions": [(parse(w["end"]) - parse(w["start"])).total_seconds() / 60 for w in api["workouts"]
                                      if c["start"] <= w["start"] < c["end"] and w["sport_name"] in MUSCULAR],
                         "minutes": [minute_hr[m] for m in range(int(b0) // 60, int(b1) // 60) if m in minute_hr]})
    wk_in, wk_rows = [], []
    for w in sorted(api["workouts"], key=lambda w: w["start"]):
        b0, b1 = int(parse(w["start"]).timestamp()), int(parse(w["end"]).timestamp())
        sec = covered(secs, b0, b1)
        if sec is None:
            continue
        wk_in.append({"hr": [[t, hr[t]] for t in sec], "maxHR": max_hr})
        wk_rows.append({"start": w["start"], "strain": w["score"]["strain"], "muscular": w["sport_name"] in MUSCULAR, "rest": resting(b0), "hrs": [hr[t] for t in sec], "duration": b1 - b0,
                        "whoop": [w["score"]["zone_durations"][k] / 1000 for k in ZONE_KEYS],
                        "unseen": parse(w["start"]) >= parse(ZR1_FROZEN_UTC)})
    out = json.loads(subprocess.run([BINARY], input=json.dumps({"nights": nights, "cycles": cyc_in, "workouts": wk_in}),
                                    text=True, capture_output=True, check=True).stdout)

    # ---- our side: sleep need chained from our own previous need
    need, prev = [], None
    for i, s in enumerate(mains):
        on = parse(s["start"])
        c = [c for c in cycles if c.get("end") and abs(parse(c["end"]).timestamp() - on.timestamp()) < 120]
        sn = strain_need_ms(c[0]["score"]["strain"]) if c else s["score"]["sleep_needed"]["need_from_recent_strain_milli"]
        debt = debt_ms(prev[0], asleep(prev[1]), sleep_performance(asleep(prev[1]), prev[0], prev[1]["score"]["sleep_consistency_percentage"]), i) if prev else 0
        n = baseline_ms(on) + debt + sn - (nap_after.get(prev[1]["id"], 0) if prev else 0)
        need.append(n)
        prev = (n, s)

    whoop_need = [sum(s["score"]["sleep_needed"].values()) for s in mains]
    whoop_sp = [s["score"]["sleep_performance_percentage"] for s in mains]
    cons = [s["score"]["sleep_consistency_percentage"] for s in mains]
    scored = range(WARMUP, len(mains))
    res = {"noop_commit": commit, "nights": len(mains)}
    res["need_whoop_mean_min"] = float(st.mean(whoop_need[i] / 60000 for i in scored))  # scale for the chart
    print(f"NOOP {commit}; {len(mains)} main sleeps, {len(cyc_rows)} cycles and {len(wk_rows)} workouts with strap HR\n")

    print("Sleep need (minutes):")
    res["need_noop"] = summary("NOOP: personalized need + 55 % debt ledger",
                               [(out["needMin"][i], whoop_need[i] / 60000) for i in scored if out["needMin"][i] is not None], 15, " min")
    res["need_ours"] = summary("ours: baseline + debt + recent-strain need - nap",
                               [(need[i] / 60000, whoop_need[i] / 60000) for i in scored], 15, " min")

    def sp_fit(x):
        def f(p, rows):
            return [p[0] - p[1] * x[i][0] ** -p[2] + p[3] * (x[i][1] - 80) - whoop_sp[i] for i in rows]
        return f

    def sp_loo(x):
        f = sp_fit(x)
        fit = lambda rows: least_squares(lambda p: f(p, rows), [94.8, 4.68, 2.88, 0.236]).x
        return lambda i_s: [(f(fit([j for j in range(len(x)) if j != i]), [i])[0] + whoop_sp[i], whoop_sp[i]) for i in i_s]

    own = [(asleep(s) / need[i], cons[i] or 80) for i, s in enumerate(mains)]
    whoops = [(asleep(s) / whoop_need[i], cons[i] or 80) for i, s in enumerate(mains)]
    print("Sleep score (points):")
    res["sp_noop"] = summary("NOOP Rest, its own need", [(out["rest"][i], whoop_sp[i]) for i in scored if out["rest"][i] is not None], 2)
    res["sp_ours"] = summary("ours SP-C2 on our own need, leave-one-out", sp_loo(own)(scored), 2)
    res["sp_ours_whoop_need"] = summary("ours SP-C2 on WHOOP's need, leave-one-out, every night", sp_loo(whoops)(range(len(mains))), 2)

    # recovery: whoop-formulas, no constant fitted on these nights; sleep score from our own need (SP-C2 as frozen)
    rows = [(s, rec[s["id"]]) for s in mains if s["id"] in rec]
    own_sp = {s["id"]: sleep_performance(asleep(s), need[i], cons[i]) for i, s in enumerate(mains)}
    ours_rec = [(recovery([x["hrv_rmssd_milli"] for _, x in rows[:i]], r["hrv_rmssd_milli"], own_sp[s["id"]],
                          s["score"]["sleep_consistency_percentage"]), r["recovery_score"]) if i > 1 else None for i, (s, r) in enumerate(rows)]

    whoop_rec = {s["id"]: r["recovery_score"] for s, r in rows}
    idx_rec = [mains.index(s) for s, _ in rows][FIRST_RECOVERY:]
    print("Recovery (points), nights after WHOOP's calibration:")
    res["rec_noop_own_rest"] = summary("NOOP Charge with its own Rest (app path)",
                                       [(out["chargeOwnRest"][i], whoop_rec[mains[i]["id"]]) for i in idx_rec if out["chargeOwnRest"][i] is not None], 3)
    res["rec_noop_whoop_sp"] = summary("NOOP Charge with WHOOP's sleep performance",
                                       [(out["charge"][i], whoop_rec[mains[i]["id"]]) for i in idx_rec if out["charge"][i] is not None], 3)
    res["rec_ours"] = summary("ours: whoop-formulas, never fitted on this wearer", ours_rec[FIRST_RECOVERY:], 3)
    late = [i for i in idx_rec if rows.index((mains[i], rec[mains[i]["id"]])) >= RECOVERY_HISTORY]
    print(f"Recovery (points), nights with {RECOVERY_HISTORY} or more earlier ones:")
    res["rec_noop_late"] = summary("NOOP Charge with its own Rest (app path)",
                                   [(out["chargeOwnRest"][i], whoop_rec[mains[i]["id"]]) for i in late if out["chargeOwnRest"][i] is not None], 3)
    res["rec_ours_late"] = summary("ours: whoop-formulas, never fitted on this wearer", ours_rec[RECOVERY_HISTORY:], 3)

    # day strain: gate, free minutes and load per minute refitted without the scored cycle and its workouts
    def ds_loo(sel):
        res_ = []
        for i in sel:
            c = cyc_rows[i]
            train = [x for x in cyc_rows if x is not c and not x["muscular"]]
            gate = minimize_scalar(lambda g: sum((strain_from_load(cardio_load(x["minutes"], x["rest"], max_hr, g)) - x["strain"]) ** 2
                                                 for x in train), bounds=(0.2, 0.45), method="bounded").x
            # what a lifting or skiing workout scores above its heart rate, in load units, at this fold's gate
            lifts = [(w["duration"] / 60, math.expm1((w["strain"] - 3.756623) / 8.531223) / 0.010644
                      - cardio_load(w["hrs"], w["rest"], max_hr, gate) / 60)
                     for w in wk_rows if w["muscular"] and not c["start"] <= w["start"] < c["end"]]
            best = (float("inf"), 0, 0.0)
            for free in range(46):
                x = [max(0, d - free) for d, _ in lifts]
                xx = sum(v * v for v in x)
                slope = max(0.0, sum(v * e for v, (_, e) in zip(x, lifts)) / xx) if xx else 0.0
                best = min(best, (sum((slope * v - e) ** 2 for v, (_, e) in zip(x, lifts)), free, slope))
            muscle = best[2] * sum(max(0, d - best[1]) for d in c["sessions"])
            res_.append((strain_from_load(cardio_load(c["minutes"], c["rest"], max_hr, gate) + muscle), c["strain"]))
        return res_

    effort = [(e * 21 / 100, c["strain"]) for c, e in zip(cyc_rows, out["effort"]) if e is not None]
    cardio = [i for i, c in enumerate(cyc_rows) if not c["muscular"]]
    print("Day strain (WHOOP 0-21; NOOP's Effort x 21/100):")
    res["strain_noop"] = summary("NOOP Effort, every cycle", effort, 0.3)
    res["strain_ours"] = summary("ours DS-M, leave-one-out, every cycle", ds_loo(range(len(cyc_rows))), 0.3)
    res["strain_noop_cardio"] = summary("NOOP Effort, cycles without skiing or weightlifting", [effort[i] for i in cardio], 0.3)
    res["strain_ours_cardio"] = summary("ours DS-M, leave-one-out, same cycles", ds_loo(cardio), 0.3)

    held = wk_rows[-WITHHELD_WORKOUTS:]
    print("Workout strain, the last workouts, withheld when the constants were fitted:")
    rest_of = lambda w: (w["rest"], max_hr)
    res["workout_cardio_only"] = summary("the same curve without muscular load",
                                         [(strain_from_load(cardio_load(w["hrs"], *rest_of(w), 0.31265) / 60), w["strain"]) for w in held], 0.3)
    res["workout_ours"] = summary("ours, constants as frozen", [(activity_strain(w["hrs"], *rest_of(w), w["muscular"]), w["strain"]) for w in held], 0.3)

    print(f"Workout zones (% of the workout in a different zone than WHOOP; maximum HR {max_hr} for both):")
    for tag, unseen in (("workouts after ZR-1 was frozen", True), ("workouts ZR-1 was chosen on", False)):
        sel = [(w, z) for w, z in zip(wk_rows, out["zones"]) if w["unseen"] == unseen]
        if not sel:
            print(f"  {tag:32s} no workout with strap heart rate")
            continue
        for name, get in (("NOOP %HRmax 50/60/70/80/90", lambda w, z: z), ("ours ZR-1 %HRR 40/60/70/80/90", lambda w, z: zone_seconds(w["hrs"], ZR1_REST, max_hr))):
            wrong = [sum(abs(p - q) for p, q in zip(get(w, z), w["whoop"])) / 2 / w["duration"] * 100 for w, z in sel]
            key = f"zones_{'noop' if name.startswith('NOOP') else 'ours'}_{'unseen' if unseen else 'chosen_on'}"
            res[key] = {"n": len(sel), "mean": float(st.mean(wrong)), "max": float(max(wrong))}
            print(f"  {tag:32s} {name:30s} n={len(sel)}  mean {st.mean(wrong):5.1f} %  worst {max(wrong):5.1f} %")

    if a.per_night:
        print("\nPer night (local use only): start, WHOOP need min, NOOP need, ours, WHOOP SP, NOOP Rest, SP-C2 own need")
        for i, s in enumerate(mains):
            print(f"  {s['start'][:16]}  {whoop_need[i] / 60000:6.1f} {out['needMin'][i] or float('nan'):6.1f} {need[i] / 60000:6.1f}"
                  f"  {whoop_sp[i]:5.1f} {out['rest'][i] or float('nan'):5.1f} {sleep_performance(asleep(s), need[i], cons[i]):5.1f}")
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
