#!/usr/bin/env python3
"""Play Ion Fury and Aftershock in one EDuke32 process using a separate CON module."""
import argparse
import hashlib
import os
import re
import zipfile
from pathlib import Path
import struct
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "dist" / "ion-tour"
MAPS = [f"maps/z{zone}a{area}.map" for zone, count in enumerate([5, 5, 5, 5, 3, 3, 2], 1)
        for area in range(1, count + 1)]
MAPS += [f"maps/dlc/{3*zone+area:02}_{name}_{area}.map"
         for zone, name in enumerate(("city", "race", "canal", "town", "volcano"))
         for area in range(1, 4)]
MAPS.append("maps/dlc/finito.map")
TICKS = 30  # REALGAMETICSPERSEC in duke3d.h


def module(seconds, god=False, renderer=3):
    # EVENT_WORLD runs once per simulation tick, never while a single-player menu is open.
    lines = ["""gamevar ITpos 0 GAMEVAR_NORESET
gamevar ITgoal 0 GAMEVAR_NORESET
gamevar ITticks 0 GAMEVAR_NORESET
gamevar ITjump 0 GAMEVAR_NORESET
gamevar ITserial 0 GAMEVAR_NORESET
gamevar ITmod 0 0
gamevar ITpoll 0 0
gamevar ITmode -1 GAMEVAR_NORESET
gamearray ITcommand 2 GAMEARRAY_INT16
gamearray ITstatus 2 GAMEARRAY_INT16
definequote 15990 ion-jump.bin
definequote 15991 ion-time.bin
definequote 15992 Tour complete - keep playing or quit
definequote 15993 Next map in 3 seconds
definequote 15980 Active renderer - Classic 8-bit
definequote 15983 Active renderer - Polymost
definequote 15984 Active renderer - Polymer
definequote 15985 Tour paused - restore the selected renderer
"""]
    if god:
        lines.append("definequote 15994 God mode on")
    for i in range(1, 45):
        title = f"Ion Fury {i}/28" if i <= 28 else f"Aftershock {i-28}/16"
        lines.append(f"definequote {15900+i} Tour {i}/44 - {title}")
    lines.append(f"""
onevent EVENT_PRELEVEL
    setvar intro_no_replay 1
endevent
onevent EVENT_SCREEN
    ifvare VOLUME EP_DLC1 ifvare LEVEL 19 ifvare curr_screen SCREEN_ASHOCKOUTRO
    {{
        setvar RETURN 1
        return
    }}
endevent

defstate ITwarp
    // startlevel bypasses Ion Fury's normal exit. Invalidate the outgoing
    // wall origins so the destination builds its own on first entry.
    // On a revisit, loadmapstate restores the destination's saved origins.
    for ITmod range NUMWALLS
    {{
        setarray walls_x[ITmod] 0
        setarray walls_y[ITmod] 0
    }}
    // Reset the per-sector flags and Ion Fury's palette cache marker.
    for ITmod range NUMSECTORS setarray tainted[ITmod] 0
    setarray sectpal[8192] 0
    // A timed or manual warp can interrupt a native hub transfer. Its
    // destination tag belongs to the old map and would suppress input.
    ifvarn p_nextlevel -1
    {{
        setvar p_nextlevel -1
        setvar p_nextepisode -1
        setvar p_nextlevel_tag -1
        setvar p_nextlevel_ladder 0
        setvar p_nl_counter 0
    }}
    // startlevel queues the load. A catch-up tick can still run on the
    // outgoing map. Only EVENT_ENTERLEVEL may start the next interval.
    setvar ITpos 0
    ifvarl ITjump 29
    {{
        subvar ITjump 1
        startlevel EP_MAIN ITjump
    }}
    else
    {{
        subvar ITjump 29
        ifvare ITjump 15 setvar ITjump 19
        startlevel EP_DLC1 ITjump
    }}
    setvar ITjump 0
ends

appendevent EVENT_ENTERLEVEL
    {"setu[].god 1" if god else ""}
    setvar ITmode -1
    setvar ITjump 0
    setvar ITpos 0
    ifvare VOLUME EP_MAIN {{ setvarvar ITpos LEVEL addvar ITpos 1 }}
    ifvare VOLUME EP_DLC1
    {{
        setvarvar ITpos LEVEL
        addvar ITpos 29
        ifvare LEVEL 19 setvar ITpos 44
    }}
endevent

appendevent EVENT_WORLD
    ifvarl ITpos 1 return
    ifvarg ITpos 44 return
    // Read the engine's active mode on every tick, including after video changes.
    ifvarvarn ITmode rendmode
    {{
        setvarvar ITmode rendmode
        ifvare ITmode 0 userquote 15980
        ifvare ITmode 3 userquote 15983
        ifvare ITmode 4 userquote 15984
        ifvarn ITmode {renderer} userquote 15985
    }}
    ifvarn ITmode {renderer} return
    ifvare ITgoal 0 setvarvar ITgoal ITpos
    // ITpos follows the player's actual sector. A backtrack must neither
    // bounce the player nor rewind the schedule. Entering the next tour
    // map naturally starts its own interval without reloading it.
    setvarvar ITmod ITgoal
    addvar ITmod 1
    ifvarvare ITpos ITmod ifvarl ITticks {seconds*TICKS}
    {{
        setvarvar ITgoal ITpos
        setvar ITticks 0
    }}
    ifvare ITticks 0
    {{
        setvarvar ITmod ITpos
        addvar ITmod 15900
        userquote ITmod
        {"ife userdef[].god 1 userquote 15994" if god else ""}
    }}
    ifvarl ITticks {seconds*TICKS} addvar ITticks 1
    addvar ITpoll 1
    ifvarg ITpoll 5
    {{
        setvar ITpoll 0
        readarrayfromfile ITcommand 15990
        ifvarvarn ITserial ITcommand[0]
        {{
            setvarvar ITserial ITcommand[0]
            setvarvar ITjump ITcommand[1]
        }}
    }}
    setvarvar ITmod ITticks
    modvar ITmod {TICKS}
    ifvare ITmod 0
    {{
        setarray ITstatus[0] ITpos
        setarray ITstatus[1] ITticks
        writearraytofile ITstatus 15991
    }}
    ifvare ITticks {(seconds-3)*TICKS} ifvarl ITgoal 44 userquote 15993
    ifvare ITticks {seconds*TICKS}
    {{
        ifvare ITgoal 44 userquote 15992
        ifvare ITjump 0 ifvarl ITgoal 44 {{ setvarvar ITjump ITgoal addvar ITjump 1 }}
        addvar ITticks 1
    }}
    ifvare ITjump -1 {{ setvarvar ITjump ITpos subvar ITjump 1 }}
    ifvare ITjump -2 {{ setvarvar ITjump ITpos addvar ITjump 1 }}
    ifvarl ITjump 1 {{ setvar ITjump 0 return }}
    ifvarg ITjump 44 {{ setvar ITjump 0 return }}
    setvarvar ITgoal ITjump
    setvar ITticks 0
    state ITwarp
endevent
""")
    return "\n".join(lines)


