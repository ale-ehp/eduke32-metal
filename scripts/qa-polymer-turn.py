#!/usr/bin/env python3
"""Check the first frame of a Polymer turn or measure map writes in Ion Fury with Aftershock."""
import argparse
import csv
import os
from pathlib import Path
import re
import statistics
import subprocess
import tempfile

from qa_build import build_probe, replace_once


CAMERA = """
        if (FURY)
        {
            CAMERA(pos) = {37154, 18456, 13696};
            CAMERA(sect) = 2204;
            CAMERA(q16ang) = fix16_from_int(turnAngle);
            CAMERA(q16horiz) = fix16_from_int(127);
            renderSetRollAngle(0);
        }
"""

CAPTURE = r"""
    if (turnTicks == 140)
    {
        if (!FURY || xdim != 1920 || ydim != 1080 || videoGetRenderMode() != REND_POLYMER ||
            numsectors <= 2204 || inside(37154, 18456, 2204) != 1)
            abort();
        std::vector<uint32_t> first(xdim * ydim), current(first.size());
        // Settle only the initial direction. Every subsequent turn includes
        // the first frame, before the scripted sky camera can catch up.
        for (int i = -8; i < 48; ++i)
        {
            totalclock = ototalclock = 140 * TICSPERFRAME;
            turnAngle = (1101 + (i < 0 ? 0 : 2048 * (i / 4) / 12)) & 2047;
            videoClearViewableArea(0L);
            G_DrawRooms(screenpeek, 65536);
            G_DrawBackground();
            G_DisplayRest(65536);
            glFinish();
            if (i < 0)
                continue;
            glReadPixels(0, 0, xdim, ydim, GL_RGBA, GL_UNSIGNED_BYTE, current.data());
            if (!(i & 3))
            {
                if (current == first)
                    abort();
                first = current;
            }
            int count = 0, last = -1;
            for (size_t j = 0; j < first.size(); ++j)
                if (first[j] != current[j])
                {
                    ++count;
                    last = int(j);
                }
            fprintf(stderr, "TURN %d %d %d %d %u\n", i, turnAngle, count, last,
                    unsigned(current[503 * xdim + 1195] >> 24));
        }
        fflush(nullptr);
        _Exit(0);
    }
"""


UPLOAD_CAPTURE = r"""
    if (turnTicks == 140)
    {
        extern int mapWrites, mapRequests;
        extern bool forwardAll;
        if (!FURY || xdim != 1920 || ydim != 1080 || videoGetRenderMode() != REND_POLYMER ||
            numsectors <= 2204 || inside(37154, 18456, 2204) != 1)
            abort();
        std::vector<uint32_t> first(xdim * ydim), current(first.size());
        for (int i = -8; i < 48; ++i)
        {
            totalclock = ototalclock = 140 * TICSPERFRAME;
            // Alternate ABBA and BAAB so neither path always runs first.
            forwardAll = ((i & 4) != 0) != ((i & 3) == 1 || (i & 3) == 2);
            videoClearViewableArea(0L);
            mapRequests = mapWrites = 0;
            auto const start = timerGetNanoTicks();
            G_DrawRooms(screenpeek, 65536);
            G_DrawBackground();
            G_DisplayRest(65536);
            glFinish();
            auto const end = timerGetNanoTicks();
            if (i < 0)
                continue;
            glReadPixels(0, 0, xdim, ydim, GL_RGBA, GL_UNSIGNED_BYTE, current.data());
            if (!i)
            {
                if (current == first)
                    abort();
                first = current;
            }
            if (current != first)
                abort();
            fprintf(stderr, "UPLOAD %d %d %d %d %.6f\n", i, int(forwardAll), mapRequests,
                    mapWrites, 1000. * (end-start) / timerGetNanoTickRate());
        }
        fflush(nullptr);
        _Exit(0);
    }
"""


