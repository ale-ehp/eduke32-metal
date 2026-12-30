#!/usr/bin/env python3
"""Play a full or outdoor tour of a local Atomic GRP, first in native Polymost, then Polymer."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "atomic-tour"
MODES = {3: "Polymost", 4: "Polymer"}
TICK_RATE = 30
MAPS = [(ep, level) for ep, count in enumerate([8, 11, 11, 11], 1)
        for level in range(1, count + 1)]


# Original starts where they already face open sky. Other entries use
# (sector, x, y, angle) in the verified Atomic 1.4 maps. Z is sampled at entry.
OUTDOORS = {
    (1, 1): (255, 10752, 50176, 1420),
    (1, 2): (239, -8704, 18432, 1960),
    (1, 3): (458, 21120, 15744, 176),
    (1, 4): (527, 14976, 27136, 1792),
    (1, 5): (114, 27136, 43904, 790),
    (1, 6): (319, 15104, 14720, 1536),
    (2, 8): (565, -44544, -15872, 1520),
    (3, 1): (321, 11904, -29184, 448),
    (3, 2): (138, 2560, 23744, 1584),
    (3, 3): (151, 25600, -43392, 1880),
    (3, 4): (181, 47872, -48640, 818),
    (3, 5): None,
    (3, 7): (83, -31104, -17152, 1890),
    (3, 8): (168, 49152, -46592, 1340),
    (3, 9): (12, -2048, 17408, 86),
    (3, 11): (167, -36160, 10496, 370),
    (4, 1): (453, -1792, 19968, 66),
    (4, 2): (286, 42752, 37888, 1460),
    (4, 3): (255, -11776, 30080, 1792),
    (4, 4): (162, 24640, -40448, 1250),
    (4, 5): (403, 16640, -28160, 1380),
    (4, 6): (284, 16640, 42496, 1824),
    (4, 7): None,
    (4, 8): (341, 22016, -26112, 1140),
    (4, 9): (453, 24192, 5632, 430),
    (4, 11): (408, -23424, 17152, 1140),
}


def route_code(maps):
    entries, jumps = [], []
    for index, (ep, lv) in enumerate(maps, 1):
        entries.append(f"ifvare VOLUME {ep-1} ifvare LEVEL {lv-1} setvar ATpos {index}")
        jumps.append(f"ifvare ATjump {index} {{ setvar ATep {ep-1} setvar ATlv {lv-1} }}")
        if maps is OUTDOORS and maps[ep, lv]:
            sector, x, y, angle = maps[ep, lv]
            entries.append(f"ifvare ATpos {index} {{ setvar ATsec {sector} setvar ATx {x} "
                           f"setvar ATy {y} setvar ATang {angle} state ATplace }}")
    return "\n    ".join(entries), "\n    ".join(jumps)


PLACE = """
defstate ATplace
    getflorzofslope ATsec ATx ATy ATz
    changespritesect THISACTOR ATsec
    setsprite THISACTOR ATx ATy ATz
    subvar ATz 9728
    setp[myconnectindex].cursectnum ATsec
    setp[myconnectindex].posx ATx
    setp[myconnectindex].posy ATy
    setp[myconnectindex].posz ATz
    setp[myconnectindex].oposx ATx
    setp[myconnectindex].oposy ATy
    setp[myconnectindex].oposz ATz
    setp[myconnectindex].bobposx ATx
    setp[myconnectindex].bobposy ATy
    setp[myconnectindex].ang ATang
    setp[myconnectindex].oang ATang
ends
"""

CHECK_SKY = """
        getp[myconnectindex].cursectnum ATsec
        ifvarl ATsec 0 { echo 15913 return }
        getsector[ATsec].ceilingstat ATn
        andvar ATn 1
        ifvare ATn 1 echo 15911
        else echo 15913