HUB_CHECK = """
// Reproduce a native exit from Nukage Nightmare during the timed visit.
// Only the hidden one-second-per-map check loads this fixture.
gamevar ITtestStep 0 GAMEVAR_NORESET
gamevar ITtestX 0 0
gamevar ITqaWall 0 0
gamevar ITqaStale 0 0
definequote 15995 Tour QA movement OK 9
definequote 15996 Tour QA movement OK 11
definequote 15997 Tour QA wall origins OK
definequote 15998 Tour QA stale wall origins

// Check every wall before moving sectors can alter the map. A native
// backtrack with time left restores a visited map and is not a fresh entry.
appendevent EVENT_ENTERLEVEL
    ifvare ITticks 0
    {
        setvar ITqaStale 0
        for ITqaWall range NUMWALLS
        {
            ifn walls_x[ITqaWall] wall[ITqaWall].x addvar ITqaStale 1
            ifn walls_y[ITqaWall] wall[ITqaWall].y addvar ITqaStale 1
        }
        ifvare ITqaStale 0 userquote 15997
        else
        {
            userquote 15998
            addlogvar ITqaStale
        }
    }
endevent

onevent EVENT_WORLD
    ifvare ITpos 10 ifvare ITticks 10 ifvare ITtestStep 0
    {
        setvar ITtestStep 1
        setvar p_nextepisode EP_MAIN
        setvar p_nextlevel 8
        setvar p_nextlevel_tag 9981
        startlevel EP_MAIN 8
        return
    }
    ifvare ITpos 9 ifvare ITtestStep 1 setvar ITtestStep 2
    ifvare ITtestStep 2 ifvarn ITpos 10 ifvarl ITpos 12
    {
        ifvare ITticks 12 getp[myconnectindex].posx ITtestX
        ifvare ITticks 22 ifvare p_nextlevel -1 ifn ITtestX player[myconnectindex].posx
        {
            ifvare ITpos 9 userquote 15995
            ifvare ITpos 11 userquote 15996
        }
    }
endevent

onevent EVENT_PROCESSINPUT
    ifvare ITtestStep 2 ifvarn ITpos 10 ifvarl ITpos 12
        ifvarg ITticks 11 ifvarl ITticks 22 setinput[].fvel -1600
endevent
"""


