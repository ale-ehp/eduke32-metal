#!/usr/bin/env python3
"""Run the signed engine with fresh QA settings. Use only game data you can access."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import time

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
args = parser.parse_args()
if (args.angle or args.trace) and not args.feature:
    parser.error("ANGLE and trace are visual-fixture modes only")
if args.feature and args.save:
    parser.error("feature scenes require Duke shareware")
grp = args.grp.resolve(strict=True)
binary = (args.app if args.app.is_file() else args.app / "Contents/MacOS/eduke32").resolve(strict=True)
output = args.output.resolve()
output.mkdir(parents=True)
profile = output / "profile"
profile.mkdir()
shutil.copyfile(Path(__file__).with_name("qa-default.cfg"), profile / "eduke32.cfg")
(profile / "autoexec.cfg").write_text("r_vsync 0\nr_maxfps 0\nr_showfps 1\n")
env = dict(os.environ)
for key in list(env):
    if key.startswith(("EDUKE32_METAL_", "ION_", "DYLD_")) or key == "SDL_AUDIODRIVER":
        del env[key]
params = ["-usecwd", "-metal" if args.angle else "-metal-direct",
          "-metal-uhd", "-nosetup", "-noautoload", "-nologo", "-j", str(grp.parent), "-gamegrp", grp.name]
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
(output / "build-sha256.txt").write_text(hashlib.sha256(binary.read_bytes()).hexdigest() + "\n")

with (output / "boot.log").open("w") as log:
    p = subprocess.Popen([str(binary), *params], cwd=profile, env=env, stdout=log, stderr=log)
print(f"QA PID {p.pid}, results {output}", flush=True)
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
            if image.exists() and image.stat().st_size >= 3440 * 1440 * 3:
                subprocess.run(["sips", "-s", "format", "png", str(image), "--out", str(output / "game.png")], check=True)
                break
        else:
            csv = output / "native.csv"
            if csv.exists() and csv.read_bytes().endswith(b"# complete\n"):
                subprocess.run(["python3", str(Path(__file__).resolve().parents[1] / "metal-motion-report.py"), str(csv)], check=True)
                break
        time.sleep(0.15)
    else:
        raise SystemExit(f"Test incomplete. See {output / 'boot.log'}")
finally:
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
