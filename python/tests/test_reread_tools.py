import argparse
import asyncio
import contextlib
import importlib.util
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

RE = os.path.join(os.path.dirname(__file__), "..", "..", "re")


try:
    import bleak  # noqa: F401
except ImportError:  # the strap is simulated here, so the Bluetooth stack is not needed
    sys.modules["bleak"] = types.SimpleNamespace(BleakClient=None, BleakScanner=None)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(RE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ExportDiff(unittest.TestCase):
    def test_separates_older_newer_removed_and_rescored_cycles(self):
        ed = _load("export_diff")
        old = {"2026-11-02": {"Day Strain": "12.2"}, "2026-11-04": {"Day Strain": "4.8"}, "2026-11-05": {"Day Strain": ""}}
        new = {"2026-11-01": {"Day Strain": "9.0"}, "2026-11-02": {"Day Strain": "12.2"},
               "2026-11-04": {"Day Strain": "9.6"}, "2026-11-06": {"Day Strain": "5.0"}}
        d = ed.diff(old, new)
        self.assertEqual(d["added_older"], ["2026-11-01"])
        self.assertEqual(d["added_newer"], ["2026-11-06"])
        self.assertEqual(d["removed"], ["2026-11-05"])
        self.assertEqual(d["changed"], {"2026-11-04": {"Day Strain": ("4.8", "9.6")}})


class BackfillRefusal(unittest.TestCase):
    def setUp(self):
        self.probe = _load("probe_read_pointer")

    def test_allows_an_older_page_the_ring_still_reaches(self):
        self.assertIsNone(self.probe.backfill_refusal(1000, 1100, 500, 100, 5000))

    def test_refuses_a_time_the_ring_no_longer_holds(self):
        self.assertIn("does not reach", self.probe.backfill_refusal(1000, 9000, 500, 100, 20000))

    def test_refuses_a_page_not_older_than_trim(self):
        self.assertIn("not older", self.probe.backfill_refusal(1000, 1100, 100, 100, 5000))

    def test_leftover_records_past_stop_do_not_count_as_reaching_it(self):
        self.assertEqual(self.probe.span_progress([900, 950], 500), (False, False, 0))
        self.assertEqual(self.probe.span_progress([900, 100, 200], 500), (True, False, 200))
        self.assertEqual(self.probe.span_progress([900, 100, 600], 500), (True, True, 600))

    def test_page_search_steps_over_pages_without_a_time(self):
        async def time_at(behind):
            return 0 if 4000 <= behind <= 4010 else 100000 - behind

        distance = asyncio.run(self.probe.find_distance(time_at, 100000 - 5000, 131072))
        self.assertLessEqual(abs(distance - 5000), 8)

    def test_page_search_gives_up_when_no_page_has_a_time(self):
        async def time_at(behind):
            return 0

        with self.assertRaises(RuntimeError):
            asyncio.run(self.probe.find_distance(time_at, 500, 131072))

    def test_refuses_a_future_start(self):
        self.assertIn("future", self.probe.backfill_refusal(6000, 6000, 500, 100, 5000))


PAGE_S, CAPACITY = 60, 131072
SPAN_START = 1_790_000_000 // PAGE_S * PAGE_S


class SimStrap:
    """One page holds a minute of records. Trim, serving and acknowledgements follow FINDINGS §17."""

    def __init__(self, write, trim, wrap=7, drop_after=None, ignore_restore=False):
        self.write, self.trim, self.wrap = write, trim, wrap
        self.now = SPAN_START + 100_000 * PAGE_S
        self.pointer, self.serving, self.acks, self.commands = trim, False, [], []
        self.repeat_old_end = False
        self.drop_after, self.ignore_restore = drop_after, ignore_restore

    def behind(self, page):
        return (self.write - page) % CAPACITY

    def page_time(self, page):
        return self.now - self.behind(page) * PAGE_S

    def at(self, unix):
        return (self.write - (self.now - unix) // PAGE_S) % CAPACITY

    def client(self, _bleak_client, _out):
        sim = self

        class Client:
            def __init__(self):
                self.records, self.meta, self.replies, self.end_token = [], [], [], b""

            async def data_range(self):
                raw = bytearray(84)
                struct.pack_into("<I", raw, 30, sim.wrap)
                struct.pack_into("<I", raw, 62, sim.page_time(sim.pointer))
                return {"wrap": sim.wrap, "pointer": sim.pointer, "pointer_time": "", "write": sim.write, "trim": sim.trim,
                        "capacity": CAPACITY, "behind": sim.behind(sim.trim), "hex": raw.hex()}

            def serve(self):
                if sim.behind(sim.trim) == 0:
                    return
                first = sim.page_time(sim.trim)
                self.records += [(18, first + i) for i in range(PAGE_S)]
                self.end_token = struct.pack("<II", (sim.trim + 1) % CAPACITY, sim.wrap)
                self.meta.append((2, None, None))

            async def send(self, command, args=b""):
                sim.commands.append(command)
                if command == 33:
                    sim.pointer = struct.unpack_from("<I", args)[0]
                elif command == 22:
                    sim.serving = True
                    self.serve()
                elif command == 20:
                    sim.serving = False
                elif command == 23 and sim.serving:
                    page = struct.unpack_from("<I", args, 1)[0]
                    sim.acks.append(page)
                    if sim.drop_after is not None and len(sim.acks) > sim.drop_after:
                        sim.drop_after = None
                        raise ConnectionError("link lost")
                    if sim.repeat_old_end:  # the strap repeats an unanswered HISTORY_END; the new records arrive before their own
                        sim.repeat_old_end = False
                        old, old_time = self.end_token, sim.page_time(sim.trim)
                        sim.trim = page
                        self.records += [(18, sim.page_time(page) + i) for i in range(PAGE_S)]
                        self.meta.append((2, None, None))
                        sim.old_end = (struct.unpack("<II", old)[0], old_time)
                        asyncio.get_running_loop().call_later(0.05, self.serve)
                        return
                    if not (sim.ignore_restore and len(sim.acks) > 2 and sim.behind(page) < sim.behind(sim.trim) - 1):
                        sim.trim = page
                    self.serve()

        return Client()


class Fetch(unittest.TestCase):
    def setUp(self):
        self.probe = _load("probe_read_pointer")
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.saved = os.path.join(self.dir.name, "trim_before.json")

    def fetch(self, sim, resume=False, restore="saved", pages=5):
        fmt = lambda t: self.probe.dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")
        args = argparse.Namespace(mode="fetch", out=self.dir.name, resume=resume, restore=restore,
                                  span=[fmt(SPAN_START), fmt(SPAN_START + pages * PAGE_S)])

        class Link:
            def __init__(self, *_a, **_k): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *_a): return False
            async def start_notify(self, *_a): pass

        async def found(*_a, **_k):
            return types.SimpleNamespace(name="simulated")

        real_sleep = asyncio.sleep
        out = io.StringIO()
        with mock.patch.multiple(self.probe, Strap=sim.client, BleakClient=Link, FETCH_IDLE_S=0.2,
                                 BleakScanner=types.SimpleNamespace(find_device_by_filter=found)), \
                mock.patch.object(asyncio, "sleep", lambda _s: real_sleep(0)), contextlib.redirect_stdout(out):
            code = asyncio.run(self.probe.run(args))
        return code, out.getvalue()

    def test_reads_the_span_and_puts_trim_back(self):
        sim = SimStrap(write=5000, trim=4990)
        code, log = self.fetch(sim)
        self.assertEqual((code, sim.trim), (0, 4990))
        self.assertIn("restored to 4990 7", log)
        self.assertFalse(os.path.exists(self.saved))

    def test_resume_before_the_seek_acknowledges_nothing(self):
        sim = SimStrap(write=5000, trim=4990)
        code, log = self.fetch(sim, resume=True, restore=None)
        self.assertEqual((code, sim.trim, sim.acks), (4, 4990, []))
        self.assertEqual(sim.commands[-2:], [22, 20])
        self.assertNotIn(33, sim.commands)
        self.assertIn("the seek has not happened", log)

    def test_resume_with_trim_at_the_write_head_acknowledges_nothing(self):
        sim = SimStrap(write=5000, trim=5000)
        self.assertEqual(self.fetch(sim, resume=True, restore=None)[0], 5)
        self.assertEqual(sim.acks, [])

    def test_a_repeated_old_history_end_is_never_acknowledged(self):
        sim = SimStrap(write=5000, trim=4990)
        sim.repeat_old_end = True
        code, _log = self.fetch(sim)
        self.assertEqual((code, sim.trim), (0, 4990))
        self.assertNotIn(sim.old_end[0], sim.acks)

    def test_an_unusable_restore_position_stops_before_history_is_touched(self):
        sim = SimStrap(write=5000, trim=4990)
        with self.assertRaises(ValueError):
            self.fetch(sim, restore="soved")
        with self.assertRaises(FileNotFoundError):
            self.fetch(sim, resume=True, restore="saved")
        self.assertEqual((sim.trim, set(sim.commands) & {22, 23}), (4990, set()))

    def test_resume_refuses_unread_records_from_before_the_span(self):
        sim = SimStrap(write=5000, trim=0)
        sim.trim = sim.at(SPAN_START - 3 * 3600)
        self.assertEqual(self.fetch(sim, resume=True, restore=None)[0], 4)
        self.assertEqual(sim.acks, [])

    def test_a_dropped_fetch_resumes_and_restores_the_first_trim(self):
        sim = SimStrap(write=5000, trim=4990, drop_after=3)
        with self.assertRaises(ConnectionError):
            self.fetch(sim)
        self.assertNotEqual(sim.trim, 4990)
        code, log = self.fetch(sim, resume=True)
        self.assertEqual((code, sim.trim), (0, 4990))
        self.assertIn("restored to 4990 7", log)

    def test_saved_trim_before_a_ring_wrap_gets_the_older_wrap_count(self):
        sim = SimStrap(write=5, trim=CAPACITY - 3)
        code, log = self.fetch(sim)
        self.assertEqual(code, 0)
        self.assertIn(f"restored to {CAPACITY - 3} 6", log)

    def test_a_second_span_keeps_the_trim_saved_by_the_first(self):
        sim = SimStrap(write=5000, trim=4990)
        self.assertEqual(self.fetch(sim, restore=None)[0], 0)
        self.assertNotEqual(sim.trim, 4990)
        self.assertEqual(self.fetch(sim)[0], 0)
        self.assertEqual(sim.trim, 4990)

    def test_an_older_saved_trim_is_replaced(self):
        with open(self.saved, "w") as fh:
            json.dump({"page": 100, "wrap": 7}, fh)
        sim = SimStrap(write=5000, trim=4990)
        self.assertEqual(self.fetch(sim)[0], 0)
        self.assertEqual(sim.trim, 4990)

    def test_a_saved_trim_from_an_earlier_ring_pass_is_replaced(self):
        with open(self.saved, "w") as fh:
            json.dump({"page": 4995, "wrap": 6}, fh)
        sim = SimStrap(write=5000, trim=4990)
        self.assertEqual(self.fetch(sim)[0], 0)
        self.assertEqual(sim.trim, 4990)

    def test_a_restore_that_did_not_take_is_reported(self):
        sim = SimStrap(write=5000, trim=4990, ignore_restore=True)
        code, log = self.fetch(sim)
        self.assertEqual(code, 6)
        self.assertNotIn("restored to", log)
        self.assertTrue(os.path.exists(self.saved))


class Refetch(unittest.TestCase):
    """The wrapper, with `open` replaced by a script that writes one canned log per launch."""

    def run_wrapper(self, logs, *restore, before=""):
        with tempfile.TemporaryDirectory() as tmp:
            stub, out = os.path.join(tmp, "bin"), os.path.join(tmp, "out")
            os.makedirs(stub)
            os.makedirs(out)
            with open(os.path.join(out, "run.log"), "w") as fh:
                fh.write(before)
            for i, text in enumerate(logs, 1):
                with open(os.path.join(tmp, f"log{i}"), "w") as fh:
                    fh.write(text + "\n")
            scripts = {"open": f"""#!/bin/sh
echo "$@" >> {tmp}/calls
n=$(wc -l < {tmp}/calls | tr -d ' ')
[ -f {tmp}/log$n ] || n={len(logs)}
cat {tmp}/log$n >> {out}/run.log
""", "sleep": "#!/bin/sh\n"}
            for name, body in scripts.items():
                path = os.path.join(stub, name)
                with open(path, "w") as fh:
                    fh.write(body)
                os.chmod(path, 0o755)
            done = subprocess.run(["sh", os.path.join(RE, "refetch.sh"), "a.app", "sp", out, "2026-01-01 00:00",
                                   "2026-01-02 00:00", *restore], capture_output=True, text=True,
                                  env={**os.environ, "PATH": stub + os.pathsep + os.environ["PATH"]})
            with open(os.path.join(tmp, "calls")) as fh:
                return done.returncode, fh.read().splitlines()

    def test_resumes_only_after_the_seek(self):
        code, calls = self.run_wrapper(["strap not found", "seek sent", "reached stop\nrestored to 5 1"])
        self.assertEqual(code, 0)
        self.assertEqual(["--resume" in c for c in calls], [False, False, True])
        self.assertTrue(all("--restore saved" in c for c in calls))

    def test_an_old_log_does_not_count_as_success(self):
        code, calls = self.run_wrapper(["strap not found"], before="seek sent\nreached stop\nrestored to 5 1\n")
        self.assertEqual((code, len(calls)), (1, 40))
        self.assertFalse(any("--resume" in c for c in calls))

    def test_stops_when_trim_was_not_restored(self):
        code, calls = self.run_wrapper(["seek sent\nreached stop\ntrim not restored; put it back"])
        self.assertEqual((code, len(calls)), (1, 1))

    def test_none_leaves_trim_and_ends_at_stop(self):
        code, calls = self.run_wrapper(["seek sent\nreached stop"], "none")
        self.assertEqual((code, len(calls)), (0, 1))
        self.assertNotIn("--restore", calls[0])


class HrrZones(unittest.TestCase):
    def test_counts_seconds_in_each_zone_from_heart_rate_reserve(self):
        try:
            hz = _load("hrr_zones")
        except ImportError:
            self.skipTest("needs numpy")
        # With rest 50 and maximum 150 the edges are 90, 110, 120, 130 and 140 bpm.
        self.assertEqual(hz.zone_seconds([89, 90, 109, 110, 120, 130, 140, 150], 50, 150), [1, 2, 1, 1, 1, 2])
        self.assertEqual(hz.zone_error([89, 90], [1, 1, 0, 0, 0, 0], 50, 150), 0)


if __name__ == "__main__":
    unittest.main()