def current():
    marker = RUNS / "current"
    if not marker.is_file() or not re.fullmatch(r"play-[\w-]+", marker.read_text()):
        raise SystemExit("No tour started")
    session = RUNS / marker.read_text()
    try:
        os.kill(int((session / "pid").read_text()), 0)
    except ProcessLookupError:
        raise SystemExit("The last session has ended")
    profile = session / "Profiles/Aftershock"
    return profile if profile.is_dir() else session


def jump(profile, number):
    # Publish both fields together. Only EVENT_WORLD consumes the request, even during a menu.
    dst = profile / "ion-jump.bin"
    serial, _ = struct.unpack("<hh", dst.read_bytes())
    with tempfile.NamedTemporaryFile(dir=profile, delete=False) as tmp:
        tmp.write(struct.pack("<hh", serial % 32767 + 1, number))
    Path(tmp.name).replace(dst)


def status(profile):
    # The engine rewrites this four-byte snapshot once per second of gameplay.
    for _ in range(5):
        snapshot = profile / "ion-time.bin"
        data = snapshot.read_bytes() if snapshot.exists() else b""
        if len(data) == 4:
            level, ticks = struct.unpack("<hh", data)
            if 1 <= level <= len(MAPS):
                return level, ticks
        time.sleep(0.05)
    return 0, 0


def command(engine, data, session, start, seconds, hidden=False, menu=False, renderer=3, god=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("EDUKE32_", "ION_", "DYLD_", "SDL_"))}
    profile = session
    if engine.suffix == ".app" and not hidden:
        # Use the signed launcher's audio selection and an isolated game profile.
        env["EDUKE32_METAL_BETA_SUPPORT"] = str(session)
        profile = session / "Profiles/Aftershock"
        profile.mkdir(parents=True)
        cmd = [str(engine / "Contents/MacOS/EDuke32 Metal Beta"), "--game-data", str(data / "fury.grp")]
    else:
        if engine.suffix == ".app":
            engine = engine / "Contents/MacOS/eduke32"
        cmd = [str(engine), "-usecwd", "-metal-profile", "-noautoload", "-j", str(data), "-gamegrp", "fury.grp"]
    cmd += ["-nosetup", "-nologo", "-nm", "-mx", "tour.con", "-s2", "-map", MAPS[start-1]]
    if hidden:
        env.update(EDUKE32_METAL_QA_HIDDEN="1", EDUKE32_AUDIO_DISABLED="1",
                   SDL_MAC_BACKGROUND_APP="1", SDL_AUDIODRIVER="dummy")
        if menu:
            env["EDUKE32_METAL_EVIDENCE_MENU"] = "1"
        cmd.append("-ns")
    (profile / "tour.con").write_text(module(seconds, god, renderer))
    (profile / "ion-jump.bin").write_bytes(struct.pack("<hh", 0, 0))
    width, height = (960, 540) if hidden else (1600, 900)
    (profile / "eduke32.cfg").write_text(
        f"[Screen Setup]\nScreenMode = 0\nScreenBPP = 32\nScreenWidth = {width}\nScreenHeight = {height}\n"
        f"MetalRenderer = {renderer}\nMetalUHD = 0\n[Controls]\nUseMouse = 1\n")
    (profile / "autoexec.cfg").write_text(
        'r_vsync 0\nr_maxfps -2\nr_showfps 0\nr_voxels 1\nr_voxels\nbind U norepeat "setvar ITmode -1"\n'
        'bind PgUp norepeat "setvar ITjump -1"\n'
        'bind PgDn norepeat "setvar ITjump -2"\n' + ("cl_autosave 0\n" if hidden else "cl_maxautosaves 2\n"))
    return cmd, env


