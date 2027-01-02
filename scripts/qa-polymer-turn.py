#!/usr/bin/env python3
"""Reproduce the first-frame wall seam in Ion Fury with Aftershock (issue #42)."""
import argparse
import os
from pathlib import Path
import re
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


def instrument(name, text, sw):
    if name == "polymer":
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
    return replace_once(text, anchor, anchor + CAPTURE)


def run(probe, data, directory, metal, control):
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
    frames = [tuple(map(int, row)) for row in
              re.findall(r"^TURN (\d+) (\d+) (\d+) (-?\d+) (\d+)$", log, re.M)]
    if (result.returncode or "Hidden Metal QA window 1920x1080" not in log or "'r_voxels' is '1'" not in log
            or ("ANGLE Metal" in log) != metal or "ERROR|" in log or "ashock.def" not in log
            or [(i, a) for i, a, *_ in frames] != [(i, (1101 + 2048 * (i // 4) // 12) % 2048) for i in range(48)]):
        raise RuntimeError(f"Invalid turn run, exit {result.returncode}\n{log[-1200:]}")
    changes = [(i, count, pixel) for i, _, count, pixel, _ in frames if count]
    target = [alpha for _, _, _, _, alpha in frames[40:44]]
    expected = [(i, 1, 503 * 1920 + 1195) for i in range(41, 44)] if control else []
    if changes != expected or target != ([0, 255, 255, 255] if control else [255] * 4):
        raise RuntimeError(f"Unexpected turn deltas {changes}, alpha at (1195,576) {target}")
    print(f"PASS {directory.name}, 12 views × 4 frames, {len(changes)} differences, alpha {target}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Parent of fury/fury.grp and fury/fury.grpinfo")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="polymer-turn-") as tmp:
        root = Path(tmp)
        data = root / "data"
        data.mkdir()
        for name in ("fury.grp", "fury.grpinfo"):
            (data / name).symlink_to((args.data / "fury" / name).resolve(strict=True))
        sources = {"game": Path("source/duke3d/src/game.cpp"), "polymer": Path("source/build/src/polymer.cpp")}
        probe = build_probe(root / "probe", False, sources, instrument)
        for metal, driver in ((True, "ANGLE"), (False, "OpenGL")):
            for control, mode in ((True, "unsplit"), (False, "split")):
                run(probe, data, root / f"{driver}-{mode}", metal, control)


if __name__ == "__main__":
    main()
