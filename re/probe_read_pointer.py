"""Probe SET_READ_POINTER(33) on your own WHOOP 5.0 / MG: can the strap re-serve history it already trimmed?

Not used by the official app. Never sends FORCE_TRIM(25). Only drain, fetch, rewind and midstream acknowledge history;
fetch and midstream --ack-older move trim backwards (FINDINGS §17), which makes the strap serve that history again. Every received frame goes to
<out>/frames.jsonl. Quit NOOP and the WHOOP app first: the strap serves one central at a time.

  range          read write/trim/capacity only
  probe TARGET   try each payload, read back with GET_DATA_RANGE; stops as soon as the range changes
  fetch          re-read --span with an older acknowledgement during a burst, then optionally --restore trim; the trim it
                 found is stored in <out>/trim_before.json before it moves
                 (--resume continues a dropped multi-day fetch from the current trim; re-launch until it reaches stop)
  backfill       send older nights to the official app: find the page of --start and report; with --apply move trim
                 back to it and stop, so the app's next sync serves everything from there. --undo PAGE:WRAP puts trim back
  drain          a normal sync with acknowledgements, up to --seconds
  midstream PAGE move the pointer while history is being served, no acknowledgement
  rewind STEP    IRREVERSIBLE RISK: acknowledge a page STEP behind trim, read back, then peek
  times --pages  move the pointer to each page and read the time stored there; no history is requested
  peek [TARGET]  request history without acknowledging, optionally after one payload (--payload N), and report the
                 record times and metadata cursors, then abort the transfer

Usage: .venv/bin/python wearable5.0/re/probe_read_pointer.py range --out whoop5-data/own_strap/probe
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import struct
import sys
import time

from bleak import BleakClient, BleakScanner

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python"))
from whoop5.decode import decode_frame  # noqa: E402
from whoop5.framing import Reassembler, build_command  # noqa: E402

SERVICE = "fd4b0001-cce1-4033-93ce-002d5875f58a"
TO_STRAP = "fd4b0002-cce1-4033-93ce-002d5875f58a"
NOTIFY = ["fd4b0003-cce1-4033-93ce-002d5875f58a", "fd4b0004-cce1-4033-93ce-002d5875f58a",
          "fd4b0005-cce1-4033-93ce-002d5875f58a"]
MAX_PAGE_TIME_ERROR_S = 3600
FETCH_IDLE_S = 25
TIME_SEARCH_PAGES, TIME_SEARCH_STEP = 2048, 32  # pages without a time can run for hundreds of pages
CLIENT_HELLO, SEND_HISTORY, HISTORY_RESULT, ABORT_HISTORY, SET_READ_POINTER, GET_DATA_RANGE = 145, 22, 23, 20, 33, 34


def payloads(target: int) -> list[tuple[str, bytes]]:
    # Little-endian only: a byte-swapped or unknown-mode guess could point the strap anywhere.
    u32 = struct.pack("<I", target)
    return [("u32", u32), ("01+u32", b"\x01" + u32), ("u32+u32", u32 + bytes(4)), ("01+u32+u32", b"\x01" + u32 + bytes(4))]


class Strap:
    def __init__(self, client: BleakClient, out: str):
        self.c, self.seq, self.replies, self.records, self.meta = client, 0, [], [], []
        self.log = open(os.path.join(out, "frames.jsonl"), "a")
        self.streams = {u: Reassembler() for u in NOTIFY}

    def on_notify(self, uuid: str, data: bytearray) -> None:
        for f in self.streams[uuid].feed(bytes(data)):
            self.log.write(json.dumps({"hex": f.hex(), "t": time.time()}) + "\n")
            self.log.flush()
            d = decode_frame(f)
            if d.get("packet") == "COMMAND_RESPONSE" or f[8] == 36:
                self.replies.append(f)
            elif d.get("layout") is not None and d.get("unix_s"):
                self.records.append((d["layout"], d["unix_s"]))
            if d.get("packet") == "METADATA":
                self.meta.append((d.get("meta_type"), d.get("trim_cursor"), d.get("unix_s")))
                if d.get("meta_type") == 2:
                    self.end_token = f[21:29]

    async def send(self, command: int, args: bytes = b"") -> None:
        self.seq = (self.seq + 1) & 0xFF
        await self.c.write_gatt_char(TO_STRAP, build_command(command, args, sequence=self.seq), response=True)

    async def reply(self, command: int, seconds: float = 3.0, min_len: int = 0) -> bytes | None:
        """The newest reply to `command` after clearing older ones; None on timeout."""
        end = time.time() + seconds
        while time.time() < end:
            for f in reversed(self.replies):
                if f[10] == command and len(f) >= min_len:
                    return f
            await asyncio.sleep(0.05)
        return None

    async def data_range(self) -> dict | None:
        self.replies.clear()
        await self.send(GET_DATA_RANGE, b"\x00")
        f = await self.reply(GET_DATA_RANGE, min_len=78)
        if not f:
            return None
        w, u, cap = (struct.unpack_from("<I", f, 13 + o)[0] for o in (9, 13, 21))
        pointer, at_pointer = struct.unpack_from("<I", f, 18)[0], struct.unpack_from("<I", f, 62)[0]
        wrap = struct.unpack_from("<I", f, 30)[0]
        return {"wrap": wrap, "pointer": pointer, "pointer_time": dt.datetime.fromtimestamp(at_pointer).strftime("%m-%d %H:%M:%S"),
                "write": w, "trim": u, "capacity": cap, "behind": (w - u) % cap if cap else None, "hex": f.hex()}


def page_wrap(behind: int, r: dict) -> tuple[int, int]:
    """Page and wrap count `behind` pages before the write head; pages above it are from the previous ring pass."""
    wrap = struct.unpack_from("<I", bytes.fromhex(r["hex"]), 30)[0]
    page = r["write"] - behind
    return (page, wrap) if page >= 0 else (page + r["capacity"], wrap - 1)


async def time_of(s: "Strap", page: int, wrap: int) -> int:
    await s.send(SET_READ_POINTER, struct.pack("<II", page, wrap))
    await asyncio.sleep(0.15)
    r = await s.data_range()
    return struct.unpack_from("<I", bytes.fromhex(r["hex"]), 62)[0]


async def valid_time(time_at, behind: int) -> tuple[int, int] | None:
    """The nearest page with a stored time; some pages hold 0 or the all-ones sentinel."""
    for off in range(0, TIME_SEARCH_PAGES + 1, TIME_SEARCH_STEP):
        for candidate in {behind + off, max(behind - off, 0)}:  # past the write head lie the oldest pages
            t = await time_at(candidate)
            if t not in (0, 0xFFFFFFFF):
                return candidate, t
    return None


async def find_distance(time_at, when: float, capacity: int) -> int:
    """Binary search by distance behind the write head: stored times grow towards the head."""
    lo, hi = 1, capacity - 200
    while hi - lo > 8:
        found = await valid_time(time_at, (lo + hi) // 2)
        if found is None:
            raise RuntimeError("no page with a stored time near the search point")
        if found[1] > when:
            lo = max(lo, found[0])
        else:
            hi = min(hi, found[0])
    found = await valid_time(time_at, hi)
    if found is None:
        raise RuntimeError("no page with a stored time near the result")
    return found[0]


async def find_page(s: "Strap", when: float, r: dict) -> tuple[int, int]:
    async def time_at(behind: int) -> int:
        return await time_of(s, *page_wrap(behind, r))
    return page_wrap(await find_distance(time_at, when, r["capacity"]), r)


def span_progress(times: list[int], stop: float) -> tuple[bool, bool, int]:
    """Started, reached stop, newest time. Records newer than stop that arrive first are left over from before the seek."""
    start = next((i for i, t in enumerate(times) if t <= stop), None)
    if start is None:
        return False, False, 0
    newest = max(times[start:])
    return True, newest >= stop, newest


def backfill_refusal(start: float, found: int, page_behind: int, trim_behind: int, now: float) -> str | None:
    """Why trim must not move to this page, or None. The strap only moves trim on our word, so check before asking."""
    if start >= now:
        return "start is in the future"
    if abs(found - start) > MAX_PAGE_TIME_ERROR_S:
        return "the ring does not reach that time, or the page time is off by over an hour"
    if page_behind <= trim_behind:
        return "that page is not older than the current trim"
    return None


def resume_refusal(served: list[int], start: float, stop: float) -> str | None:
    """Why a fetch must not continue from the current trim, or None, from the record times of its first chunk. Outside the span,
    every acknowledgement moves trim past records the official app has not read yet."""
    if min(served) > stop:
        return "trim is past the span; the seek has not happened"
    if min(served) < start - MAX_PAGE_TIME_ERROR_S:
        return "trim is before the span"
    return None


def position(text: str, out: str) -> tuple[int, int]:
    """PAGE:WRAP, or `saved` for the trim that `fetch` stored before it moved it."""
    if text == "saved":
        with open(os.path.join(out, "trim_before.json")) as fh:
            saved = json.load(fh)
        return saved["page"], saved["wrap"]
    page, wrap = text.split(":")
    return int(page), int(wrap)


def save_trim(r: dict, out: str) -> None:
    """Store the current trim, unless an earlier fetch into this folder already stored a newer one it still has to restore."""
    path = os.path.join(out, "trim_before.json")
    page, wrap = page_wrap(r["behind"], r)
    if os.path.exists(path):
        with open(path) as fh:
            saved = json.load(fh)
        if (saved["wrap"], saved["page"]) >= (wrap, page):
            return
    with open(path, "w") as fh:
        json.dump({"page": page, "wrap": wrap}, fh)


async def first_chunk(s: "Strap") -> bool:
    s.meta.clear()
    await s.send(SEND_HISTORY, b"\x00")
    end = time.time() + 15
    while time.time() < end and not any(m[0] == 2 for m in s.meta):
        await asyncio.sleep(0.05)
    return any(m[0] == 2 for m in s.meta)


async def move_trim(s: "Strap", page: int, wrap: int) -> dict | None:
    """An acknowledgement during a burst sets trim (FINDINGS §17); the app continues from there on its next sync."""
    if not await first_chunk(s):
        print("no first chunk; trim not moved")
        return None
    await s.send(HISTORY_RESULT, b"\x01" + struct.pack("<II", page, wrap))
    await asyncio.sleep(1)
    await s.send(ABORT_HISTORY, b"\x00")
    await asyncio.sleep(1)
    return await s.data_range()


async def run(args) -> int:
    os.makedirs(args.out, exist_ok=True)
    print("scanning ...", flush=True)
    dev = await BleakScanner.find_device_by_filter(lambda d, a: SERVICE in (a.service_uuids or []), timeout=20)
    if dev is None:
        print("strap not found: it is probably connected to the phone (quit the WHOOP app, Bluetooth off).")
        return 2
    print("found", dev.name, flush=True)
    async with BleakClient(dev, timeout=30) as c:
        s = Strap(c, args.out)
        for u in NOTIFY:
            await c.start_notify(u, lambda ch, d, u=u: s.on_notify(u, d))
        await s.send(CLIENT_HELLO, b"\x01")
        await asyncio.sleep(1)
        before = await s.data_range()
        print("range:", {k: v for k, v in (before or {}).items() if k != "hex"}, flush=True)
        if not before:
            return 3
        if args.mode == "fetch":
            # Re-read one time span: an older acknowledgement during a burst moves trim back; afterwards trim is
            # left where the span ended, or at --restore PAGE:WRAP.
            parse = lambda v: dt.datetime.strptime(v, "%Y-%m-%d %H:%M").timestamp()
            start, stop = parse(args.span[0]), parse(args.span[1])
            if args.restore and (args.resume or args.restore != "saved"):
                position(args.restore, args.out)  # a typing error or a missing file must show before trim moves
            if not await first_chunk(s):
                print("no first chunk")
                return 5
            stale = None
            if args.resume:
                # Serving follows trim, and nothing is acknowledged yet, so the first chunk shows where trim is without moving it.
                served = [t for _, t in s.records]
                refusal = resume_refusal(served, start, stop) if served else None
                if refusal or not served:
                    await s.send(ABORT_HISTORY, b"\x00")
                    print(f"refused, trim not moved: {refusal}" if refusal else "first chunk without records", flush=True)
                    return 4 if refusal else 5
                print(f"resuming from trim {before['trim']}", flush=True)
            else:
                stale = s.end_token  # the strap repeats this HISTORY_END until it takes the seek
                page, wrap = await find_page(s, start, before)
                print(f"start page {page} wrap {wrap} at", dt.datetime.fromtimestamp(await time_of(s, page, wrap)),
                      flush=True)
                save_trim(before, args.out)
                s.records.clear()
                s.meta.clear()
                await s.send(HISTORY_RESULT, b"\x01" + struct.pack("<II", page, wrap))
                print("seek sent", flush=True)
            acked, last, t0, reached = 0, time.time(), time.time(), False
            while time.time() - last < FETCH_IDLE_S:
                ends = [m for m in s.meta if m[0] == 2]
                started, reached_stop, newest = span_progress([t for _, t in s.records], stop)
                if len(ends) > acked:
                    acked = len(ends)
                    if s.end_token == stale:
                        continue
                    stale = None
                    last = time.time()
                    if acked % 20 == 0:
                        rate = (newest - start) / max(1, time.time() - t0)
                        print(f"chunk {acked} at {dt.datetime.fromtimestamp(newest)}, {rate:.1f}x realtime", flush=True)
                    if reached_stop:
                        reached = True
                        break
                    # Acknowledging a leftover chunk would move trim forward again, past the span.
                    if started:
                        await s.send(HISTORY_RESULT, b"\x01" + s.end_token)
                await asyncio.sleep(0.02)
            times = [t for _, t in s.records]
            print(f"chunks {acked}, records {len(times)}, {dt.datetime.fromtimestamp(min(times))} .. "
                  f"{dt.datetime.fromtimestamp(max(times))}" if times else "no records", flush=True)
            if reached:
                print("reached stop", flush=True)
            target = position(args.restore, args.out) if reached and args.restore else None
            if target:
                await s.send(HISTORY_RESULT, b"\x01" + struct.pack("<II", *target))
                await asyncio.sleep(1)
            await s.send(ABORT_HISTORY, b"\x00")
            await asyncio.sleep(1)
            r = await s.data_range()
            print("end:", {k: v for k, v in (r or {}).items() if k != "hex"}, flush=True)
            if target:
                if not r or r["trim"] != target[0]:
                    print(f"trim not restored; put it back with: backfill --undo {target[0]}:{target[1]}", flush=True)
                    return 6
                print("restored to", *target, flush=True)
                if args.restore == "saved":
                    os.remove(os.path.join(args.out, "trim_before.json"))
            return 0 if reached else 7
        elif args.mode == "backfill":
            state = os.path.join(args.out, "backfill_state.jsonl")
            shown = {k: v for k, v in before.items() if k != "hex"}
            if args.undo:
                page, wrap = position(args.undo, args.out)
                after = await move_trim(s, page, wrap)
                print("undo end:", {k: v for k, v in (after or {}).items() if k != "hex"}, flush=True)
                return 0 if after and after["trim"] == page else 6
            start = dt.datetime.strptime(args.start, "%Y-%m-%d %H:%M").timestamp()
            page, wrap = await find_page(s, start, before)
            found = await time_of(s, page, wrap)
            page_behind = (before["write"] - page) % before["capacity"]
            print(f"start page {page} wrap {wrap} at {dt.datetime.fromtimestamp(found)}; "
                  f"{page_behind} pages behind the head, trim is {before['behind']} behind", flush=True)
            print(f"the app would receive about {page_behind / 245:.0f} hours of history again", flush=True)
            refusal = backfill_refusal(start, found, page_behind, before["behind"], time.time())
            if refusal:
                print("refused, trim not moved:", refusal)
                return 4
            if not args.apply:
                print("plan only: trim not moved. To undo after --apply: "
                      "--undo {}:{}".format(*page_wrap(before["behind"], before)), flush=True)
                return 0
            with open(state, "a") as log:
                log.write(json.dumps({"t": time.time(), "before": shown, "page": page, "wrap": wrap, "start": args.start}) + "\n")
            after = await move_trim(s, page, wrap)
            print("end:", {k: v for k, v in (after or {}).items() if k != "hex"}, flush=True)
            if not after or after["trim"] != page:
                print("trim did not reach the page; check before connecting the app")
                return 6
            print("trim moved. To undo before the app syncs: --undo {}:{}".format(*page_wrap(before["behind"], before)), flush=True)
        elif args.mode == "drain":
            # A normal sync: every HISTORY_END is logged to frames.jsonl (flushed) before its acknowledgement.
            s.meta.clear()
            s.records.clear()
            await s.send(SEND_HISTORY, b"\x00")
            acked, last, end = 0, time.time(), time.time() + args.seconds
            while time.time() < end and time.time() - last < 15:
                ends = [m for m in s.meta if m[0] == 2]
                if len(ends) > acked:
                    acked = len(ends)
                    last = time.time()
                    await s.send(HISTORY_RESULT, b"\x01" + s.end_token)
                if any(m[0] == 3 for m in s.meta):
                    break
                await asyncio.sleep(0.05)
            await asyncio.sleep(1)
            r = await s.data_range()
            print(f"chunks {acked}, records {len(s.records)}, end:", {k: v for k, v in (r or {}).items() if k != "hex"}, flush=True)
        elif args.mode == "midstream":
            s.records.clear()
            s.meta.clear()
            await s.send(SEND_HISTORY, b"\x00")
            end = time.time() + 10
            while time.time() < end and not any(m == 2 for m, _, _ in s.meta):
                await asyncio.sleep(0.05)
            fmt = lambda t: dt.datetime.fromtimestamp(t).strftime("%m-%d %H:%M:%S")
            first = len(s.records)
            print(f"first chunk: {first} records, meta {s.meta[:2]}", flush=True)
            if args.ack_older:
                wrap = struct.unpack_from("<I", s.end_token, 4)[0]
                print(f"in-burst ack to page {args.target} wrap {wrap}", flush=True)
                await s.send(HISTORY_RESULT, b"\x01" + struct.pack("<II", args.target, wrap))
                await asyncio.sleep(1)
                r = await s.data_range()
                print("right after:", {k: v for k, v in (r or {}).items() if k != "hex"}, flush=True)
            else:
                await s.send(SET_READ_POINTER, struct.pack("<I", args.target))
            if args.ack_current:
                await asyncio.sleep(0.3)
                print("ack token", s.end_token.hex(), flush=True)
                await s.send(HISTORY_RESULT, b"\x01" + s.end_token)
            await asyncio.sleep(args.seconds)
            later = [t for _, t in s.records[first:]]
            print(f"after 33 to page {args.target}: {len(later)} records"
                  + (f", {fmt(min(later))} .. {fmt(max(later))}" if later else ""), flush=True)
            print("metadata:", sorted({(m, u) for m, u, _ in s.meta}, key=str), flush=True)
            await s.send(ABORT_HISTORY, b"\x00")
            await asyncio.sleep(1)
            r = await s.data_range()
            print("end:", {k: v for k, v in (r or {}).items() if k != "hex"}, flush=True)
        elif args.mode == "rewind":
            if not 0 < args.target <= 1000 or args.target >= before["trim"]:
                print("rewind step must be 1-1000 pages and stay above 0; nothing sent")
                return 4
            page, wrap = before["trim"] - args.target, struct.unpack_from("<I", bytes.fromhex(before["hex"]), 30)[0]
            s.replies.clear()
            await s.send(HISTORY_RESULT, b"\x01" + struct.pack("<II", page, wrap))
            resp = await s.reply(HISTORY_RESULT, seconds=3)
            print(f"23 to page {page} wrap {wrap}: reply={resp.hex() if resp else None}", flush=True)
            after = await s.data_range()
            print("after:", {k: v for k, v in (after or {}).items() if k != "hex"}, flush=True)
            s.records.clear()
            s.meta.clear()
            await s.send(SEND_HISTORY, b"\x00")
            await asyncio.sleep(args.seconds)
            await s.send(ABORT_HISTORY, b"\x00")
            await asyncio.sleep(1)
            times = [t for _, t in s.records]
            fmt = lambda t: dt.datetime.fromtimestamp(t).strftime("%m-%d %H:%M:%S")
            print(f"records {len(times)}" + (f", {fmt(min(times))} .. {fmt(max(times))}" if times else ""), flush=True)
            print("metadata (type, trim, time):", [(m, u, fmt(t) if t else None) for m, u, t in s.meta[:6]], flush=True)
            end = await s.data_range()
            print("end:", {k: v for k, v in (end or {}).items() if k != "hex"}, flush=True)
        elif args.mode == "times":
            for target in args.pages:
                await s.send(SET_READ_POINTER, struct.pack("<I", target))
                await asyncio.sleep(0.3)
                r = await s.data_range()
                print(f"page {target}: pointer {r['pointer']} time {r['pointer_time']}", flush=True)
        elif args.mode == "probe":
            oldest = max(0, before["write"] - before["capacity"])
            if not oldest <= args.target < before["trim"]:
                print("target is not behind trim; nothing sent")
                return 4
            for label, pl in payloads(args.target):
                s.replies.clear()
                await s.send(SET_READ_POINTER, pl)
                resp = await s.reply(SET_READ_POINTER, seconds=2)
                after = await s.data_range()
                print(f"33 {label:12s} {pl.hex():20s} reply={resp.hex() if resp else None} -> "
                      f"{ {k: v for k, v in (after or {}).items() if k != 'hex'} }", flush=True)
                if not after or after["trim"] != before["trim"] or after["write"] != before["write"]:
                    print("range changed: stopping")
                    return 0
            print("no payload moved trim")
        elif args.mode == "peek":
            if args.target is not None:
                label, pl = payloads(args.target)[args.payload]
                if args.wrap is not None:
                    label, pl = f"page+wrap {args.wrap}", struct.pack("<II", args.target, args.wrap)
                await s.send(SET_READ_POINTER, pl)
                print(f"33 {label} {pl.hex()} reply={(await s.reply(SET_READ_POINTER, seconds=2) or b'').hex()}", flush=True)
            s.records.clear()
            s.meta.clear()
            moved = await s.data_range()
            print("before history:", {k: v for k, v in (moved or {}).items() if k != "hex"}, flush=True)
            await s.send(SEND_HISTORY, bytes([args.history_arg]))
            await asyncio.sleep(args.seconds)
            await s.send(ABORT_HISTORY, b"\x00")
            await asyncio.sleep(1)
            times = [t for _, t in s.records]
            fmt = lambda t: dt.datetime.fromtimestamp(t).strftime("%m-%d %H:%M:%S")
            print(f"records {len(times)}" + (f", {fmt(min(times))} .. {fmt(max(times))}" if times else ""), flush=True)
            print("metadata (type, trim, time):", [(m, u, fmt(t) if t else None) for m, u, t in s.meta[:8]], flush=True)
            after = await s.data_range()
            print("range after:", {k: v for k, v in (after or {}).items() if k != "hex"}, flush=True)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["range", "probe", "peek", "times", "rewind", "midstream", "drain", "fetch", "backfill"])
    ap.add_argument("target", nargs="?", type=int)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pages", type=int, nargs="*", default=[])
    ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--payload", type=int, default=0)
    ap.add_argument("--history-arg", type=int, default=0)
    ap.add_argument("--ack-current", action="store_true")
    ap.add_argument("--wrap", type=int)
    ap.add_argument("--span", nargs=2, help='"YYYY-MM-DD HH:MM" start and stop, local time')
    ap.add_argument("--restore", help="PAGE:WRAP to leave trim at after a fetch, or `saved` for where it was before")
    ap.add_argument("--resume", action="store_true", help="continue a dropped fetch from the current trim, no seek; refused when trim is outside --span")
    ap.add_argument("--ack-older", action="store_true")
    ap.add_argument("--start", help='backfill: "YYYY-MM-DD HH:MM", local time')
    ap.add_argument("--apply", action="store_true", help="backfill: really move trim; without it this only reports")
    ap.add_argument("--undo", help="backfill: PAGE:WRAP, or `saved`, to put trim back to")
    a = ap.parse_args()
    if a.mode == "probe" and a.target is None:
        ap.error("probe needs TARGET")
    if a.mode == "backfill" and not (a.start or a.undo):
        ap.error("backfill needs --start or --undo")
    sys.exit(asyncio.run(run(a)))
