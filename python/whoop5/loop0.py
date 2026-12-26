"""LOOPØ band (github.com/Het-Bhavsar/loop0) into the inputs of `whoop5.experimental` (**experimental**).

No LOOPØ band has been built: this is tested on its simulator only. Connecting and decoding stay in LOOPØ's own SDK. These
functions read its Info, LogRecord and RawPage objects by attribute.
"""
from __future__ import annotations

import math
from statistics import median, pstdev

from .experimental import _autocorr_bpm, bandpass

PROTOCOL = 5
CHARGING, SIMULATED, SENSOR_FAULT, ASLEEP = 1, 8, 16, 64
CLOCK_SET = 1_600_000_000  # after a restart the band counts from 0 until the phone sends the time
ASLEEP_DELAY_S = 300       # the band flags sleep after 5 still minutes; those minutes were sleep too
LIGHT_HZ = 25


def check_protocol(info) -> None:
    """Raises ValueError on any other version: the format is a preview, so a new one needs a look first."""
    if info.protocol != PROTOCOL:
        raise ValueError(f"LOOPØ protocol {info.protocol}, this adapter knows {PROTOCOL}")


def minutes(log) -> list[dict]:
    """The usable minutes of the log, oldest first. A value the band did not measure is None.

    Left out: minutes before the clock was set, and minutes whose time stands still. Firmware 0.6 keeps logging the last pulse
    with its old time when the light sensor stops. heart_rate is the reading at the end of the minute, not its mean.
    """
    rows, last = [], CLOCK_SET
    for r in sorted(log, key=lambda r: r.index):
        if r.time <= last:
            continue
        last = r.time
        off = r.flags & (CHARGING | SENSOR_FAULT)
        rows.append({"unix_s": r.time,
                     "heart_rate": r.hr_x10 / 10 if r.hr_x10 and not off else None,
                     "rmssd_ms": r.rmssd_ms if r.rmssd_ms and not off else None,
                     "skin_temp_c": r.temp_c100 / 100 if r.temp_c100 and not r.flags & CHARGING else None,
                     "asleep": bool(r.flags & ASLEEP), "simulated": bool(r.flags & SIMULATED)})
    wake = math.inf
    for row in reversed(rows):
        if row["asleep"]:
            wake = row["unix_s"]
        elif wake - row["unix_s"] <= ASLEEP_DELAY_S:
            row["asleep"] = True
    return rows


def as_r18(rows: list[dict]) -> list[dict]:
    """`minutes()` as one R18-shaped record per second, for `sleep_periods` and `skin_temp_baseline`, which count seconds.

    Pass flag_delay_s=0 to `sleep_periods`: `minutes()` already corrected the band's own delay."""
    return [{"layout": 18, "unix_s": t, "band_state": "SLEEP" if r["asleep"] else "WAKE", "heart_rate": r["heart_rate"],
             "skin_temp_c": r["skin_temp_c"]} for r in rows for t in range(r["unix_s"] - 59, r["unix_s"] + 1)]


def nightly_hrv(rows: list[dict], period: dict) -> float | None:
    """Median of the band's RMSSD minutes in one `sleep_periods` period, in ms."""
    v = [r["rmssd_ms"] for r in rows if r["rmssd_ms"] and period["onset_unix"] <= r["unix_s"] <= period["offset_unix"]]
    return median(v) if v else None


def minute_means(rows: list[dict]) -> list[float]:
    """Heart rate per minute for `day_strain`, which wants means: the average of the readings at both ends of each minute.

    The single readings vary more than minute means, and strain weighs the high ones more, so it would come out too high.
    """
    return [(a["heart_rate"] + b["heart_rate"]) / 2 for a, b in zip(rows, rows[1:])
            if a["heart_rate"] and b["heart_rate"] and b["unix_s"] - a["unix_s"] <= 90]


def pulse_from_light(pages, window_s: int = 30, min_periodicity: float = 0.3, max_motion_g: float = 0.03) -> list[dict]:
    """Heart rate per window of raw 25 Hz light, by the method of `hr_from_r26` without its motion filter.

    On WHOOP data a moving wrist gave wrong rates (FINDINGS §16), and LOOPØ has no acceptance flag like WHOOP's R26. So
    heart_rate_bpm is None when motion_g (spread of the acceleration, in g) is unknown or above `max_motion_g`, and below
    `min_periodicity`.
    """
    light = sorted({t: v for p in pages for t, v in p.ppg if t > CLOCK_SET}.items())
    motion = sorted((t, math.sqrt(x * x + y * y + z * z)) for p in pages for t, x, y, z in p.acc)
    n, i, m, out = window_s * LIGHT_HZ, 0, 0, []
    while i + n <= len(light):
        gap = next((k for k in range(i + n - 1, i, -1) if light[k][0] - light[k - 1][0] > 1.5 / LIGHT_HZ), None)
        if gap:
            i = gap
            continue
        start, end = light[i][0], light[i + n - 1][0]
        x = [v for _, v in light[i:i + n]]
        mid = median(x)
        bpm, periodicity = _autocorr_bpm(bandpass([v - mid for v in x], LIGHT_HZ, 0.6, 3.3), LIGHT_HZ)
        while m < len(motion) and motion[m][0] < start:
            m += 1
        g = []
        while m < len(motion) and motion[m][0] <= end:
            g.append(motion[m][1])
            m += 1
        motion_g = pstdev(g) if g else None
        still = motion_g is not None and motion_g <= max_motion_g
        out.append({"start_unix": start, "end_unix": end, "periodicity": periodicity, "motion_g": motion_g,
                    "heart_rate_bpm": bpm if still and periodicity >= min_periodicity else None})
        i += n
    return out
