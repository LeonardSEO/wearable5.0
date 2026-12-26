"""Runs the LOOPØ simulator (its real firmware core, made-up signals) through our metrics and score formulas.

It shows that the two fit together, not that any value is right on a wrist: no LOOPØ band exists yet.

Usage: git clone https://github.com/Het-Bhavsar/loop0 && make -C loop0/firmware/tests sim
       python3 re/loop0_check.py loop0 [--fixture python/tests/loop0_sim.json]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "python")]
from score_formulas import day_strain, sleep_performance  # noqa: E402
from whoop5 import loop0 as adapter  # noqa: E402
from whoop5.experimental import skin_temp_baseline, sleep_periods  # noqa: E402

LIGHT_S = 75  # band seconds of raw light to wait for


async def read_band(checkout: str):
    from loop0 import Band, SimTransport
    async with Band(SimTransport(os.path.join(checkout, "firmware/tests/band_sim"), speed=20)) as band:
        info = await band.info()
        adapter.check_protocol(info)
        log = await band.sync()
        while True:
            pages = [p async for p in band.raw_sync()]
            if sum(len(p.ppg) for p in pages) >= LIGHT_S * adapter.LIGHT_HZ:
                return info, log, pages
            await asyncio.sleep(0.5)


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("checkout")
    a.add_argument("--fixture", help="also write what the unit test reads")
    a = a.parse_args()
    sys.path.insert(0, os.path.join(a.checkout, "sdk/python"))
    from loop0.scores import night
    info, log, pages = asyncio.run(read_band(a.checkout))

    rows = adapter.minutes(log)
    records = adapter.as_r18(rows)
    (sleep,), theirs = sleep_periods(records, flag_delay_s=0), night(log)
    asleep_min, hrv = sleep["asleep_s"] / 60, adapter.nightly_hrv(rows, sleep)
    print(f"LOOPØ protocol {info.protocol}, {len(log)} minutes, simulated: {all(r['simulated'] for r in rows)}")
    print(f"asleep       {asleep_min:.0f} min (LOOPØ's own code: {theirs['asleep_min']})")
    print(f"nightly HRV  {hrv:.0f} ms ({theirs['hrv_ms']})")
    print(f"skin         {skin_temp_baseline(records, [sleep])[0]['mean_c']:.2f} C")
    pulse = [w["heart_rate_bpm"] for w in adapter.pulse_from_light(pages)]
    print(f"raw light    {', '.join(f'{b:.1f}' if b else 'none' for b in pulse)} bpm (simulated 62)")
    assert abs(asleep_min - theirs["asleep_min"]) <= 1 and abs(hrv - theirs["hrv_ms"]) <= 1
    assert pulse and all(b and abs(b - 62) < 2 for b in pulse)
    hr = adapter.minute_means(rows)
    print(f"scores run   day strain {day_strain(hr, 52, 190):.1f}, sleep performance "
          f"{sleep_performance(sleep['asleep_s'] * 1000, 8 * 3600_000, 80):.0f} (example rest, maximum, need and consistency)")
    if a.fixture:
        with open(a.fixture, "w") as f:
            json.dump({"source": "LOOPØ band_sim, made-up signals", "log": log[:660],
                       "ppg": [s for p in pages for s in p.ppg][:LIGHT_S * adapter.LIGHT_HZ]}, f, separators=(",", ":"))


if __name__ == "__main__":
    main()