def run(session, engine, data, start, seconds, hidden=False, menu=False, renderer=3, god=False, check_hub=False):
    cmd, env = command(engine, data, session, start, seconds, hidden, menu, renderer, god)
    if hidden and check_hub:
        with (session / "tour.con").open("a") as script:
            script.write(HUB_CHECK)
    with (session / "tour.log").open("w") as log:
        proc = subprocess.Popen(cmd, cwd=session, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, start_new_session=True)
    (session / "pid").write_text(str(proc.pid))
    return proc


def checked_log(session, proc):
    log = (session / "tour.log").read_text(errors="replace")
    if proc.poll() is not None:
        raise SystemExit("Engine exited during tour\n" + log[-900:])
    for marker in ("ERROR|", "fullscreen=1", "Metal room command:", "ANGLE GLES validation:",
                   "Tour QA stale wall origins", "Tour paused - restore", "Could not build voxel mesh"):
        if marker in log:
            raise SystemExit(next(line for line in log.splitlines() if marker in line))
    return log


def check_backend(log, renderer):
    # Both Polymost paths report rendmode 3. Check what actually drew a frame.
    backend = "direct Metal frame" if renderer == 3 else "Initializing Polymer subsystem"
    for marker in (backend, "no input focus", "Audio output disabled"):
        if marker not in log:
            raise SystemExit(f"Missing tour evidence: {marker}")


