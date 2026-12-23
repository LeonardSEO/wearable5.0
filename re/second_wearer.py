"""Another wearer's formulas on the owner's nights, next to this repository's, scored against WHOOP.

majcheradam/whoop-formulas (MIT) was fitted on 660 cycles of one other wearer (issue #1). None of its constants saw these nights.
Nothing of it is copied here: point the script at a checkout. Both sides get WHOOP's own inputs from an API snapshot. Aggregates only.

  git clone https://github.com/majcheradam/whoop-formulas ../whoop-formulas
  python re/second_wearer.py ../whoop-formulas <API snapshot folder>
"""
from __future__ import annotations

import importlib.util
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from api_checks import asleep_ms, need_ms  # noqa: E402
from noop_compare import load_api, parse  # noqa: E402
from score_formulas import debt_ms, recovery_lead, sleep_performance  # noqa: E402

MIN_PAST = 10                                  # earlier HRV nights the other formula asks for
REC_L_FROZEN_UTC = "2026-11-25T18:00:00+00:00"  # REC-L was refit on 25 Nov; later nights did not shape it


def line(label: str, pairs: list[tuple[float, float]], tol: float) -> None:
    if not pairs:
        print(f"  {label:44s} n= 0")
        return
    e = [a - b for a, b in pairs]
    print(f"  {label:44s} n={len(e):2d}  mean off {st.mean(map(abs, e)):5.1f}  bias {st.mean(e):+5.1f}  within {tol:g}: {sum(abs(x) <= tol for x in e)}")


def main() -> None:
    spec = importlib.util.spec_from_file_location("whoop_formulas", os.path.join(sys.argv[1], "formulas.py"))
    other = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(other)
    api = load_api(sys.argv[2])
    rec = {r["sleep_id"]: r["score"] for r in api["recoveries"] if r.get("score")}
    nights = [s for s in sorted(api["sleeps"], key=lambda s: s["start"]) if not s["nap"] and s.get("score") and s["id"] in rec]

    rows = []
    for i, s in enumerate(nights):
        r, sc = rec[s["id"]], s["score"]
        past = [(rec[p["id"]]["hrv_rmssd_milli"], p["score"]["sleep_performance_percentage"]) for p in nights[:i]]
        if len(past) < MIN_PAST:
            continue
        hrv, sp, cons = r["hrv_rmssd_milli"], sc["sleep_performance_percentage"], sc["sleep_consistency_percentage"]
        rows.append({"unseen": parse(s["start"]) >= parse(REC_L_FROZEN_UTC), "whoop": r["recovery_score"],
                     "theirs": other.recovery(hrv, sp, [h for h, _ in past], cons),
                     "ours": recovery_lead(past, hrv, sp, r["resting_heart_rate"]),
                     "mean": st.mean(rec[p["id"]]["recovery_score"] for p in nights[:i])})
    for title, sel in ((f"Recovery, nights with at least {MIN_PAST} earlier ones", rows), ("Recovery, nights REC-L had not seen", [x for x in rows if x["unseen"]])):
        print(title)
        line("whoop-formulas, constants of the other wearer", [(x["theirs"], x["whoop"]) for x in sel], 3)
        line("REC-L, constants as frozen", [(x["ours"], x["whoop"]) for x in sel], 3)
        line("the wearer's own mean so far", [(x["mean"], x["whoop"]) for x in sel], 3)

    print("Sleep performance, every night")
    get = lambda s: (asleep_ms(s["score"]["stage_summary"]), need_ms(s["score"]["sleep_needed"]), s["score"]["sleep_consistency_percentage"])
    line("whoop-formulas, constants of the other wearer", [(other.sleep_performance(*get(s), s["score"]["sleep_efficiency_percentage"]),
                                                            s["score"]["sleep_performance_percentage"]) for s in nights], 2)
    line("SP-C2, fitted on part of these nights", [(sleep_performance(*get(s)), s["score"]["sleep_performance_percentage"]) for s in nights], 2)

    hits = {"9/14 above 74 % sleep performance": [], "9/14 from 77 % and the seventh night on": []}
    for i, (p, s) in enumerate(zip(nights, nights[1:]), 1):
        asleep, need, _ = get(p)
        debt, short = s["score"]["sleep_needed"]["need_from_sleep_debt_milli"], need - asleep
        half, more = min(7668000, short / 2), min(7668000, short * 9 / 14)
        if short <= 0 or abs(half - more) < 60000 or min(abs(debt - half), abs(debt - more)) > 2:
            continue  # nothing to choose between, or the debt came from another night
        used_more = abs(debt - more) <= 2
        hits["9/14 above 74 % sleep performance"].append((p["score"]["sleep_performance_percentage"] > 74) == used_more)
        ours = debt_ms(need, asleep, p["score"]["sleep_performance_percentage"], i)
        hits["9/14 from 77 % and the seventh night on"].append(abs(ours - debt) <= 2)
    print("Which debt factor applies, nights where the two differ")
    for k, v in hits.items():
        print(f"  {k:44s} right on {sum(v)} of {len(v)}")


if __name__ == "__main__":
    main()
