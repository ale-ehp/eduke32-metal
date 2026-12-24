#!/usr/bin/env python3
"""Run the signed engine with fresh QA settings. Use only game data you can access."""
import argparse
import configparser
import filecmp
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import time


def complete_ppm(path, expected=None):
    """Match the P6 header written by writeImage and wait for all RGB bytes."""
    try:
        with path.open("rb") as stream:
            if stream.readline(16) != b"P6\n":
                return False
            width, height = map(int, stream.readline(64).split())
            if expected is not None and (width, height) != expected:
                return False
            if width <= 0 or height <= 0 or stream.readline(16) != b"255\n":
                return False
            return os.fstat(stream.fileno()).st_size == stream.tell() + width * height * 3
    except (FileNotFoundError, ValueError):
        return False


def complete_uhd_capture(output):
    """Check all three files, including engines that wrote depth last."""
    size = (3840, 2160)
    room = output / "metal-room.ppm"
    source = output / "metal-uhd.ppm"
    if not complete_ppm(room) or not complete_ppm(source, size):
        return False
    try:
        if (output / "metal-depth.f32").stat().st_size != size[0] * size[1] * 4:
            return False
    except FileNotFoundError:
        return False
    if complete_ppm(room, size) and not filecmp.cmp(room, source, shallow=False):
        raise SystemExit("Native 4K capture differs from the UHD source")
    return True


