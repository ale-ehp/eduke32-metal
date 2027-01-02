#!/usr/bin/env python3
"""Offline checks for Metal QA. These tests never launch a game."""
import configparser
import contextlib
import csv
import importlib.util
import io
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from engine_profiles import ENGINE_ID, QA_CONTROLS, DUKE_CONTROLS, verify_engine

scripts = Path(__file__).resolve().parent


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, scripts / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


qa = load_script("qa-metal")
returns = load_script("qa-metal-returns")
voxel_light = load_script("qa-voxel-light")
atomic = load_script("duke-atomic-tour")
fury = load_script("ion-fury-tour")


class MetalQA(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_fury_tour_checks_the_backend_and_gpu_errors(self):
        log = "no input focus\nAudio output disabled\nActive renderer - Polymost\n"
        with self.assertRaisesRegex(SystemExit, "direct Metal frame"):
            fury.check_backend(log, 3)
        fury.check_backend(log + "direct Metal frame 7", 3)
        with self.assertRaisesRegex(SystemExit, "Initializing Polymer"):
            fury.check_backend(log, 4)
        fury.check_backend(log + "Initializing Polymer subsystem", 4)
        proc = Mock()
        proc.poll.return_value = None
        target = self.root / "tour.log"
        target.write_text(log)
        self.assertEqual(fury.checked_log(self.root, proc), log)
        for marker in ("Metal room command:", "ANGLE GLES validation:", "ERROR|"):
            target.write_text(log + marker + " failure\n")
            with self.assertRaises(SystemExit):
                fury.checked_log(self.root, proc)
        target.write_text(log)
        proc.poll.return_value = 0
        with self.assertRaisesRegex(SystemExit, "Engine exited"):
            fury.checked_log(self.root, proc)

    def test_fury_tour_rejects_a_gpu_error_after_the_last_jump(self):
        # The sequence has already passed. Only the log update at the jump
        # distinguishes this run from a successful tour.
        def launch(session, *args, **kwargs):
            log = ("no input focus\nAudio output disabled\ndirect Metal frame 7\n"
                   "Generated 3D meshes for 260 voxels\n'r_voxels' is '1'\n")
            for n in range(1, 45):
                title = "Nukage Nightmare" if n == 10 else str(n)
                log += (f"Tour {n}/44\nEntering: {title}\nActive renderer - Polymost\n"
                        "Tour QA wall origins OK\n")
            log += "Tour QA movement OK 9\nTour QA movement OK 11\nTour complete\n"
            (session / "tour.log").write_text(log)
            (session / "ion-time.bin").write_bytes(struct.pack("<hh", 44, fury.TICKS))
            proc = Mock()
            proc.poll.return_value = None
            return proc

        def jump(session, level):
            self.assertEqual(level, 12)
            (session / "ion-time.bin").write_bytes(struct.pack("<hh", level, 1))
            with (session / "tour.log").open("a") as log:
                log.write("Entering: 12\nMetal room command: simulated error\n")

        with patch.object(fury, "run", side_effect=launch), patch.object(fury, "jump", side_effect=jump), \
                patch.object(fury.time, "sleep"), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(SystemExit, "Metal room command: simulated error"):
            fury.check(None, None, False)

    def test_build_profiles_reject_a_swapped_engine_or_missing_qa_hook(self):
        engine = self.root / "eduke32"
        data = b"EDUKE32_METAL_DEPS\0" + ENGINE_ID.encode()
        engine.write_bytes(data)
        verify_engine(engine)
        with self.assertRaisesRegex(SystemExit, "missing QA"):
            verify_engine(engine, qa=True)
        engine.write_bytes(b"\0".join((data, *QA_CONTROLS, *DUKE_CONTROLS)))
        verify_engine(engine, qa=True)
        with self.assertRaisesRegex(SystemExit, "contains the test control"):
            verify_engine(engine)
        engine.write_bytes(data + b"\0EDUKE32_METAL_QA_NEW_TEST")
        with self.assertRaisesRegex(SystemExit, "contains the test control"):
            verify_engine(engine)

    def test_same_port_version_with_a_stale_engine_revision_is_rejected(self):
        for name in ("eduke32", "voidsw"):
            path = self.root / name
            wrong_revision = "r0-000000000-metal-" + ENGINE_ID.split("-metal-")[1]
            path.write_bytes(b"EDUKE32_METAL_DEPS\0" + wrong_revision.encode())
            with self.assertRaisesRegex(SystemExit, "does not match"):
                verify_engine(path)

    def test_atomic_routes_have_distinct_destinations(self):
        self.assertEqual(len(set(atomic.MAPS)), 41)
        self.assertEqual(len(atomic.OUTDOORS), 26)
        self.assertTrue(set(atomic.OUTDOORS) < set(atomic.MAPS))
        for route in (atomic.MAPS, atomic.OUTDOORS):
            entries, jumps = atomic.route_code(route)
            for i, (episode, level) in enumerate(route, 1):
                self.assertIn(f"VOLUME {episode-1} ifvare LEVEL {level-1} setvar ATpos {i}", entries)
                self.assertIn(f"ATjump {i} {{ setvar ATep {episode-1} setvar ATlv {level-1} }}", jumps)

    def test_atomic_checks_archive_before_launch(self):
        grp = self.root / "DUKE3D.GRP"
        names = [f"E{e}L{n}.MAP".encode() for e, n in atomic.MAPS]
        header = struct.pack("<12sI", b"KenSilverman", len(names))
        directory = b"".join(struct.pack("<12sI", name, 1) for name in names)
        valid = header + directory + bytes(len(names))
        grp.write_bytes(valid)
        atomic.verify(grp)
        for data in (header[:4], header, valid[:-1], valid.replace(b"E1L1.MAP", b"E1L2.MAP")):
            grp.write_bytes(data)
            with self.assertRaises(ValueError):
                atomic.verify(grp)

    def test_atomic_noclip_only_equips_jetpack_when_requested(self):
        normal = atomic.module(3, 600, True)
        outdoors = atomic.module(4, 600, False, atomic.OUTDOORS, noclip=True)
        for command in ("setu[].clipping 1", "setp[myconnectindex].jetpack_amount 1600"):
            self.assertNotIn(command, normal)
            self.assertIn(command, outdoors)
        self.assertIn("gamevar ATgo 0", normal)
        self.assertIn("gamevar ATgo 1", outdoors)
        self.assertIn("setvar ATpos 0\n    setvar ATjump 0\n    startlevel", outdoors)

    def test_voxel_lighting_requires_a_light_and_an_unlit_control(self):
        log = ("QA point light added\nQA voxel lights 0 1 1\n"
               "QA voxel lights 1 1 0\nQA voxel lights 3 2 2\n")
        voxel_light.verify_light_passes(log)
        for invalid in (log.split("\n", 1)[1], log.replace("1 1 0", "1 0 0"),
                        log.replace("1 1 0", "1 1 1"), log.replace("3 2 2", "3 2 0")):
            with self.assertRaises(RuntimeError):
                voxel_light.verify_light_passes(invalid)

    def test_voxels_only_needs_just_ion_fury_and_exercises_both_filters(self):
        (self.root / "fury").mkdir()
        for filename in ("fury.grp", "fury.grpinfo"):
            (self.root / "fury" / filename).touch()
        with patch.object(sys, "argv", ["qa-metal-returns.py", str(self.root), "--voxels-only"]), \
             patch.object(os, "chdir"), patch.object(returns, "build", return_value="probe") as build, \
             patch.object(returns, "capture", return_value=("A", "B", "C")) as capture, \
             contextlib.redirect_stdout(io.StringIO()):
            returns.main()
        self.assertEqual(build.call_count, 1)
        self.assertFalse(build.call_args.args[1])
        self.assertEqual([call.args for call in capture.call_args_list],
                         [("probe", self.root.resolve(), "polymer", "voxels", f) for f in (0, 5)])

    def test_batch_counts_require_the_requested_path_and_a_complete_return(self):
        a = "QA draws 1 4 186 346 42 2 0\n"
        b = "QA draws 1 4 124 232 42 2 0\n"
        c = "QA draws 1 4 175 325 43 2 0\n"
        rows = returns.batch_counts(a + b + c + a, True)
        self.assertEqual([row.draws for row in rows], [186, 124, 175])
        for log, batched in ((a + b + c, True), (a + b + c + b, True), (a + b + c + a, False),
                             (a + b + c.replace(" 0\n", " 1\n") + a, True),
                             (a.replace("1 4", "0 4") * 4, False)):
            with self.assertRaises(RuntimeError):
                returns.batch_counts(log, batched)

    def test_batch_probe_compares_both_filters_using_only_the_requested_game(self):
        for game, level, files in (("duke", ("shareware", 1, 1), ["duke/DUKE3D.GRP"]),
                                   ("aftershock", "aftershock", ["fury/fury.grp", "fury/fury.grpinfo"])):
            data = self.root / game
            for name in files:
                (data / name).parent.mkdir(parents=True, exist_ok=True)
                (data / name).touch()
            single = returns.FrameCounts(0, 186, 186, 346, 42, 2, 0)
            grouped = single._replace(batched=1, encoded=4)
            outputs = [(("A", "B", "C"), [row] * 3) for row in (single, grouped)] * 2
            with patch.object(sys, "argv", ["qa-metal-returns.py", str(data), "--batches", game]), \
                 patch.object(os, "chdir"), patch.object(returns, "build", return_value="probe"), \
                 patch.object(returns, "capture", side_effect=outputs) as capture, \
                 contextlib.redirect_stdout(io.StringIO()):
                returns.main()
            self.assertEqual([(call.args, call.kwargs) for call in capture.call_args_list],
                             [(("probe", data.resolve(), "native", level, f), {"batched": b})
                              for f in (0, 5) for b in (False, True)])

    def test_batch_probe_rejects_pixel_drift_work_changes_and_no_reduction(self):
        single = returns.FrameCounts(0, 186, 186, 346, 42, 2, 0)
        grouped = single._replace(batched=1, encoded=4)
        control = (("A", "B", "C"), [single] * 3)
        for digest, row in (("changed", grouped), ("B", grouped._replace(triangles=345)),
                            ("B", grouped._replace(encoded=186))):
            test = (("A", digest, "C"), [grouped, row, grouped])
            with patch.object(returns, "capture", side_effect=[control, test]), \
                 contextlib.redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
                returns.compare_batches(None, None, "aftershock")

    def test_polymer_voxel_check_rejects_missing_meshes_and_camera_drift(self):
        header = ("EDuke32 QA EGL pbuffer 3840x2160\nno input focus\nTest map\n"
                  "Audio output disabled for this session.\n'r_vsync' is '0'\n"
                  "'r_maxfps' is '-2'\n'r_texfilter' is '0'\n")
        partial = "Generated 3D meshes for 4 voxels\nCould not build voxel mesh for test.kvx\n"
        for angle, messages, reason in ((0, "", "No voxel meshes"), (1, "", "voxel on/off camera"),
                                        (0, partial, "mesh failed")):
            cameras = "".join(f"QA cam {i} 1 2 3 {a} 5 6 mode 4\n"
                              for i, a in enumerate((0, angle, 256, 0)))
            (self.root / "boot.log").write_text(header + cameras + messages)
            with self.assertRaisesRegex(RuntimeError, reason):
                returns.verify(self.root, "polymer", "Test map", 0, voxel_view=True)

    def test_camera_return_requires_exact_pixels_and_distinct_views(self):
        (self.root / "boot.log").write_text(
            "Metal room offscreen\nno input focus\nTest map\nAudio output disabled for this session.\n"
            "'r_vsync' is '0'\n'r_maxfps' is '-2'\n'r_texfilter' is '0'\n" +
            "".join(f"QA cam {i} 1 2 3 {angle} 5 6 mode 3\n" for i, angle in enumerate((0, 256, -256, 0))))
        with patch.object(returns, "SIZE", 16):
            for i, value in enumerate((1, 2, 3, 1)):
                (self.root / f"capture.{i:02d}.raw").write_bytes(bytes([value]) * 16)
            args = (self.root, "native", "Test map", 0)
            digests = returns.verify(*args)
            self.assertEqual(len(set(digests)), 3)
            self.assertTrue(all(len(digest) == 64 for digest in digests))
            end = self.root / "capture.03.raw"
            end.write_bytes(b"\x01" * 15 + b"\x00")
            with self.assertRaisesRegex(RuntimeError, "Return frame differs"):
                returns.verify(*args)
            end.write_bytes(b"\x01" * 16)
            (self.root / "capture.01.raw").write_bytes(end.read_bytes())
            with self.assertRaisesRegex(RuntimeError, "distinct images"):
                returns.verify(*args)

    def test_mirror_comparison_follows_the_pose_across_launches(self):
        def capture(probe, data, renderer, level, texture_filter, mirror_order=None):
            if mirror_order == "BACB":
                return ("B", "changed", "C")
            return ("A", "B", "C")

        with patch.object(returns, "capture", side_effect=capture), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "mirror visit order"):
                returns.engine_checks(None, None)

    def test_repeated_launch_checks_the_intermediate_frames(self):
        middle = iter(("B", "B", "changed", "B"))

        def capture(probe, data, renderer, level, texture_filter, mirror_order=None):
            if mirror_order:
                return tuple(mirror_order[:3])
            if level == ("shareware", 1, 2):
                return ("A", next(middle), "C")
            return ("A", "B", "C")

        with patch.object(returns, "capture", side_effect=capture), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Polymer lighting varies"):
                returns.engine_checks(None, None)

    def test_portal_crossing_rejects_a_missing_middle_view(self):
        left = bytes([51, 60, 35, 38, 42, 33] * 8)
        right = bytes([50, 60, 34, 39, 43, 33] * 8)
        returns.check_portal([left, left, right])
        broken = bytes([68, 80, 140, 0, 0, 0] * 8)
        with self.assertRaisesRegex(RuntimeError, "lost the street"):
            returns.check_portal([left, broken, right])
        with contextlib.redirect_stdout(io.StringIO()):
            returns.check_portal([left, broken, right], control=True)
            with self.assertRaisesRegex(RuntimeError, "did not reproduce"):
                returns.check_portal([left, left, right], control=True)

    def test_portal_counts_reject_incomplete_or_unstable_traversal(self):
        first = "QA portal 83182 386 2427\n"
        middle = "QA portal 83181 386 2427\n"
        last = "QA portal 83180 385 2427\n"
        valid = first + middle + last + first
        self.assertEqual(returns.portal_counts(valid), ((386, 386, 385), 2427))
        for invalid in (first + last, valid + middle.replace("386", "1"),
                        valid.replace("2427", "0"), valid.replace("2427", "999", 1)):
            with self.assertRaises(RuntimeError):
                returns.portal_counts(invalid)

    def test_portal_control_only_changes_the_middle_view(self):
        normal = (("A", "B", "C"), (386, 386, 385), 2427)
        control = (("A", "D", "C"), (386, 1, 385), 2427)
        with patch.object(returns, "capture", side_effect=[normal, control]), \
             contextlib.redirect_stdout(io.StringIO()):
            returns.compare_portal(None, None)
        for bad in (normal, (("X", "D", "C"), *control[1:]), (control[0], (386, 1, 384), 2427),
                    (normal[0], *control[1:])):
            with patch.object(returns, "capture", side_effect=[normal, bad]), self.assertRaises(RuntimeError):
                returns.compare_portal(None, None)

    def test_sw_border_must_survive_on_both_sides(self):
        # A stable black strip will pass a first vs last frame comparison.
        row = 3840 * 4
        tiled = bytes((0, 0, 0, 255, 96, 65, 53, 255)) * 240
        blank = bytes((0, 0, 0, 255)) * 480
        prefix = bytes(216 * row)
        bar = bytes(2880 * 4)
        returns.check_sw_border(prefix + tiled + bar + tiled)
        with self.assertRaisesRegex(RuntimeError, "Missing left"):
            returns.check_sw_border(prefix + blank + bar + tiled)
        with self.assertRaisesRegex(RuntimeError, "Missing right"):
            returns.check_sw_border(prefix + tiled + bar + blank)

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

    def test_uhd_capture_needs_depth_and_matching_native_pixels(self):
        def ppm(name, width, height, first=0):
            with (self.root / name).open("wb") as stream:
                stream.write(f"P6\n{width} {height}\n255\n".encode())
                length = stream.tell() + width * height * 3
                stream.write(bytes([first]))
                stream.truncate(length)

        ppm("metal-room.ppm", 1104, 900)
        self.assertFalse(qa.complete_uhd_capture(self.root))
        ppm("metal-uhd.ppm", 3840, 2160)
        self.assertFalse(qa.complete_uhd_capture(self.root))
        with (self.root / "metal-depth.f32").open("wb") as depth:
            depth.truncate(3840 * 2160 * 4 - 1)
            self.assertFalse(qa.complete_uhd_capture(self.root))
            depth.truncate(3840 * 2160 * 4)
        self.assertTrue(qa.complete_uhd_capture(self.root))
        ppm("metal-room.ppm", 3840, 2160)
        self.assertTrue(qa.complete_uhd_capture(self.root))
        ppm("metal-room.ppm", 3840, 2160, first=255)
        with self.assertRaisesRegex(SystemExit, "differs"):
            qa.complete_uhd_capture(self.root)
        ppm("metal-uhd.ppm", 1920, 1080)
        self.assertFalse(qa.complete_uhd_capture(self.root))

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
            ("", "build-metal.sh --qa"),
            ("--aftershock-town", "requires --compare-renderer"),
            ("--aftershock-town --save unused.esv", "not allowed"),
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

    def test_reject_offscreen_before_launch(self):
        hidden = self.root / "hidden-engine"
        hidden.write_bytes(b"EDUKE32_METAL_QA_HIDDEN")
        offscreen = self.root / "offscreen-engine"
        offscreen.write_bytes(b"EDUKE32_METAL_QA_HIDDEN EDUKE32_METAL_QA_OFFSCREEN")
        for engine, options, message in (
            (offscreen, "", "--offscreen"),
            (offscreen, "--background --angle", "--offscreen"),
            (offscreen, "--background --feature mirror", "--offscreen"),
            (offscreen, "--background --vsync", "--offscreen"),
            (offscreen, "--background --maxfps 120", "--offscreen"),
            (hidden, "--background", "offscreen"),
        ):
            args = ["qa-metal.py", str(engine), str(engine), str(self.root / "output"), "--offscreen"]
            with self.subTest(engine=engine.name, options=options), patch.object(sys, "argv", args + options.split()), \
                    patch.object(qa.subprocess, "Popen") as launch, contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as exc:
                    qa.main()
                self.assertEqual(exc.exception.code, 2)
                diagnostic = err.getvalue().splitlines()[-1]
                self.assertIn(message, diagnostic)
                self.assertNotIn("unrecognized arguments", diagnostic)
                launch.assert_not_called()

    def test_audio_disabled_environment_at_launch(self):
        engine = self.root / "engine"
        engine.write_bytes(b"EDUKE32_METAL_QA_HIDDEN")
        for background in (False, True):
            for inherited in (None, "0"):
                with self.subTest(background=background, inherited=inherited):
                    output = self.root / f"output-{background}-{inherited}"
                    args = ["qa-metal.py", str(engine), str(engine), str(output)]
                    env = {} if inherited is None else {"EDUKE32_AUDIO_DISABLED": inherited}
                    if background:
                        args.append("--background")
                    with patch.object(sys, "argv", args), patch.dict(os.environ, env, clear=True), \
                            patch.object(qa.subprocess, "Popen", side_effect=OSError("mock launch")) as launch:
                        with self.assertRaisesRegex(OSError, "mock launch"):
                            qa.main()
                        self.assertEqual(os.environ.get("EDUKE32_AUDIO_DISABLED"), inherited)
                    launch.assert_called_once()
                    self.assertEqual(launch.call_args.kwargs["env"].get("EDUKE32_AUDIO_DISABLED"),
                                     "1" if background else inherited)

    def test_background_requires_silent_driver(self):
        window = "Hidden Metal QA window 960x540, no input focus.\n"
        silent = "Audio output disabled for this session.\n"
        timing = "'r_maxfps' is '-2'\n'r_vsync' is '0'\n"
        valid = window + silent + timing
        qa.verify_background(valid, -2, 0)
        for driver in ("HAL", "AudioQueue"):
            with self.subTest(driver=driver), self.assertRaisesRegex(SystemExit, "CoreAudio"):
                qa.verify_background(valid + f"Using CoreAudio {driver} output only on speakers", -2, 0)
        with self.assertRaisesRegex(SystemExit, "software audio"):
            qa.verify_background(window + timing, -2, 0)
        with self.assertRaisesRegex(SystemExit, "unfocused"):
            qa.verify_background(silent + timing, -2, 0)

    def test_background_requires_timing_confirmation(self):
        log = ("Hidden Metal QA window 960x540, no input focus.\n"
               "Audio output disabled for this session.\n"
               "'r_maxfps' is '120'\n'r_vsync' is '1'\n")
        qa.verify_background(log, 120, 1)
        with self.assertRaisesRegex(SystemExit, "r_maxfps"):
            qa.verify_background(log, -2, 1)
        with self.assertRaisesRegex(SystemExit, "r_vsync"):
            qa.verify_background(log, 120, 0)
        with self.assertRaisesRegex(SystemExit, "r_vsync"):
            qa.verify_background(log.split("'r_vsync'")[0], 120, 1)

    def test_background_timing_config_at_launch(self):
        engine = self.root / "engine"
        engine.write_bytes(b"EDUKE32_METAL_QA_HIDDEN EDUKE32_METAL_QA_OFFSCREEN")
        cases = (
            ("default", [], "-2", "0"),
            ("unlimited", ["--maxfps", "0"], "-2", "0"),
            ("capped", ["--maxfps", "120", "--vsync"], "120", "1"),
            ("offscreen", ["--offscreen"], "-2", "0"),
        )
        for name, options, maxfps, vsync in cases:
            with self.subTest(name=name):
                output = self.root / name
                args = ["qa-metal.py", str(engine), str(engine), str(output), "--background", *options]
                with patch.object(sys, "argv", args), \
                        patch.object(qa.subprocess, "Popen", side_effect=OSError("mock launch")) as launch:
                    with self.assertRaisesRegex(OSError, "mock launch"):
                        qa.main()
                launch.assert_called_once()
                self.assertEqual(launch.call_args.kwargs["env"].get("EDUKE32_METAL_QA_OFFSCREEN"),
                                 "1" if "--offscreen" in options else None)
                profile = launch.call_args.kwargs["cwd"]
                self.assertEqual(profile, output.resolve() / "profile")
                commands = (profile / "autoexec.cfg").read_text().splitlines()
                for key, value in (("r_maxfps", maxfps), ("r_vsync", vsync)):
                    self.assertLess(commands.index(f"{key} {value}"), commands.index(key))

    def test_compare_renderer_requires_supported_offscreen_engine(self):
        cases = (
            ("without-background", ["--offscreen"], b"HIDDEN OFFSCREEN COMPARE", "--background"),
            ("without-offscreen", ["--background"], b"HIDDEN OFFSCREEN COMPARE", "--offscreen"),
            ("without-hidden-support", ["--background", "--offscreen"], b"OFFSCREEN COMPARE", "hidden"),
            ("without-offscreen-support", ["--background", "--offscreen"], b"HIDDEN COMPARE", "offscreen"),
            ("without-compare-support", ["--background", "--offscreen"], b"HIDDEN OFFSCREEN", "renderer comparison"),
        )
        for name, options, markers, message in cases:
            with self.subTest(name=name):
                engine = self.root / name
                engine.write_bytes(b" ".join(b"EDUKE32_METAL_QA_" + marker for marker in markers.split()))
                args = ["qa-metal.py", str(engine), str(engine), str(self.root / "output"),
                        "--compare-renderer", "classic", *options]
                with patch.object(sys, "argv", args), patch.object(qa.subprocess, "Popen") as launch, \
                        contextlib.redirect_stderr(io.StringIO()) as err:
                    with self.assertRaises(SystemExit) as exc:
                        qa.main()
                self.assertEqual(exc.exception.code, 2)
                diagnostic = err.getvalue().splitlines()[-1]
                self.assertIn(message, diagnostic)
                self.assertNotIn("unrecognized arguments", diagnostic)
                launch.assert_not_called()

    def test_compare_renderer_profile_at_launch(self):
        engine = self.root / "engine"
        engine.write_bytes(b"EDUKE32_METAL_QA_HIDDEN EDUKE32_METAL_QA_OFFSCREEN EDUKE32_METAL_QA_COMPARE")
        for renderer, mode, bpp in (("classic", 0, 8), ("polymost", 3, 32), ("polymer", 4, 32),
                                    ("polymost-angle", 5, 32)):
            with self.subTest(renderer=renderer):
                output = self.root / renderer
                args = ["qa-metal.py", str(engine), str(engine), str(output),
                        "--background", "--offscreen", "--compare-renderer", renderer]
                with patch.object(sys, "argv", args), \
                        patch.object(qa.subprocess, "Popen", side_effect=OSError("mock launch")) as launch:
                    with self.assertRaisesRegex(OSError, "mock launch"):
                        qa.main()
                launch.assert_called_once()
                child = launch.call_args.kwargs
                self.assertEqual(child["env"]["EDUKE32_METAL_QA_COMPARE"], "1")
                config = configparser.ConfigParser()
                config.read(child["cwd"] / "eduke32.cfg")
                screen = config["Screen Setup"]
                for key, value in (("MetalRenderer", mode), ("ScreenBPP", bpp),
                                   ("ScreenWidth", 3840), ("ScreenHeight", 2160)):
                    self.assertEqual(screen.getint(key), value, key)

    def test_polymost_angle_requires_both_driver_and_offscreen_surface(self):
        engine = self.root / "engine"
        engine.write_bytes(b"EDUKE32_METAL_QA_HIDDEN EDUKE32_METAL_QA_OFFSCREEN EDUKE32_METAL_QA_COMPARE")
        for label, marker in (("driver", "GL4ES using ANGLE"), ("surface", "EDuke32 QA EGL pbuffer 3840x2160"),
                              ("both", "GL4ES using ANGLE\nEDuke32 QA EGL pbuffer 3840x2160"),
                              ("mixed", "GL4ES using ANGLE\nEDuke32 QA EGL pbuffer 3840x2160\nMetal room offscreen")):
            def finish(cmd, cwd, env, stdout, stderr):
                stdout.write("Hidden Metal QA window, no input focus\nAudio output disabled for this session.\n"
                             "'r_maxfps' is '-2'\n'r_vsync' is '0'\n'r_texfilter' is '0'\n" + marker + "\n")
                Path(env["EDUKE32_METAL_BENCH"]).write_text(
                    "renderer,bpp,width,height,frames,elapsed_ns,x0,y0,x1,y1,maxfps,vsync\n"
                    "3,32,3840,2160,510,5100000000,1,2,3,4,-2,0\n# complete\n")
                return unittest.mock.Mock(**{"poll.return_value": None})

            args = ["qa-metal.py", str(engine), str(engine), str(self.root / label),
                    "--background", "--offscreen", "--compare-renderer", "polymost-angle"]
            with self.subTest(label=label), patch.object(sys, "argv", args), \
                    patch.object(qa.subprocess, "Popen", side_effect=finish), contextlib.redirect_stdout(io.StringIO()):
                if label == "both":
                    self.assertEqual(qa.main()["renderer"], 3)
                elif label == "mixed":
                    with self.assertRaisesRegex(SystemExit, "Ambiguous Polymost target"):
                        qa.main()
                else:
                    with self.assertRaisesRegex(SystemExit, "Offscreen|GL4ES"):
                        qa.main()

    def test_compare_all_rotates_order_and_removes_profiles(self):
        engine = self.root / "engine"
        engine.write_bytes(b"EDUKE32_METAL_QA_HIDDEN EDUKE32_METAL_QA_OFFSCREEN EDUKE32_METAL_QA_COMPARE")
        output = self.root / "results"
        save = self.root / "original.esv"
        save.write_bytes(b"test save")
        args = ["qa-metal.py", str(engine), str(engine), str(output), "--save", str(save),
                "--background", "--offscreen", "--compare-renderer", "all"]

        def finish(cmd, cwd, env, stdout, stderr):
            self.assertEqual((cwd / "save0001.esv").read_bytes(), save.read_bytes())
            self.assertEqual(env["EDUKE32_METAL_QA_HIDDEN"], "1")
            self.assertEqual(env["EDUKE32_METAL_QA_OFFSCREEN"], "1")
            cfg = configparser.ConfigParser()
            cfg.read(cwd / "eduke32.cfg")
            screen = cfg["Screen Setup"]
            mode = screen.getint("MetalRenderer")
            bpp = screen.getint("ScreenBPP")
            stdout.write("Hidden Metal QA window, no input focus\nAudio output disabled for this session.\n"
                         "'r_maxfps' is '-2'\n'r_vsync' is '0'\nION BENCH SAVE loaded:\n"
                         + "'r_texfilter' is '0'\n"
                         + ("Metal room offscreen\n" if mode == 3 else "EDuke32 QA EGL pbuffer 3840x2160\n"))
            Path(env["EDUKE32_METAL_BENCH"]).write_text(
                "renderer,bpp,width,height,frames,elapsed_ns,x0,y0,x1,y1,maxfps,vsync\n"
                f"{mode},{bpp},3840,2160,510,5100000000,1,2,3,4,-2,0\n# complete\n")
            return unittest.mock.Mock(**{"poll.return_value": None})

        with patch.object(sys, "argv", args), patch.object(qa.subprocess, "Popen", side_effect=finish), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            qa.main()
        self.assertEqual(out.getvalue().count("median 100.00 FPS"), 3)
        self.assertEqual(list(output.iterdir()), [output / "comparisons.csv"])
        self.assertEqual(save.read_bytes(), b"test save")
        with (output / "comparisons.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([int(row["renderer"]) for row in rows], [0, 3, 4, 3, 4, 0, 4, 0, 3])
        self.assertEqual([int(row["run"]) for row in rows], [1] * 3 + [2] * 3 + [3] * 3)

    def test_polymost_pair_balances_order_for_one_binary_and_records_every_run(self):
        output = self.root / "paired"
        grp = self.root / "game.grp"
        grp.write_bytes(b"group")
        args = ["qa-metal.py", "engine", str(grp), str(output), "--background",
                "--offscreen", "--compare-renderer", "polymost-pair"]

        def sample(job, parser):
            job.output.mkdir()
            (job.output / "build-sha256.txt").write_text("one-engine")
            frames = 700 if job.compare_renderer == "polymost" else 600
            return dict(renderer=3, x0=1, y0=2, frames=frames, elapsed_ns=5_000_000_000)

        with patch.object(sys, "argv", args), patch.object(qa, "run_one", side_effect=sample), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            qa.main()
        self.assertIn("polymost 4K median 140.00 FPS", out.getvalue())
        self.assertIn("polymost-angle 4K median 120.00 FPS", out.getvalue())
        self.assertEqual(list(output.iterdir()), [output / "comparisons.csv"])
        with (output / "comparisons.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([row["mode"] for row in rows],
                         ["polymost", "polymost-angle", "polymost-angle", "polymost"] * 3)
        self.assertEqual([int(row["run"]) for row in rows], [i for i in range(1, 7) for _ in range(2)])
        self.assertEqual({row["engine_sha256"] for row in rows}, {"one-engine"})

    def test_compare_all_rejects_changes_and_cleans_up(self):
        grp = self.root / "game.grp"
        for field in ("engine", "position", "group", "failure"):
            output = self.root / field
            grp.write_bytes(b"group")
            args = ["qa-metal.py", "engine", str(grp), str(output), "--background",
                    "--offscreen", "--compare-renderer", "all"]

            def sample(job, parser):
                job.output.mkdir()
                (job.output / "save0001.esv").write_bytes(b"private")
                if field == "failure":
                    log = job.output / "boot.log"
                    log.write_text("test failure")
                    raise SystemExit(f"Test incomplete. See {log}")
                changed = job.compare_renderer != "classic"
                if changed and field == "group":
                    grp.write_bytes(b"changed group")
                sha = "second" if changed and field == "engine" else "first"
                (job.output / "build-sha256.txt").write_text(sha)
                return dict(x0=int(changed and field == "position"), y0=0, frames=500, elapsed_ns=5_000_000_000)

            with self.subTest(field=field), patch.object(sys, "argv", args), \
                    patch.object(qa, "run_one", side_effect=sample), \
                    self.assertRaisesRegex(SystemExit, "failed.log" if field == "failure" else "changed"):
                qa.main()
            self.assertFalse(list(output.rglob("save0001.esv")))
            if field == "failure":
                self.assertEqual((output / "failed.log").read_text(), "test failure")

    def test_compare_renderer_results(self):
        header = b"renderer,bpp,width,height,frames,elapsed_ns,x0,y0,x1,y1,maxfps,vsync\n"
        row = b"0,8,3840,2160,510,5100000000,1,2,3,4,-2,0\n"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            qa.report_comparison(header + row + b"# complete\n", "classic")
        self.assertIn("100.00 FPS", out.getvalue())
        for bad in (b"", row * 2, row.replace(b"0,8,", b"4,32,"), row.replace(b"3840", b"960"),
                    row.replace(b"5100000000", b"4999999999"), row.replace(b"3,4", b"1,2"),
                    row.replace(b"-2,0", b"120,0"), row.replace(b"-2,0", b"-2,1")):
            with self.subTest(row=bad), self.assertRaises(SystemExit):
                qa.report_comparison(header + bad, "classic")

    def report(self, extended, presentation, offscreen=False, acquire_ns=1500000, skip=None):
        path = self.root / "sample.csv"
        header = "completion_ns,gpu_start_s,gpu_end_s,cpu_scene_ns,cpu_encode_ns,x,y,sector"
        if extended:
            header = "frame," + header + ",acquire_ns,reuse_ns"
        lines = ["# motion-start,1000000000", "# motion-end,6000000000", header]
        if offscreen:
            lines.insert(2, "# offscreen,1")
        for i in range(1, 7):
            if i == skip:
                continue
            row = f"{i * 10**9},{i - 0.001},{i},10000,2000000,{i},0,1"
            lines.append(f"{i - 1},{row},{acquire_ns},1000" if extended else row)
        lines.extend(f"# presented,{i},0,{t}" for i, t in enumerate(presentation) if t is not None)
        path.write_text("\n".join(lines + ["# complete", ""]))
        return subprocess.check_output([sys.executable, str(scripts.parent / "metal-motion-report.py"),
                                        str(path)], text=True, stderr=subprocess.STDOUT)

    def test_offscreen_report(self):
        output = self.report(True, [], offscreen=True, acquire_ns=0)
        self.assertIn("Offscreen rendering", output)
        self.assertIn("nextDrawable 0.000 ms", output)
        self.assertNotIn("Frames without a presentation timestamp", output)
        with self.assertRaises(subprocess.CalledProcessError) as err:
            self.report(True, [], offscreen=True, acquire_ns=0, skip=3)
        self.assertIn("missing or unordered", err.exception.output)
        for callbacks, acquire in (([0.0], 0), ([], 1)):
            with self.subTest(callbacks=callbacks), self.assertRaises(subprocess.CalledProcessError) as err:
                self.report(True, callbacks, offscreen=True, acquire_ns=acquire)
            self.assertIn("display activity", err.exception.output)

    def test_legacy_csv(self):
        output = self.report(False, [0, 0])
        self.assertIn("cadence unavailable", output)
        self.assertNotIn("nextDrawable", output)

    def test_waits_and_intervals(self):
        output = self.report(True, [1, 1.010, 1.022])
        self.assertIn("nextDrawable 1.500 ms", output)
        self.assertIn("75.0%", output)
        self.assertIn("Longest GPU completion interval ends at frame 1", output)
        self.assertIn("P95 12.000 ms", output)

    def test_incomplete_presentation_callbacks(self):
        output = self.report(True, [1, 1.010, 0, None, 1.050, 1.062, 1.9])
        self.assertIn("Frames without a presentation timestamp: 2/6", output)
        self.assertIn("P95 12.000 ms", output)
        self.assertIn("2 consecutive intervals", output)
        self.assertIn("GPU command buffer P95 1.000 ms", output)
        self.assertIn("cadence unavailable", self.report(True, [1, 0, 1.020]))

    def test_bad_timestamps(self):
        self.assertIn("Non-increasing", self.report(True, [1, 1]))


if __name__ == "__main__":
    unittest.main()
