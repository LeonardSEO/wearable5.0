"""WHOOP's scores from strap data: how far each formula is off, and on which nights, is in SCORE_MODELS.md.

The strain part of sleep need is within 1.1 ms on 30 of 30 nights. The rest are fits on one or two wearers. The strain curve and
`recovery` use the structure and constants of majcheradam/whoop-formulas (MIT, notice in LICENSE-whoop-formulas), fitted on another
wearer. Self-test: python3 re/score_formulas.py <math_round6 folder> (local data, never in git).
"""
import csv
import datetime as dt
import math
import statistics as st
import sys

DEBT_CAP_MS = 7668000
STRAIN_NEED_MAX_MS = 6_120_000  # 102 minutes
MUSCLE_FREE_MIN = 12            # minutes of a lifting or skiing session that add no muscular load
MUSCLE_LOAD_PER_MIN = 2.13351306
GATE = 0.323484997              # share of heart-rate reserve where day load starts counting


def baseline_ms(sleep_start_utc: dt.datetime) -> float:
    """Personal line, refit 25 Nov on 21 nights: falls 283.9 ms per UTC calendar day of the sleep start; at most 2.8 ms off."""
    return 27834331.1 - 283.8850 * (sleep_start_utc.date() - dt.date(2026, 11, 2)).days


def debt_ms(need: int, asleep: int, sleep_perf: float, nights: int) -> int:
    """Debt charged to the next sleep from the last scored main sleep: 1/2 or 9/14 of its shortfall, capped. sleep_perf is that
    sleep's score, nights the number of main sleeps so far, that one included. Shortfall and cap are exact; the switch between the
    factors is right on 22 of 22 nights of one wearer. A nap or a day without a sleep record leaves the debt unchanged."""
    f = 9 / 14 if nights >= 7 and sleep_perf >= 77 else 1 / 2
    return max(0, min(DEBT_CAP_MS, math.floor(f * (need - asleep))))


def strain_need_ms(day_strain: float) -> float:
    """A logistic in the day strain of the cycle that ends at sleep onset. No personal constant."""
    return STRAIN_NEED_MAX_MS / (1 + math.exp((17 - day_strain) / 3.5))


def sleep_performance(asleep: int, need: int, consistency: float, high_stress_min: float = 0) -> float:
    """0-100. consistency 0 (WHOOP's value before it has history) counts as 80. The stress term rests on one night. Fitted on
    normal nights: the power falls below 0 under about a third of the need, where it is held at 0."""
    if need <= 0:
        raise ValueError("need must be positive")
    if asleep <= 0:
        return 0.0
    c = consistency or 80
    v = 94.81929 - 4.67893 * (asleep / need) ** -2.88390 + 0.23588 * (c - 80) - 0.0862 * high_stress_min
    return max(0.0, min(100.0, v))


def cardio_load(minute_hr: list[float], rest: float, hr_max: float, gate: float = GATE) -> float:
    """Cardiovascular load: each minute weighs exponentially more with heart-rate reserve, and almost nothing below the gate."""
    load = 0.0
    for h in minute_hr:
        r = max(-0.29, min(1.1, (h - rest) / (hr_max - rest)))
        load += math.exp(5.991151 * (r - 0.5)) / (1 + math.exp(max(-50, min(50, (gate - r) / 0.015))))
    return load


def strain_from_load(load: float) -> float:
    return max(0.0, min(21.0, 3.756623 + 8.531223 * math.log1p(0.010644 * load)))


def day_strain(minute_hr: list[float], rest: float, hr_max: float, muscular_sessions: tuple = ()) -> float:
    """0-21. Per-minute mean strap HR of the whole cycle; rest is WHOOP's resting HR averaged over the last 28 nights.
    muscular_sessions holds the minutes of each lifting or skiing session, counted one by one. Duration stands in for the
    lifted weight, so a hard and an easy session of the same length score the same."""
    muscle = sum(max(0, m - MUSCLE_FREE_MIN) for m in muscular_sessions)
    return strain_from_load(cardio_load(minute_hr, rest, hr_max) + MUSCLE_LOAD_PER_MIN * muscle)


