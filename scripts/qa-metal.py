#!/usr/bin/env python3
"""Run an opt-in QA engine with a fresh profile and local game data."""
import argparse
import configparser
import csv
import filecmp
import hashlib
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import time


RENDERERS = {"classic": (0, 8), "polymost": (3, 32), "polymer": (4, 32)}


# The compatibility profile selects GL4ES via mode 5. Both Polymost paths
# report renderer 3. Keep the standard three-renderer rotation unchanged.
COMPARISON_PROFILES = {**RENDERERS, "polymost-angle": (5, 32)}
AFTERSHOCK_TOWN = "maps/dlc/10_town_1.map"


def report_comparison(data, name):
    rows = list(csv.DictReader(line for line in data.decode().splitlines() if not line.startswith("#")))
    if len(rows) != 1:
        raise SystemExit("Expected one renderer comparison")
    try:
        row = {k: int(v) for k, v in rows[0].items()}
    except (TypeError, ValueError):
        raise SystemExit("Invalid renderer comparison values")
    if set(row) != set("renderer bpp width height frames elapsed_ns x0 y0 x1 y1 maxfps vsync".split()):
        raise SystemExit("Invalid renderer comparison columns")
    expected = RENDERERS["polymost" if name == "polymost-angle" else name]
    if (row["renderer"], row["bpp"]) != expected or (row["width"], row["height"]) != (3840, 2160):
        raise SystemExit("Unexpected renderer, color depth or internal resolution")
    if row["maxfps"] != -2 or row["vsync"] != 0:
        raise SystemExit("Renderer comparison requires uncapped motion with VSync off")
    moved = (row["x0"], row["y0"]) != (row["x1"], row["y1"])
    if not moved or row["frames"] <= 0 or row["elapsed_ns"] < 5_000_000_000:
        raise SystemExit("Incomplete renderer motion")
    seconds = row["elapsed_ns"] / 1e9
    print(f"{name} 4K offscreen: {row['frames']} frames / {seconds:.6f} s, {row['frames'] / seconds:.2f} FPS")
    return row


def input_identity(args):
    """Track changes to the GRP, any adjacent group definition and the original save."""
    grp = args.grp.resolve(strict=True)
    result = []
    for path in (grp, grp.with_suffix(".grpinfo"), args.save):
        if not path or not path.is_file():
            result.append(None)
            continue
        info = path.stat()
        result.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
    return result


