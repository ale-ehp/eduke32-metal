#!/usr/bin/env python3
"""Offline checks for Metal QA. These tests never launch a game."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

scripts = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("qa", scripts / "qa-metal.py")
qa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qa)


class MetalQA(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_ppm_sizes(self):
        path = self.root / "frame.ppm"
        self.assertFalse(qa.complete_ppm(path))
        for w, h in ((960, 540), (1024, 768), (3440, 1440), (3840, 2160)):
            with self.subTest(w=w, h=h), path.open("wb") as stream:
                stream.write(f"P6\n{w} {h}\n255\n".encode())
                size = stream.tell() + w * h * 3
                for delta in (-1, 0, 1):
                    stream.truncate(size + delta)
                    self.assertEqual(qa.complete_ppm(path), delta == 0)

    def test_bad_ppm(self):
        path = self.root / "frame.ppm"
        for data in (b"", b"P6\n", b"P6\n0 0\n255\n", b"P6\na 1\n255\n",
                     b"P3\n1 1\n255\nabc", b"P6\n1 1\n127\nabc"):
            path.write_bytes(data)
            self.assertFalse(qa.complete_ppm(path))

    def test_reject_before_launch(self):
        engine = self.root / "old-engine"
        engine.write_bytes(b"old")
        args = ["qa-metal.py", str(engine), str(engine), str(self.root / "output")]
        for options, message in (
            ("--background", "no hidden-window support"),
            ("--background --angle --feature mirror", "manual capture"),
            ("--angle --trace --feature mirror", "native Metal"),
            ("--trace", "visual-fixture"),
            ("--window 100 200", "minimum window"),
            ("--maxfps 2", "--maxfps requires"),
        ):
            with self.subTest(options=options), patch.object(sys, "argv", args + options.split()), \
                    patch.object(qa.subprocess, "Popen") as launch, contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as exc:
                    qa.main()
                self.assertEqual(exc.exception.code, 2)
                self.assertIn(message, err.getvalue())
                launch.assert_not_called()

    def report(self, extended, presentation):
        path = self.root / "sample.csv"
        header = "completion_ns,gpu_start_s,gpu_end_s,cpu_scene_ns,cpu_encode_ns,x,y,sector"
        lines = ["# motion-start,1000000000", "# motion-end,6000000000",
                 header + (",acquire_ns,reuse_ns" if extended else "")]
        for i in range(1, 7):
            lines.append(f"{i * 10**9},{i - 0.001},{i},10000,2000000,{i},0,1" +
                         (",1500000,1000" if extended else ""))
        lines.extend(f"# presented,{i},0,{t}" for i, t in enumerate(presentation))
        path.write_text("\n".join(lines + ["# complete", ""]))
        return subprocess.check_output([sys.executable, str(scripts.parent / "metal-motion-report.py"),
                                        str(path)], text=True)

    def test_legacy_csv(self):
        output = self.report(False, [0, 0])
        self.assertIn("cadence unavailable", output)
        self.assertNotIn("nextDrawable", output)

    def test_waits_and_intervals(self):
        output = self.report(True, [1, 1.010, 1.022])
        self.assertIn("nextDrawable 1.500 ms", output)
        self.assertIn("75.0%", output)
        self.assertIn("P95 12.000 ms", output)

    def test_bad_timestamps(self):
        self.assertIn("Non-increasing", self.report(True, [1, 1]))


if __name__ == "__main__":
    unittest.main()