def verify_background(log, maxfps, vsync):
    if "Hidden Metal QA window" not in log or "no input focus" not in log:
        raise SystemExit("Engine did not confirm hidden, unfocused operation")
    if "Using CoreAudio " in log:
        raise SystemExit("Background test opened a CoreAudio output")
    if "Audio output disabled for this session." not in log:
        raise SystemExit("Engine did not confirm software audio timing")
    for name, value in (("r_maxfps", maxfps), ("r_vsync", vsync)):
        if f"'{name}' is '{value}'" not in log:
            raise SystemExit(f"Engine did not confirm {name} {value}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="Beta app bundle or standalone engine with sibling runtime")
    parser.add_argument("grp", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--save", type=Path, help="Local Aftershock save for the motion scene")
    parser.add_argument("--feature", choices=("mirror", "replacements"))
    parser.add_argument("--pose", default="28032,39744,-5500,1536,100,313",
                        help="Override the E1L1 evidence camera: x,y,z,yaw,horizon,sector")
    parser.add_argument("--angle", action="store_true", help="Use Polymost via GL4ES/ANGLE")
    parser.add_argument("--trace", action="store_true", help="Capture one native diagnostic GPU frame")
    parser.add_argument("--window", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"),
                        help="Set a window size instead of using the fullscreen desktop")
    parser.add_argument("--background", action="store_true",
                        help="Use a hidden, silent window with no input focus (default 960 by 540)")
    parser.add_argument("--offscreen", action="store_true",
                        help="Measure uncapped native motion in --background using private GPU textures")
    parser.add_argument("--silent", action="store_true", help="Disable music and game sounds")
    parser.add_argument("--vsync", action="store_true", help="Enable VSync for this run")
    parser.add_argument("--maxfps", type=int, default=0, help="Frame cap (30–1000, default 0 disables the limiter)")
    args = parser.parse_args()
    if args.offscreen and (not args.background or args.angle or args.feature or args.vsync or args.maxfps):
        parser.error("--offscreen requires --background native motion without VSync or a frame cap")
    if args.background:
        if args.angle:
            parser.error("ANGLE comparisons require manual capture in a visible window")
        args.silent = True
        args.window = args.window or (960, 540)
    if args.window and (args.window[0] < 640 or args.window[1] < 400):
        parser.error("minimum window size is 640 by 400")
    if args.maxfps != 0 and not 30 <= args.maxfps <= 1000:
        parser.error("--maxfps requires 0 or a value from 30 to 1000")
    if (args.angle or args.trace) and not args.feature:
        parser.error("ANGLE and trace are visual-fixture modes only")
    if args.angle and args.trace:
        parser.error("--trace requires the native Metal renderer")
    if args.feature and args.save:
        parser.error("feature scenes require Duke shareware")
    grp = args.grp.resolve(strict=True)
    binary = (args.app if args.app.is_file() else args.app / "Contents/MacOS/eduke32").resolve(strict=True)
    engine = binary.read_bytes()
    if args.background and b"EDUKE32_METAL_QA_HIDDEN" not in engine:
        parser.error("this engine has no hidden-window support, use 0.1.19 or newer")
    if args.offscreen and b"EDUKE32_METAL_QA_OFFSCREEN" not in engine:
        parser.error("this engine has no offscreen benchmark support")
    output = args.output.resolve()
    output.mkdir(parents=True)
    profile = output / "profile"
    profile.mkdir()
    cfg = configparser.ConfigParser()
    cfg.optionxform = str
    cfg.read(Path(__file__).with_name("qa-default.cfg"))
    screen = cfg["Screen Setup"]
    screen["MetalRenderer"] = "5" if args.angle else "3"
    if args.window:
        screen["ScreenMode"] = "0"
        screen["ScreenWidth"], screen["ScreenHeight"] = map(str, args.window)
    with (profile / "eduke32.cfg").open("w") as config:
        cfg.write(config)
    # EDuke32 treats r_maxfps 0 as 1000 FPS. Only -2 bypasses engineFPSLimit.
    engine_maxfps = -2 if args.maxfps == 0 else args.maxfps
    vsync = int(args.vsync)
    # Query both settings after assignment so boot.log records what the engine accepted.
    (profile / "autoexec.cfg").write_text(
        f"r_vsync {vsync}\nr_maxfps {engine_maxfps}\nr_showfps 1\nr_maxfps\nr_vsync\n"
    )
    env = dict(os.environ)
    for key in list(env):
        if key.startswith(("EDUKE32_METAL_", "ION_", "DYLD_")) or key == "SDL_AUDIODRIVER":
            del env[key]
    if args.background:
        env.update(EDUKE32_METAL_QA_HIDDEN="1", SDL_MAC_BACKGROUND_APP="1", EDUKE32_AUDIO_DISABLED="1")
    if args.offscreen:
        env["EDUKE32_METAL_QA_OFFSCREEN"] = "1"
    params = ["-usecwd", "-metal-profile", "-nosetup", "-noautoload", "-nologo",
              "-j", str(grp.parent), "-gamegrp", grp.name]
    if args.silent:
        params += ["-ns", "-nm"]
    if args.save:
        shutil.copyfile(args.save, profile / "save0001.esv")
        env["ION_LOAD_BENCHMARK_SAVE"] = "1"
    else:
        params += ["-v1", "-l1"]
    if args.feature:
        env["EDUKE32_METAL_QA_CAMERA"] = args.pose
        if args.feature == "replacements":
            subprocess.run(["python3", str(Path(__file__).with_name("make-duke-fixtures.py")), str(profile)], check=True)
            params.extend(("-h", "beta-fixture.def"))
        if not args.angle:
            env["EDUKE32_METAL_OUTPUT"] = str(output)
        if args.trace:
            env.update(MTL_CAPTURE_ENABLED="1", EDUKE32_METAL_CAPTURE="1")
    else:
        env["EDUKE32_METAL_BENCH"] = str(output / "native.csv")
    (output / "build-sha256.txt").write_text(hashlib.sha256(engine).hexdigest() + "\n")

    with (output / "boot.log").open("w") as log:
        p = subprocess.Popen([str(binary), *params], cwd=profile, env=env, stdout=log, stderr=log)
    print(f"QA PID {p.pid}, results {output}", flush=True)
    if args.background:
        print("Hidden QA run. Display timing requires a visible window.", flush=True)
    try:
        deadline = time.monotonic() + 70
        while p.poll() is None and time.monotonic() < deadline:
            if args.angle:
                if "Entered" in (output / "boot.log").read_text(errors="replace") or time.monotonic() >= deadline - 55:
                    # The frame has been presented. Give the screenshot operator time.
                    print("ANGLE comparison running. Press Return after capture.", flush=True)
                    input()
                    break
            elif args.feature:
                image = output / "metal-room.ppm"
                if complete_uhd_capture(output):
                    subprocess.run(["sips", "-s", "format", "png", str(image), "--out", str(output / "game.png")], check=True)
                    break
            else:
                csv = output / "native.csv"
                data = csv.read_bytes() if csv.exists() else b""
                if data.endswith(b"# complete\n"):
                    if args.offscreen and b"# offscreen,1\n" not in data:
                        raise SystemExit("Engine did not confirm offscreen rendering")
                    subprocess.run(["python3", str(Path(__file__).resolve().parents[1] / "metal-motion-report.py"), str(csv)], check=True)
                    break
            time.sleep(0.15)
        else:
            raise SystemExit(f"Test incomplete. See {output / 'boot.log'}")
        if args.background:
            log = (output / "boot.log").read_text(errors="replace")
            verify_background(log, engine_maxfps, vsync)
            if args.offscreen and ("Metal room offscreen" not in log or "Metal room presented" in log
                                   or "Metal room command:" in log):
                raise SystemExit("Offscreen benchmark failed or used the display path")
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


if __name__ == "__main__":
    main()