def check(engine, data, menu, god=False, renderer=3):
    """Use the same module. Hidden runs never take over the active tour."""
    with tempfile.TemporaryDirectory(prefix="fury-test-") as name:
        session = Path(name)
        proc = run(session, engine, data, 1, 6 if menu else 1, True, menu,
                   renderer=renderer, god=god, check_hub=not menu)
        try:
            deadline = time.monotonic() + 100
            while time.monotonic() < deadline:
                log = checked_log(session, proc)
                if "no input focus" not in log:
                    time.sleep(0.2)
                    continue
                if menu and "opened in-game menu" in log:
                    paused = status(session)
                    jump(session, 41)
                    time.sleep(5)
                    log = checked_log(session, proc)
                    check_backend(log, renderer)
                    if (paused[0] != 1 or not 0 < paused[1] < 180 or status(session) != paused
                            or log.count("Entering: ") != 1):
                        raise SystemExit("Menu did not hold the timer and the jump")
                    print("PASS menu pause", paused)
                    return
                if not menu and "Tour complete" in log:
                    check_backend(log, renderer)
                    steps = [int(n) for n in re.findall(r"Tour (\d+)/44", log)]
                    if steps != list(range(1, 45)) or status(session) != (44, TICKS):
                        raise SystemExit(f"Unexpected tour sequence {steps}")
                    if god and log.count("God mode on") != len(MAPS):
                        raise SystemExit("God mode did not persist across all 44 levels")
                    expected = "Polymer" if renderer == 4 else "Polymost"
                    if (log.count("Entering: ") < len(MAPS)
                            or log.count(f"Active renderer - {expected}") != log.count("Entering: ")):
                        raise SystemExit(f"Missing in-game confirmation of {expected}")
                    print(f"PASS {expected} on every level entry")
                    meshes = re.search(r"Generated 3D meshes for ([1-9]\d*) voxels", log)
                    if not meshes or "'r_voxels' is '1'" not in log:
                        raise SystemExit("Voxel replacements are missing or disabled")
                    print(f"PASS {meshes[1]} voxel meshes with replacements enabled")
                    if log.count("Tour QA wall origins OK") != len(MAPS):
                        raise SystemExit("Missing wall origin checks on one or more maps")
                    print("PASS wall coordinates on all 44 maps")
                    if log.count("Entering: Nukage Nightmare") != 1:
                        raise SystemExit("Unexpected forced return to Nukage Nightmare")
                    if re.findall(r"Tour QA movement OK (\d+)", log) != ["9", "11"]:
                        raise SystemExit("Movement failed after the Nukage Nightmare hub return")
                    print("PASS simulated hub exit 10 -> 9, movement on 9 and 11")
                    jump(session, 12)
                    time.sleep(2)
                    after = checked_log(session, proc)
                    if status(session)[0] not in (12, 13) or after.count("Entering: ") <= log.count("Entering: "):
                        raise SystemExit("Direct jump failed")
                    print("PASS all 44 levels and direct jump")
                    return
                time.sleep(0.25)
            raise SystemExit("Timed out waiting for the tour")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, help="Metal .app or engine executable (default eduke32-qa for --check)")
    parser.add_argument("--data", type=Path, help="Local Aftershock installation directory")
    parser.add_argument("--renderer", choices=("polymost", "polymer"), default="polymost")
    parser.add_argument("--god", action="store_true", help="Enable god mode on entry to each tour level")
    parser.add_argument("--seconds", type=int, default=20)
    parser.add_argument("--start", type=int, choices=range(1, 45), default=1, metavar="1-44")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--jump", type=int, choices=range(1, 45), metavar="1-44")
    action.add_argument("--status", action="store_true")
    action.add_argument("--check", action="store_true", help="Test the pause, sequence and jump in hidden profiles")
    args = parser.parse_args()
    if args.jump:
        jump(current(), args.jump)
        print("Queued", MAPS[args.jump-1])
        return
    if args.status:
        level, ticks = status(current())
        print(f"{level}/44  {MAPS[level-1]}  {ticks//TICKS} s" if level else "Loading")
        return
    if not args.data or not 1 <= args.seconds <= 1000:
        parser.error("Provide --data and a duration between 1 and 1000 seconds.")
    engine = args.engine or ROOT / ("eduke32-qa" if args.check else "eduke32")
    if args.check:
        binary = engine / "Contents/MacOS/eduke32" if engine.suffix == ".app" else engine
        if not binary.is_file() or b"EDUKE32_METAL_QA_HIDDEN" not in binary.read_bytes():
            parser.error("For --check, run ./build-metal.sh --qa and use ./eduke32-qa")
    engine = engine.resolve(strict=True)
    data = args.data.resolve(strict=True)
    if not (data / "fury.grpinfo").is_file() or not zipfile.is_zipfile(data / "fury.grp"):
        parser.error("Expected fury.grp and fury.grpinfo from Ion Fury with Aftershock")
    with zipfile.ZipFile(data / "fury.grp") as grp:
        missing = set(MAPS + ["ashock.def"]) - set(grp.namelist())
        if missing:
            parser.error(f"Missing campaign data including {sorted(missing)[0]}")
    renderer = 4 if args.renderer == "polymer" else 3
    if args.check:
        print("QA engine SHA-256", hashlib.sha256(binary.read_bytes()).hexdigest(), flush=True)
        check(engine, data, True, args.god, renderer)
        check(engine, data, False, args.god, renderer)
        return
    RUNS.mkdir(parents=True, exist_ok=True)
    session = Path(tempfile.mkdtemp(prefix="play-", dir=RUNS))
    proc = run(session, engine, data, args.start, args.seconds,
               renderer=renderer, god=args.god)
    print(session, flush=True)
    for _ in range(120):
        if proc.poll() is not None:
            raise SystemExit(f"Startup failed. See {session / 'tour.log'}")
        if f"Tour {args.start}/44" in (session / "tour.log").read_text(errors="replace"):
            break
        time.sleep(0.1)
    else:
        print("Waiting for the game to start. Check the launcher and tour.log.")
    (RUNS / "current").write_text(session.name)


if __name__ == "__main__":
    main()