def instrument(name, text, sw, uploads=False):
    if name == "polymer":
        if uploads:
            anchor = "static void polymer_updatemapbuffer(GLintptr offset, GLsizeiptr size, const void *data)\n{"
            text = replace_once(text, anchor, "int mapRequests, mapWrites;\nbool forwardAll;\n" + anchor +
                                "\n    ++mapRequests;")
            anchor = "if (Bmemcmp(previous, data, size) == 0)"
            text = replace_once(text, anchor, "if (Bmemcmp(previous, data, size) == 0 && !forwardAll)")
            anchor = "    glBufferSubData(GL_ARRAY_BUFFER, offset, size, data);"
            return replace_once(text, anchor, "    ++mapWrites;\n" + anchor)
        anchor = "        polymer_splitwall(wallnum, plane->buffer, splitWall);"
        return replace_once(text, anchor, '        if (!getenv("QA_UNSPLIT_WALLS"))\n    ' + anchor)
    anchor = "void G_DrawRooms(int32_t playerNum, int32_t smoothRatio)"
    text = replace_once(text, anchor, "static int turnTicks, turnAngle = 1101;\n" + anchor)
    # Let the sky script and the main pass see the same camera.
    anchor = "        int const noDraw = VM_OnEventWithReturn(EVENT_DISPLAYROOMS, pPlayer->i, playerNum, 0);"
    text = replace_once(text, anchor, CAMERA + anchor)
    text = replace_once(text, "                        G_DoMoveThings();", """
                        ototalclock = totalclock = (turnTicks + 1) * TICSPERFRAME;
                        G_DoMoveThings();
                        if (++turnTicks < 140)
                            totalclock = ototalclock + TICSPERFRAME;
                        else
                        {
                            totalclock = ototalclock;
                            drawframe_do();
                            abort();
                        }""")
    anchor = "    G_DrawRooms(screenpeek, smoothratio);"
    return replace_once(text, anchor, anchor + (UPLOAD_CAPTURE if uploads else CAPTURE))


