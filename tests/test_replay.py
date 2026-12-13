import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from frigowaste import replay
from frigowaste.store import Store

FW = Path(__file__).resolve().parent.parent / "firmware"
EPOCH = 1_800_000_000.0


class ParseTest(unittest.TestCase):
    def test_parse_and_ingest(self):
        recs = replay.parse(["# c", "EV,0,1", "T,5000,4.5", "EV,10000,0", "EV,70000,1", ""])
        s = Store()
        n, temps = replay.ingest(s, recs, EPOCH)
        self.assertEqual(n, 3)
        self.assertEqual(temps, [(EPOCH + 5.0, 4.5)])
        (o, src), = s.closed()
        self.assertEqual(src, "mains")
        self.assertAlmostEqual(o.hours, 60 / 3600)

    def test_bad_lines_name_the_line(self):
        for bad in ("EV,1,2", "X,1,1", "EV,abc,1", "EV,-5,1", "EV,1", "EV,5000000000,1"):
            with self.assertRaises(ValueError) as c:
                replay.parse(["EV,0,1", bad])
            self.assertIn("line 2", str(c.exception))

    def test_unrolls_the_49_day_wrap(self):
        recs = replay.parse(["EV,4294960000,0", "EV,400000,1"])      # cut starts just before the wrap, ends just after
        self.assertEqual(recs[1][1] - recs[0][1], 400000 + (1 << 32) - 4294960000)
        s = Store()
        replay.ingest(s, recs, EPOCH)
        (o, _), = s.closed()
        self.assertAlmostEqual(o.hours * 3600, 407.296, places=2)


@unittest.skipUnless(shutil.which("g++"), "g++ not available")
class FirmwareLoopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.exe = Path(cls.tmp) / "sim"
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-o", str(cls.exe), str(FW / "sim_host.cpp")], check=True)
        t = Path(cls.tmp) / "t"
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-o", str(t), str(FW / "test_logic.cpp")], check=True)
        cls.logic = subprocess.run([str(t)], capture_output=True, text=True)

    def test_cpp_unit_tests_pass(self):
        self.assertEqual(self.logic.returncode, 0, self.logic.stdout)

    def run_sim(self, steps):
        txt = "\n".join(f"{t} {v}" for t, v in steps)
        r = subprocess.run([str(self.exe)], input=txt, capture_output=True, text=True, check=True)
        return r.stdout.splitlines()

    def test_device_to_database_loop(self):
        # mains on; at 60 s a 1 s blip; at 300 s a real cut with 4 rattling edges, back at 300 s + 45 min
        steps = [(0, 1), (60_000, 0), (61_000, 1),
                 (300_000, 0), (300_100, 1), (300_200, 0), (300_300, 1), (300_400, 0),
                 (300_000 + 45 * 60_000, 1)]
        lines = self.run_sim(steps)
        s = Store()
        n, _ = replay.ingest(s, replay.parse(lines), EPOCH)
        outs = s.outages()
        self.assertEqual(len(outs), 1, lines)
        self.assertAlmostEqual(outs[0].hours, (45 * 60 - 0.4) / 3600, delta=0.01)   # starts at the last stable edge

    def test_cut_already_going_on_at_boot_opens_an_outage(self):
        lines = self.run_sim([(0, 0), (120_000, 1)])
        s = Store()
        replay.ingest(s, replay.parse(lines), EPOCH)
        self.assertAlmostEqual(s.outages()[0].hours * 3600, 120, delta=1)


class WokwiCaptureTest(unittest.TestCase):
    def test_serial_captured_from_the_wokwi_simulator(self):
        """firmware/wokwi_serial_capture.log was copied from the Wokwi serial monitor (ESP32, sketch_wokwi_single.ino):
        a 6.3 s cut (dropped as a blip by the store, under 20 s) then a 28.0 s cut."""
        recs = replay.parse(open(FW / "wokwi_serial_capture.log"))
        s = Store()
        n, temps = replay.ingest(s, recs, EPOCH)
        self.assertEqual(n, 5)
        self.assertEqual([round(o.hours * 3600, 1) for o in s.outages()], [28.0])
        self.assertTrue(all(v == 24.0 for _, v in temps))


if __name__ == "__main__":
    unittest.main()