def activity_strain(second_hr: list[int], rest: float, hr_max: float, muscular: bool = False) -> float:
    """0-21 for one workout, from per-second strap HR."""
    muscle = max(0.0, 2.23425278 * len(second_hr) / 60 - 25.96184316) if muscular else 0.0
    return strain_from_load(cardio_load([h - 1.40912394 for h in second_hr], rest, hr_max, 0.31265) / 60 + muscle)


def zone_seconds(second_hr: list[int], rest: int = 58, hr_max: int = 189) -> list[int]:
    """Seconds in WHOOP zones 0-5 by heart-rate reserve, edges 40/60/70/80/90 %. Rest and maximum are personal; 58 is ZR-1's."""
    z = [0] * 6
    for h in second_hr:
        z[sum((h - rest) / (hr_max - rest) * 100 >= e for e in (40, 60, 70, 80, 90))] += 1
    return z


def recovery(earlier_hrv: list[float], hrv: float, sleep_perf: float, consistency: float) -> float:
    """0-100, from whoop-formulas: tonight's HRV against the medians and spread of the last 7 and 30 nights, plus the sleep score.
    Needs two earlier nights to run and is only tested from ten on. consistency 0 counts as 80."""
    past = [math.log(h) for h in earlier_hrv if h > 0][-30:]
    if hrv <= 0 or len(past) < 2:
        raise ValueError("needs a positive hrv and two earlier nights")
    week, month = math.log(hrv) - st.median(past[-7:]), math.log(hrv) - st.median(past)
    spread, q = max(st.stdev(past), 1e-3), (sleep_perf - 75) / 10
    z = (0.630701 + 2.959245 * week + 5.13287 * week ** 2 + 3.871758 * month ** 2 + 0.512569 * month / spread
         - 1.217057 * max(month - week, 0) - 0.62106 * math.log(spread / 0.15) + 0.196624 * q + 0.197666 * min(q + 1, 0)
         - 0.119744 * ((consistency or 80) - 60) / 20)
    return 100 / (1 + math.exp(-z))


def recovery_lead(history: list[tuple[float, float]], hrv: float, sleep_perf: float, rhr: float) -> float:
    """REC-L, kept as the record of what failed; use `recovery`. Refit and frozen 25 Nov: a logistic over HRV against a baseline that starts near a population value and shrinks
    to the own mean, sleep against its own running mean, and resting HR. The logistic flattens the top, where the earlier
    multiplicative form ran high as HRV rose. history = (hrv, sleep_performance) of every earlier night, calibrating nights
    included. rhr is on WHOOP's scale: the strap's resting HR reads about 4.6 bpm lower, so add 4.6. Personal: the HRV prior
    (103.26, weight 5.03) and the resting-HR reference of 60 folded into the intercept. Earlier nights without an HRV are left out."""
    if hrv <= 0:
        raise ValueError("hrv must be positive")
    history = [(h, s) for h, s in history if h > 0]
    n = len(history)
    base = math.exp((5.0265 * math.log(103.2555) + sum(math.log(h) for h, _ in history)) / (5.0265 + n))
    s_ref = sum(s for _, s in history) / n if n else sleep_perf
    z = 1.57883 + 2.45494 * math.log(hrv / base) + 0.20044 * (sleep_perf - s_ref) / 10 - 0.11481 * (rhr - 60)
    return 100 / (1 + math.exp(-z))


def _self_test(folder: str) -> None:
    sleeps = list(csv.DictReader(open(f"{folder}/sleeps.csv")))
    for r in sleeps[1:-1]:  # skip the profile-change row and the one high-stress night
        v = {k: float(r[k]) for k in ("baseline", "debt", "strain_need", "nap_need", "light", "deep", "rem", "consistency", "performance")}
        need = v["baseline"] + v["debt"] + v["strain_need"] + v["nap_need"]
        asleep = v["light"] + v["deep"] + v["rem"]
        assert abs(sleep_performance(asleep, need, v["consistency"]) - v["performance"]) <= 2, r["start_utc"]
        assert abs(baseline_ms(dt.datetime.fromisoformat(r["start_utc"])) - v["baseline"]) <= 3, r["start_utc"]
    print("all formulas within tolerance")


if __name__ == "__main__":
    _self_test(sys.argv[1])
