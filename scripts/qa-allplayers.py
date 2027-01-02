#!/usr/bin/env python3
"""Check allplayers in Ion Fury using a temporary profile and autosave."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
MODULE = """gamevar QAps 0 0
gamevar QAinit 0 0
gamevar QAenter 0 0
gamevar QAload 0 0
gamevar QAworld 0 0
gamevar QAmode 0 0
gamevar QAtest 0 0
onevent EVENT_INIT
    setvar QAinit 0
    for QAps allplayers addvar QAinit 1
endevent
onevent EVENT_INITCOMPLETE
    addlogvar QAinit
endevent
onevent EVENT_ENTERLEVEL
    setvar QAenter 0
    for QAps allplayers addvar QAenter 1
    addlogvar QAenter
    setvar QAtest 1
endevent
onevent EVENT_LOADGAME
    setvar QAload 0
    for QAps allplayers addvar QAload 1
    addlogvar QAload
    setvar QAtest 2
endevent
onevent EVENT_WORLD
    ifvarg QAtest 0
    {
        setvar QAworld 0
        for QAps allplayers addvar QAworld 1
        addlogvar QAworld
        setvarvar QAmode rendmode
        addlogvar QAmode
        setvar QAtest 0
    }
endevent
"""


def run(engine, data, profile, mode, level, save=None):
    profile.mkdir()
    (profile / "players.con").write_text(MODULE)
    (profile / "eduke32.cfg").write_text(
        "[Screen Setup]\nScreenMode = 0\nScreenBPP = 32\nScreenWidth = 960\nScreenHeight = 540\n"
        f"MetalRenderer = {mode}\nMetalUHD = 0\n")
    (profile / "autoexec.cfg").write_text("r_vsync 0\nr_maxfps 60\ncl_autosave 1\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("EDUKE32_", "ION_", "SDL_", "DYLD_"))}
    env.update(SDL_MAC_BACKGROUND_APP="1", SDL_AUDIODRIVER="dummy", EDUKE32_AUDIO_DISABLED="1",
               EDUKE32_METAL_QA_HIDDEN="1", EDUKE32_METAL_QA_OFFSCREEN="1")
    cmd = [engine, "-usecwd", "-metal-profile", "-nosetup", "-noautoload", "-nologo", "-j", data,
           "-gamegrp", "fury.grp", "-ns", "-nm", "-mx", "players.con"]
    if save:
        shutil.copyfile(save, profile / "save0001.esv")
        env["ION_LOAD_BENCHMARK_SAVE"] = "1"
    else:
        cmd.extend(["-map", level])
    log = profile / "game.log"
    with log.open("wb") as stream:
        proc = subprocess.Popen(cmd, cwd=profile, env=env, stdout=stream, stderr=subprocess.STDOUT)
    try:
        until = time.monotonic() + 30
        while proc.poll() is None and time.monotonic() < until:
            time.sleep(0.1)
            text = log.read_text(errors="replace")
            if "addlog QAmode" not in text:
                continue
            if save and "ION BENCH SAVE loaded:" in text:
                break
            if not save and (profile / "save0000.esv").is_file() and ("Game Saved" in text or "Saved:" in text):
                break
        else:
            raise SystemExit(f"Session failed in {profile.name}\n{log.read_text(errors='replace')[-1000:]}")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    backend = "direct Metal frame" if mode == 3 else "Initializing Polymer subsystem"
    if not save and f"Using level: '/{level}'" not in text:
        raise SystemExit(f"Wrong level in {profile.name}")
    if backend not in text or "no input focus" not in text or "Including: players.con" not in text or any(
            error in text for error in ("ERROR|", "Metal room command:", "ANGLE GLES validation:")):
        details = [line for line in text.splitlines() if any(
            term in line for term in ("ERROR|", "Metal room command:", "ANGLE GLES validation:",
                                     "no input focus", "Including: players.con", backend))]
        raise SystemExit(f"Invalid test session in {profile.name}\n" + "\n".join(details))
    counts = re.findall(r"addlog QA(\w+) = (-?\d+)", text)
    if len(counts) != 4 or len(dict(counts)) != 4:
        raise SystemExit(f"Unexpected events in {profile.name}: {counts}")
    return {key: int(value) for key, value in counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Local Ion Fury folder containing fury.grp and fury.grpinfo")
    parser.add_argument("--engine", type=Path, default=ROOT / "eduke32-qa")
    parser.add_argument("--before", type=Path, help="Also reproduce the two failures with b48c8fd1e QA")
    parser.add_argument("--map", default="maps/z3a4.map",
                        choices=("maps/z3a4.map", "maps/arrange/z3a4.map", "maps/dlc/10_town_1.map"))
    args = parser.parse_args()
    engines = [("candidate", args.engine.resolve())]
    if args.before:
        engines.insert(0, ("before", args.before.resolve()))
    for _, engine in engines:
        if not engine.is_file() or b"EDUKE32_METAL_QA_HIDDEN" not in engine.read_bytes():
            parser.error("Build a hidden-window QA engine with ./build-metal.sh --qa")
    with tempfile.TemporaryDirectory(prefix="fury-players-") as tmp:
        folder = Path(tmp)
        data = folder / "data"
        data.mkdir()
        for name in ("fury.grp", "fury.grpinfo"):
            (data / name).symlink_to((args.data / name).resolve(strict=True))
        for mode, renderer in ((3, "Polymost"), (4, "Polymer")):
            save = None
            for label, engine in engines:
                profile = folder / f"{label}-{mode}"
                start = run(engine, data, profile, mode, args.map)
                if save is None:
                    save = profile / "save0000.esv"
                load = run(engine, data, folder / f"{label}-{mode}-load", mode, args.map, save)
                init, loaded = (0, 16) if label == "before" else (1, 1)
                if start != dict(init=init, enter=1, world=1, mode=mode) or (
                        load != dict(init=init, load=loaded, world=loaded, mode=mode)):
                    raise SystemExit(f"{label} {renderer}: start {start}, reload {load}")
                print(f"PASS {label} {renderer} {args.map} · start {start} · reload {load}", flush=True)


if __name__ == "__main__":
    main()