def compare_series(args, parser):
    """Keep the original three-way rotation or run six order-balanced Polymost pairs."""
    output = args.output.resolve()
    output.mkdir(parents=True)
    paired = args.compare_renderer == "polymost-pair"
    modes = ["polymost", "polymost-angle"] if paired else list(RENDERERS)
    rounds = 6 if paired else len(modes)
    rates = {name: [] for name in modes}
    identity = None
    inputs = input_identity(args)
    with (output / "comparisons.csv").open("x", newline="") as stream:
        for index in range(rounds):
            first = index % len(modes)
            for name in modes[first:] + modes[:first]:
                job = argparse.Namespace(**vars(args))
                job.compare_renderer = name
                with tempfile.TemporaryDirectory(dir=output) as temp:
                    job.output = Path(temp) / "run"
                    try:
                        row = run_one(job, parser)
                    except SystemExit as error:
                        log = job.output / "boot.log"
                        if log.is_file():
                            saved = output / "failed.log"
                            shutil.copyfile(log, saved)
                            raise SystemExit(str(error).replace(str(log), str(saved))) from None
                        raise
                    sha = (job.output / "build-sha256.txt").read_text().strip()
                if inputs != input_identity(args):
                    raise SystemExit("Game data or save changed during comparison")
                current = sha, row["x0"], row["y0"]
                if identity is None:
                    identity = current
                    writer = csv.DictWriter(stream, fieldnames=["mode", "run", "engine_sha256", "fps", *row])
                    writer.writeheader()
                elif identity != current:
                    raise SystemExit("Engine or start position changed during comparison")
                fps = row["frames"] * 1e9 / row["elapsed_ns"]
                rates[name].append(fps)
                writer.writerow(dict(row, mode=name, run=index + 1, engine_sha256=sha, fps=f"{fps:.3f}"))
                stream.flush()
    for name in modes:
        print(f"{name} 4K median {statistics.median(rates[name]):.2f} FPS "
              f"(range {min(rates[name]):.2f}–{max(rates[name]):.2f}, n={len(rates[name])})")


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
    parser.add_argument("app", type=Path, help="./eduke32-qa or a QA-capable archived app such as 0.1.21")
    parser.add_argument("grp", type=Path)
    parser.add_argument("output", type=Path)
    scene = parser.add_mutually_exclusive_group()
    scene.add_argument("--save", type=Path, help="Local Aftershock save for the motion scene")
    scene.add_argument("--aftershock-town", action="store_true",
                       help="Start a renderer comparison at the Aftershock 10_town_1 map spawn")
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
                        help="Measure uncapped motion in --background without the display")
    parser.add_argument("--compare-renderer", choices=[*COMPARISON_PROFILES, "all", "polymost-pair"],
                        help="Measure completed 4K frames. 'all' runs three rounds. "
                             "'polymost-pair' alternates native and ANGLE first across six pairs.")
    parser.add_argument("--silent", action="store_true", help="Disable music and game sounds")
    parser.add_argument("--vsync", action="store_true", help="Enable VSync for this run")
    parser.add_argument("--maxfps", type=int, default=0, help="Frame cap (30–1000, default 0 disables the limiter)")
    args = parser.parse_args()
    if args.aftershock_town and not args.compare_renderer:
        parser.error("--aftershock-town requires --compare-renderer")
    if args.compare_renderer:
        if not args.offscreen or (args.window and args.window != [3840, 2160]):
            parser.error("--compare-renderer requires --offscreen at 3840 by 2160")
        args.window = (3840, 2160)
    if args.offscreen and (not args.background or args.angle or args.feature or args.vsync or args.maxfps):
        parser.error("--offscreen requires --background motion without VSync or a frame cap")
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
    if args.compare_renderer in ("all", "polymost-pair"):
        return compare_series(args, parser)
    return run_one(args, parser)