def run(probe, data, directory, metal, control=False):
    directory.mkdir()
    home = directory / "home"
    home.mkdir()
    (directory / "user_profiles_disabled").touch()
    (directory / "eduke32.cfg").write_text(
        "[Screen Setup]\nScreenMode = 0\nScreenWidth = 1920\nScreenHeight = 1080\n"
        "ScreenBPP = 32\nPolymer = 1\nMetalRenderer = 4\nMetalUHD = 0\n"
        "[Controls]\nUseMouse = 0\nUseJoystick = 0\n[Sound Setup]\nSoundToggle = 0\nMusicToggle = 0\n")
    (directory / "autoexec.cfg").write_text(
        "r_showfps 0\nr_maxfps 120\nr_vsync 0\ncl_autosave 0\nr_texfilter 0\nr_voxels 1\nr_voxels\n")
    (directory / "scene.con").write_text(
        "onevent EVENT_PRELEVEL\n    setvar intro_no_replay 1\nendevent\n" +
        "".join(f"onevent EVENT_DISPLAY{part}\n    setvar RETURN {value}\n    return\nendevent\n"
                for part, value in (("WEAPON", 1), ("SBAR", 1), ("CROSSHAIR", -1))))
    env = {k: os.environ[k] for k in ("PATH", "USER", "LOGNAME", "TMPDIR", "LANG") if k in os.environ}
    env.update(HOME=str(home), CFFIXED_USER_HOME=str(home), SDL_AUDIODRIVER="dummy",
               SDL_VIDEO_ALLOW_SCREENSAVER="1", SDL_MAC_BACKGROUND_APP="1", EDUKE32_METAL_QA_HIDDEN="1")
    cmd = [probe, "-usecwd"]
    if metal:
        env["EDUKE32_METAL_QA_OFFSCREEN"] = "1"
        cmd.append("-metal-profile")
    if control:
        env["QA_UNSPLIT_WALLS"] = "1"
    cmd.extend(["-nosetup", "-noautoload", "-nologo", "-j", data, "-gamegrp", "fury.grp",
                "-ns", "-nm", "-mx", "scene.con", "-map", "maps/z1a1.map"])
    result = subprocess.run(cmd, env=env, cwd=directory, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    log = result.stdout.decode(errors="replace")
    if (result.returncode or "Hidden Metal QA window 1920x1080" not in log or "'r_voxels' is '1'" not in log
            or ("ANGLE Metal" in log) != metal or "ERROR|" in log or "ashock.def" not in log):
        raise RuntimeError(f"Invalid Polymer run, exit {result.returncode}\n{log[-1200:]}")
    return log


def check_turn(log, label, control):
    frames = [tuple(map(int, row)) for row in
              re.findall(r"^TURN (\d+) (\d+) (\d+) (-?\d+) (\d+)$", log, re.M)]
    if [(i, a) for i, a, *_ in frames] != [(i, (1101 + 2048 * (i // 4) // 12) % 2048) for i in range(48)]:
        raise RuntimeError(f"Missing or out-of-order frames in {label}")
    changes = [(i, count, pixel) for i, _, count, pixel, _ in frames if count]
    target = [alpha for _, _, _, _, alpha in frames[40:44]]
    expected = [(i, 1, 503 * 1920 + 1195) for i in range(41, 44)] if control else []
    if changes != expected or target != ([0, 255, 255, 255] if control else [255] * 4):
        raise RuntimeError(f"Unexpected turn deltas {changes}, alpha at (1195,576) {target}")
    print(f"PASS {label}, 12 views × 4 frames, {len(changes)} differences, alpha {target}", flush=True)


def check_uploads(log, driver):
    rows = [(driver, int(i), int(mode), int(requests), int(writes), float(ms))
            for i, mode, requests, writes, ms in
            re.findall(r"^UPLOAD (\d+) ([01]) (\d+) (\d+) (\d+\.\d+)$", log, re.M)]
    if [(i, mode) for _, i, mode, *_ in rows] != list(enumerate([0, 1, 1, 0, 1, 0, 0, 1] * 6)):
        raise RuntimeError(f"Missing or out-of-order measurements for {driver}")
    if len({r[3] for r in rows}) != 1:
        raise RuntimeError(f"Map request count changed during the fixed view on {driver}")
    for _, i, mode, requests, writes, ms in rows:
        if ms <= 0 or (driver == "ANGLE") != (requests == 0) or writes != (requests if mode else 0):
            raise RuntimeError(f"Unexpected map writes for {driver}, frame {i}: {writes}/{requests}")
    for mode in (0, 1):
        group = [r for r in rows if r[2] == mode]
        ms = statistics.median(r[5] for r in group)
        writes = statistics.median(r[4] for r in group)
        print(f"PASS {driver}, forward all {mode}, 24 frames, medians {ms:.3f} ms, {writes:g} writes", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Parent of fury/fury.grp and fury/fury.grpinfo")
    parser.add_argument("--uploads-csv", type=Path, help="Measure map uploads at a fixed angle and write a new CSV")
    args = parser.parse_args()
    if args.uploads_csv and args.uploads_csv.exists():
        parser.error("Choose a new CSV filename")
    with tempfile.TemporaryDirectory(prefix="polymer-turn-") as tmp:
        root = Path(tmp)
        data = root / "data"
        data.mkdir()
        for name in ("fury.grp", "fury.grpinfo"):
            (data / name).symlink_to((args.data / "fury" / name).resolve(strict=True))
        sources = {"game": Path("source/duke3d/src/game.cpp"), "polymer": Path("source/build/src/polymer.cpp")}

        def patch(name, text, sw):
            return instrument(name, text, sw, uploads=bool(args.uploads_csv))

        probe = build_probe(root / "probe", False, sources, patch)
        rows = []
        for metal, driver in ((True, "ANGLE"), (False, "OpenGL")):
            if args.uploads_csv:
                rows.extend(check_uploads(run(probe, data, root / driver, metal), driver))
            else:
                for control, mode in ((True, "unsplit"), (False, "split")):
                    label = f"{driver}-{mode}"
                    check_turn(run(probe, data, root / label, metal, control), label, control)
        if args.uploads_csv:
            with args.uploads_csv.open("x", newline="") as output:
                writer = csv.writer(output, lineterminator="\n")
                writer.writerow(("driver", "frame", "forward_all", "map_requests", "map_writes", "elapsed_ms"))
                writer.writerows(rows)


if __name__ == "__main__":
    main()