"""


def verify(grp):
    with grp.open("rb") as f:
        header = f.read(16)
        if len(header) != 16:
            raise ValueError("Incomplete GRP header")
        magic, count = struct.unpack("<12sI", header)
        if magic != b"KenSilverman" or not 1 <= count <= 65535:
            raise ValueError("Expected the original DUKE3D.GRP")
        index = f.read(16 * count)
        if len(index) != 16 * count:
            raise ValueError("Incomplete GRP directory")
        entries = list(struct.iter_unpack("<12sI", index))
        files = {name.rstrip(b"\0").upper() for name, size in entries if size}
        if sum(size for _, size in entries) > grp.stat().st_size - f.tell():
            raise ValueError("Incomplete GRP data")
    for ep, level in MAPS:
        if f"E{ep}L{level}.MAP".encode() not in files:
            raise ValueError(f"Missing E{ep}L{level}.MAP in {grp}")


def module(mode, ticks, wait, maps=MAPS, noclip=False):
    count = len(maps)
    entries, jumps = route_code(maps)
    # EVENT_WORLD stops while a single-player menu is open. startlevel queues
    # a transfer, so only EVENT_ENTERLEVEL may arm the next interval.
    names = "\n".join(f"definequote {15800+i} {MODES[mode]}  {i}/{count}  E{ep}L{level}"
                      for i, (ep, level) in enumerate(maps, 1))
    done = ("Polymost complete - switching to Polymer" if mode == 3 else
            "Tour complete - keep playing or quit")
    return f"""gamevar ATpos 0 GAMEVAR_NORESET
gamevar ATticks 0 GAMEVAR_NORESET
gamevar ATgo {int(not wait)} GAMEVAR_NORESET
gamevar ATjump 0 GAMEVAR_NORESET
gamevar ATmark 0 GAMEVAR_NORESET
gamevar ATmode -1 GAMEVAR_NORESET
gamevar ATn 0 0
gamevar ATep 0 0
gamevar ATlv 0 0
gamevar ATx 0 0
gamevar ATy 0 0
gamevar ATz 0 0
gamevar ATang 0 0
gamevar ATsec 0 0
gamearray ATstate 3 GAMEARRAY_INT16
definequote 15900 atomic-time.bin
definequote 15901 Move or press G to start
definequote 15902 K marks a location - Esc pauses
definequote 15903 Next map in 3 seconds
definequote 15904 {done}
definequote 15905 Tour paused - restore {MODES[mode]}
definequote 15906 Location marked
definequote 15907 ATMARK %d %d %d %d %d %d %d
definequote 15908 ATMARK
definequote 15909 God mode on
definequote 15910 Noclip on - J for jetpack
definequote 15911 ATSKY open
definequote 15912 ATCLIP on
definequote 15913 ATSKY failed
definequote 15914 ATJETPACK ready
{names}
{PLACE if maps is OUTDOORS else ""}

defstate ATsave
    setarray ATstate[0] ATpos
    setarray ATstate[1] ATticks
    setarray ATstate[2] rendmode
    writearraytofile ATstate 15900
ends

appendevent EVENT_ENTERLEVEL
    setu[].god 1
    {"setu[].clipping 1" if noclip else ""}
    {"setp[myconnectindex].jetpack_amount 1600" if noclip else ""}
    setvar ATmode -1
    setvar ATjump 0
    setvar ATticks 0
    setvar ATpos 0
    {entries}
endevent

appendevent EVENT_WORLD
    ifvarl ATpos 1 return
    ifvarg ATpos {count} return
    ifvarvarn ATmode rendmode
    {{
        {CHECK_SKY if maps is OUTDOORS else ""}
        {"ife userdef[].clipping 1 echo 15912" if noclip else ""}
        {"ifg player[myconnectindex].jetpack_amount 0 echo 15914" if noclip else ""}
        setvarvar ATmode rendmode
        state ATsave
        ifvarn ATmode {mode} userquote 15905
        else
        {{
            setvarvar ATn ATpos
            addvar ATn 15800
            userquote ATn
            ifvare ATpos 1
            {{
                ife userdef[].god 1 userquote 15909
                {"ife userdef[].clipping 1 userquote 15910" if noclip else ""}
                userquote 15902
                ifvare ATgo 0 userquote 15901
            }}
        }}
    }}
    ifvarn ATmode {mode} return
    ifvare ATmark 1
    {{
        setvar ATmark 0
        getp[myconnectindex].posx ATx
        getp[myconnectindex].posy ATy
        getp[myconnectindex].posz ATz
        getp[myconnectindex].ang ATang
        getp[myconnectindex].cursectnum ATsec
        qsprintf 15908 15907 ATpos ATticks ATx ATy ATz ATang ATsec
        echo 15908
        userquote 15906
    }}
    ifvare ATgo 0
    {{
        getinput[myconnectindex].fvel ATn
        ifvarn ATn 0 setvar ATgo 1
        getinput[myconnectindex].svel ATn
        ifvarn ATn 0 setvar ATgo 1
        ifvarn ATjump 0 setvar ATgo 1
        ifvare ATgo 0 return
    }}
    ifvarl ATticks {ticks}
    {{
        addvar ATticks 1
        setvarvar ATn ATticks
        modvar ATn {TICK_RATE}
        ifvare ATn 0 state ATsave
        ifvare ATticks {ticks - 3*TICK_RATE} ifvarl ATpos {count} userquote 15903
        ifvare ATticks {ticks}
        {{
            state ATsave
            ifvare ATpos {count} {{ userquote 15904 return }}
            setvar ATjump 1
        }}
    }}
    ifvare ATjump 0 return
    ifvare ATjump 2 setvar ATjump 0
    addvarvar ATjump ATpos
    ifvarl ATjump 1 setvar ATjump 1
    ifvarg ATjump {count} setvar ATjump {count}
    {jumps}
    setvar ATpos 0
    setvar ATjump 0
    startlevel ATep ATlv