def run_one(args, parser):
    grp = args.grp.resolve(strict=True)
    binary = (args.app if args.app.is_file() else args.app / "Contents/MacOS/eduke32").resolve(strict=True)
    engine = binary.read_bytes()
    if b"EDUKE32_METAL_QA_HIDDEN" not in engine:
        parser.error("this engine has no hidden-window support or QA controls. "
                     "Run ./build-metal.sh --qa and use ./eduke32-qa")
    if args.offscreen and b"EDUKE32_METAL_QA_OFFSCREEN" not in engine:
        parser.error("this engine has no offscreen benchmark support")
    if args.compare_renderer and b"EDUKE32_METAL_QA_COMPARE" not in engine:
        parser.error("this engine has no renderer comparison support")
    output = args.output.resolve()
    output.mkdir(parents=True)
    profile = output / "profile"
    profile.mkdir()
    cfg = configparser.ConfigParser()
    cfg.optionxform = str
    cfg.read(Path(__file__).with_name("qa-default.cfg"))
    screen = cfg["Screen Setup"]
    screen["MetalRenderer"] = "5" if args.angle else "3"
    if args.compare_renderer:
        screen["MetalRenderer"], screen["ScreenBPP"] = map(str, COMPARISON_PROFILES[args.compare_renderer])
    if args.window:
        screen["ScreenMode"] = "0"
        screen["ScreenWidth"], screen["ScreenHeight"] = map(str, args.window)
    with (profile / "eduke32.cfg").open("w") as config:
        cfg.write(config)
    # EDuke32 treats r_maxfps 0 as 1000 FPS. Only -2 bypasses engineFPSLimit.
    engine_maxfps = -2 if args.maxfps == 0 else args.maxfps
    vsync = int(args.vsync)
    # Query both settings after assignment so boot.log records what the engine accepted.
    commands = f"r_vsync {vsync}\nr_maxfps {engine_maxfps}\nr_showfps 1\nr_maxfps\nr_vsync\n"
    if args.compare_renderer in ("polymost", "polymost-angle"):
        commands += "r_texfilter\n"
    (profile / "autoexec.cfg").write_text(commands)
    env = dict(os.environ)
    for key in list(env):
        if key.startswith(("EDUKE32_METAL_", "ION_", "DYLD_")) or key == "SDL_AUDIODRIVER":
            del env[key]
    if args.background:
        env.update(EDUKE32_METAL_QA_HIDDEN="1", SDL_MAC_BACKGROUND_APP="1", EDUKE32_AUDIO_DISABLED="1")
    if args.offscreen:
        env["EDUKE32_METAL_QA_OFFSCREEN"] = "1"
    if args.compare_renderer:
        env["EDUKE32_METAL_QA_COMPARE"] = "1"
    params = ["-usecwd", "-metal-profile", "-nosetup", "-noautoload", "-nologo",
              "-j", str(grp.parent), "-gamegrp", grp.name]
    if args.silent:
        params += ["-ns", "-nm"]
    if args.save:
        shutil.copyfile(args.save, profile / "save0001.esv")
        env["ION_LOAD_BENCHMARK_SAVE"] = "1"
    elif args.aftershock_town:
        params += ["-map", AFTERSHOCK_TOWN]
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
        results = output / ("renderer.csv" if args.compare_renderer else "native.csv")
        env["EDUKE32_METAL_BENCH"] = str(results)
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
                data = results.read_bytes() if results.exists() else b""
                if data.endswith(b"# complete\n"):
                    if args.compare_renderer:
                        comparison = report_comparison(data, args.compare_renderer)
                        break
                    if args.offscreen and b"# offscreen,1\n" not in data:
                        raise SystemExit("Engine did not confirm offscreen rendering")
                    subprocess.run(["python3", str(Path(__file__).resolve().parents[1] / "metal-motion-report.py"), str(results)], check=True)
                    break
            time.sleep(0.15)
        else:
            raise SystemExit(f"Test incomplete. See {output / 'boot.log'}")
        if args.background:
            log = (output / "boot.log").read_text(errors="replace")
            verify_background(log, engine_maxfps, vsync)
            marker = ("EDuke32 QA EGL pbuffer 3840x2160" if args.compare_renderer in ("classic", "polymer", "polymost-angle")
                      else "Metal room offscreen")
            if args.compare_renderer == "polymost-angle" and "GL4ES using ANGLE" not in log:
                raise SystemExit("Engine did not confirm Polymost via GL4ES and ANGLE")
            # Both paths report renderer 3, and even the native path initializes ANGLE.
            if args.compare_renderer in ("polymost", "polymost-angle") and (
                    "Metal room offscreen" in log and "EDuke32 QA EGL pbuffer 3840x2160" in log):
                raise SystemExit("Ambiguous Polymost target: native and EGL outputs both active")
            if args.offscreen and (marker not in log or "Metal room presented" in log or "Metal room command:" in log):
                raise SystemExit("Offscreen benchmark failed or used the display path")
            if args.compare_renderer:
                if args.aftershock_town and f"Using level: '/{AFTERSHOCK_TOWN}'" not in log:
                    raise SystemExit("Engine did not load the requested Aftershock map")
                if args.compare_renderer in ("polymost", "polymost-angle") and "'r_texfilter' is '0'" not in log:
                    raise SystemExit("Engine did not confirm r_texfilter 0")
                if args.save and "ION BENCH SAVE loaded:" not in log:
                    raise SystemExit("Benchmark save was not loaded")
                if "ANGLE GLES validation:" in log or "ERROR|" in log:
                    raise SystemExit("Renderer comparison logged an error")
                return comparison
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
