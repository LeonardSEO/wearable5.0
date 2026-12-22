"""The donation tool keeps sensor frames and drops anything that identifies a person or strap."""
import csv
import json
import os
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "re"))

from whoop5 import synth  # noqa: E402
from whoop5.decode import decode_frame  # noqa: E402
import prepare_donation  # noqa: E402


def hello_reply(serial: bytes = b"5AG0000000") -> bytes:
    body = bytearray(107)
    body[0] = 1
    body[14:14 + len(serial)] = serial
    return synth.wrap(bytes([36, 1, 145, 1, 1]) + bytes(body))


class Donation(unittest.TestCase):
    def test_identity_rules(self):
        keep = synth.r18()
        self.assertIsNone(prepare_donation.identity_reason(keep, decode_frame(keep)))
        data_range = synth.data_range(120, 100)
        self.assertIsNone(prepare_donation.identity_reason(data_range, decode_frame(data_range)))
        wrist = synth.event(9)
        self.assertIsNone(prepare_donation.identity_reason(wrist, decode_frame(wrist)))
        pack = b"WBP5AP0000000\0\0"
        dropped = {"hello": hello_reply(), "console": synth.console(1, "advertising as MY OWN NAME"),
                   "unknown type": synth.wrap(bytes([99, 0, 0, 0]) + bytes(8)),
                   "name write": synth.wrap(bytes([35, 1, 140, 1]) + b"MY NAME\0"),
                   **{f"pack packet {t}": synth.wrap(bytes([t]) + pack) for t in (37, 38, 53, 54, 55, 56)}}
        for name, frame in dropped.items():
            with self.subTest(name):
                self.assertIn("not on the keep list", prepare_donation.identity_reason(frame, decode_frame(frame)))
        connection = synth.event(11)
        self.assertIn("connection event", prepare_donation.identity_reason(connection, decode_frame(connection)))

    def test_every_known_serial_shape_and_a_mac_are_caught_in_a_kept_type(self):
        for text in (b"5A00000000", b"5AG0000000", b"5AM0000000", b"MGB0000000", b"WBP5AP0000000", b"AA:BB:CC:DD:EE:FF"):
            body = bytes([48, 0, 110, 0]) + bytes(8) + text
            frame = synth.wrap(body + bytes(-len(body) % 4))
            with self.subTest(text):
                self.assertEqual(prepare_donation.identity_reason(frame, decode_frame(frame)), "serial or MAC pattern")

    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = os.path.join(tmp, "rejected_history.jsonl")
            with open(archive, "w") as f:
                for i, frame in enumerate([synth.r18(), synth.r18(), hello_reply(), synth.r26()]):
                    f.write(json.dumps({"capturedAtMs": 1000 + i, "trim": 1, "family": "whoop5",
                                        "frameHex": frame.hex()}) + "\n")
            export = os.path.join(tmp, "my_whoop_data.zip")
            with zipfile.ZipFile(export, "w") as z:
                z.writestr("physiological_cycles.csv", "Cycle start time,Blood oxygen %\n2026-07-09,96\n")
                z.writestr("workouts.csv", "Workout start time,Activity name,Notes\n2026-07-09,Running,secret\n")
                z.writestr("journal_entries.csv", "Question text,Notes\nAlcohol?,private\n")
            out = os.path.join(tmp, "donation")
            self.assertEqual(prepare_donation.main([archive, export, "--out", out]), 0)
            frames = [json.loads(line) for line in open(os.path.join(out, "frames.jsonl"))]
            self.assertEqual(len(frames), 2)  # duplicate R18 merged, hello removed
            manifest = json.load(open(os.path.join(out, "MANIFEST.json")))
            self.assertEqual(manifest["removed"]["command not on the keep list (GET_HELLO)"], 1)
            self.assertEqual(sorted(os.listdir(os.path.join(out, "whoop_export"))),
                             ["physiological_cycles.csv", "workouts.csv"])
            rows = list(csv.reader(open(os.path.join(out, "whoop_export", "workouts.csv"))))
            self.assertEqual(rows[0], ["Workout start time", "Activity name"])
            self.assertTrue(os.path.exists(out + ".zip"))


if __name__ == "__main__":
    unittest.main()