endevent
"""


def read_state(folder):
    try:
        return struct.unpack("<hhh", (folder / "atomic-time.bin").read_bytes())
    except (FileNotFoundError, struct.error):
        return 0, 0, 0


def launch(app, grp, run, mode, ticks, start, hidden, wait, maps=MAPS, noclip=False):
    folder = run / MODES[mode]
    folder.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("EDUKE32_", "ION_", "DYLD_", "SDL_"))}
    if hidden:
        profile = folder
        env.update(EDUKE32_METAL_QA_HIDDEN="1", EDUKE32_AUDIO_DISABLED="1",
                   SDL_MAC_BACKGROUND_APP="1", SDL_AUDIODRIVER="dummy")
        engine = app if app.is_file() else app / "Contents/MacOS/eduke32"
        cmd = [str(engine), "-usecwd", "-metal-profile",
               "-noautoload", "-j", str(grp.parent), "-gamegrp", grp.name, "-ns"]
    else:
        env["EDUKE32_METAL_BETA_SUPPORT"] = str(folder)
        profile = folder / "Profiles/DukeNukem3D"
        profile.mkdir(parents=True)
        cmd = [str(app / "Contents/MacOS/EDuke32 Metal Beta"), "--game-data", str(grp)]
    ep, lv = list(maps)[start-1]
    cmd += ["-nosetup", "-nologo", "-nm", "-mx", "atomic.con", "-s2", f"-v{ep}", f"-l{lv}"]
    (profile / "atomic.con").write_text(module(mode, ticks, wait, maps, noclip))
    w, h = (960, 540) if hidden else (1600, 900)
    (profile / "eduke32.cfg").write_text(
        f"[Screen Setup]\nScreenMode = 0\nScreenBPP = 32\nScreenWidth = {w}\nScreenHeight = {h}\n"
        f"MetalRenderer = {mode}\nMetalUHD = 0\n[Controls]\nUseMouse = 1\n")
    (profile / "autoexec.cfg").write_text(
        'r_vsync 0\nr_maxfps -2\nr_showfps 0\ncl_autosave 0\n'
        'bind J norepeat "gamefunc_Jetpack"\n'
        'bind G norepeat "setvar ATgo 1"\nbind K norepeat "setvar ATmark 1"\n'
        'bind U norepeat "setvar ATmode -1"\nbind PgUp norepeat "setvar ATjump -1"\n'
        'bind PgDn norepeat "setvar ATjump 1"\nbind B norepeat "setvar ATjump 2"\n')
    log = folder / "tour.log"
    with log.open("w") as fp:
        p = subprocess.Popen(cmd, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                             stdout=fp, stderr=subprocess.STDOUT)
    (folder / "pid").write_text(str(p.pid))
    return p, profile, log


def stop(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=4)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def run_tour(args, run):
    maps = OUTDOORS if args.outdoors else MAPS
    route = list(maps)
    hidden = args.check
    ticks = 8 if hidden else args.seconds * TICK_RATE
    modes = (3, 4) if not args.polymer_only else (4,)
    markers = run / "markers.csv"
    markers.write_text("renderer,map,seconds,x,y,z,angle,sector\n")
    for mode in modes:
        start = args.start if mode == modes[0] else 1
        wait = not hidden and mode == modes[0]
        p, profile, log = launch(args.app, args.grp, run, mode, ticks, start, hidden, wait, maps, args.noclip)
        deadline = time.monotonic() + 100
        seen = 0
        finished = False
        try:
            print(MODES[mode], p.pid, flush=True)
            with log.open(errors="replace") as stream:
                while True:
                    line = stream.readline()
                    if line:
                        m = re.search(r"ATMARK ((?:-?\d+ ){6}-?\d+)", line)
                        if m:
                            idx, t, *coords = map(int, m[1].split())
                            ep, lv = route[idx-1]
                            with markers.open("a") as out:
                                print(MODES[mode], f"E{ep}L{lv}", f"{t/TICK_RATE:.2f}", *coords, sep=",", file=out)
                        continue
                    if p.poll() is not None:
                        if hidden:
                            raise RuntimeError(f"Early exit, see {log}")
                        return
                    idx, elapsed, renderer = read_state(profile)
                    if idx and idx != seen:
                        seen = idx
                        print(time.strftime("%T"), MODES[mode], idx, flush=True)
                    if idx == len(route) and elapsed == ticks and renderer == mode:
                        if hidden or mode == 3:
                            break
                        # Leave the last map playable and keep accepting anomaly markers.
                        if not finished:
                            print("Tour complete", flush=True)
                            finished = True
                    if hidden and time.monotonic() > deadline:
                        raise RuntimeError(f"Timed out, see {log}")
                    time.sleep(.08)
            if hidden:
                text = log.read_text(errors="replace")
                order = re.findall(rf"{MODES[mode]}  (\d+)/{len(route)}  E(\d+)L(\d+)", text)
                expected = [(str(i), str(e), str(l)) for i, (e, l) in enumerate(route, 1) if i >= start]
                if args.outdoors and ("ATSKY failed" in text or text.count("ATSKY open") != len(expected)):
                    raise RuntimeError(f"Expected open sky at every start, see {log}")
                if args.noclip and text.count("ATCLIP on") != len(expected):
                    raise RuntimeError(f"Noclip not set at every entry, see {log}")
                if args.noclip and text.count("ATJETPACK ready") != len(expected):
                    raise RuntimeError(f"No jetpack on entry, see {log}")
                backend = "direct Metal frame" if mode == 3 else "Initializing Polymer subsystem"
                if not all(token in text for token in (backend, "no input focus", "Audio output disabled")):
                    raise RuntimeError(f"Incorrect backend, window or audio mode, see {log}")
                if order != expected or any(msg in text for msg in ("ERROR|", "Tour paused", "ANGLE GLES validation:")):
                    raise RuntimeError(f"Invalid order or runtime errors, see {log}")
                print(f"PASS {MODES[mode]}: {len(order)} maps", flush=True)
        finally:
            if hidden or mode == 3:
                stop(p)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grp", type=Path, required=True)
    parser.add_argument("--app", type=Path, required=True, help="Mac app or ./eduke32-qa for --check")
    parser.add_argument("--outdoors", action="store_true", help="Visit outdoor areas in Atomic 1.4")
    parser.add_argument("--noclip", action="store_true", help="Enable noclip and supply a jetpack at each map start")
    parser.add_argument("--check", action="store_true", help="Hidden accelerated verification")
    parser.add_argument("--start", type=int, default=1, choices=range(1, 42), metavar="1-41")
    parser.add_argument("--polymer-only", action="store_true")
    parser.add_argument("--seconds", type=int, default=20)
    args = parser.parse_args()
    args.grp = args.grp.resolve(strict=True)
    args.app = args.app.resolve(strict=True)
    if not args.check and not args.app.is_dir():
        parser.error("The interactive tour requires the Mac app")
    engine = args.app if args.app.is_file() else args.app / "Contents/MacOS/eduke32"
    if not engine.is_file():
        parser.error("Missing EDuke32 engine")
    if args.check and b"EDUKE32_METAL_QA_HIDDEN" not in engine.read_bytes():
        parser.error("For --check, run ./build-metal.sh --qa and pass --app ./eduke32-qa")
    try:
        verify(args.grp)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.outdoors:
        if zlib.crc32(args.grp.read_bytes()) != 0xf514a6ac:
            parser.error("The outdoor starts are for the Atomic 1.4 archive.")
        if args.start > len(OUTDOORS):
            parser.error(f"Choose a start between 1 and {len(OUTDOORS)}.")
    if not 1 <= args.seconds <= 1000:
        parser.error("--seconds must be in 1..1000")
    OUT.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(dir=OUT, prefix="check-" if args.check else "play-"))
    print(run, flush=True)
    digest = hashlib.sha256(engine.read_bytes()).hexdigest()
    (run / "engine.txt").write_text(f"{digest}  {engine}\n")
    if not args.check:
        (OUT / "current").write_text(run.name)
    run_tour(args, run)


if __name__ == "__main__":
    main()
