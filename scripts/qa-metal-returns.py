#!/usr/bin/env python3
"""Check exact A/B/C/A returns with locally installed data and temporary camera probes."""
import argparse
import configparser
import hashlib
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SIZE = 3840 * 2160 * 4
FURY_ROTATOR_MAPS = tuple(f"maps/{name}.map" for name in (
    "z3a2", "z3a4", "arrange/z1a4", "arrange/z3a2", "arrange/z3a4", "dlc/09_canal_3", "dlc/11_town_2"))


def replace_once(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise RuntimeError(f"Expected one instrumentation point for {anchor!r}")
    return text.replace(anchor, replacement)


DUKE_SETUP = r'''    if (!loadBenchmarkSave && metalRendererBenchmark()) {
        if (ud.config.MusicToggle || ud.config.SoundToggle) {
            fprintf(stderr, "Audio flags were lost during startup\n");
            abort();
        }
        for (int tick=0; tick<90; tick++) {
            totalclock = ototalclock = tick * TICSPERFRAME;
            G_DoMoveThings();
        }
    }
    ud.warp_on = 0;
    KB_KeyDown[sc_Pause] = 0;'''

DUKE_CAMERA = r'''
        extern int qaView;
        if ((unsigned)qaView >= 4) abort();
        auto const fixedCamera = [&]() {
            static const int angles[] = {1268, 1524, 1012, 1268};
            static const int horizons[] = {141, 142, 142, 141};
            if (numsectors <= 2243 || inside(52872, 23880, 2243) != 1) abort();
            CAMERA(pos) = {52872, 23880, -1886};
            CAMERA(sect) = 2243;
            CAMERA(q16ang) = fix16_from_int(angles[qaView]);
            CAMERA(q16horiz) = fix16_from_int(horizons[qaView]);
            renderSetRollAngle(0);
        };
        // SHOWVIEW runs inside this event, before the main world is drawn.
        bool const fixedTownView = FURY && Bgetenv("EDUKE32_METAL_QA_TOWN_VIEW");
        bool const portalView = FURY && Bgetenv("EDUKE32_METAL_QA_PORTAL_VIEW");
        auto const setPortalCamera = [&]() {
            // The middle pose lies exactly on the sloped road's edge in z3a1.
            static const int x[] = {83182, 83181, 83180, 83182};
            int const sector = qaView == 2 ? 1240 : 980;
            if (sector >= numsectors || inside(x[qaView], -82375, sector) != 1) abort();
            CAMERA(pos) = {x[qaView], -82375, -649};
            CAMERA(sect) = sector;
            CAMERA(q16ang) = fix16_from_int(1024);
            CAMERA(q16horiz) = fix16_from_int(100);
            renderSetRollAngle(0);
        };
        bool const voxelView = FURY && Bgetenv("EDUKE32_METAL_QA_VOXEL_VIEW");
        auto const setVoxelCamera = [&]() {
            // Same pair of medkits, first with and then without replacement
            // meshes. Look at the hydrant before returning to the first view.
            bool const hydrant = qaView == 2;
            usevoxels = qaView != 1;
            CAMERA(pos) = hydrant ? vec3_t{75896, -89402, 8384} : vec3_t{49541, -63788, 81636};
            CAMERA(sect) = hydrant ? 1623 : 674;
            if (CAMERA(sect) >= numsectors || inside(CAMERA(pos).x, CAMERA(pos).y, CAMERA(sect)) != 1) abort();
            CAMERA(q16ang) = fix16_from_int(hydrant ? 736 : 1312);
            CAMERA(q16horiz) = fix16_from_int(hydrant ? 95 : 50);
            renderSetRollAngle(0);
        };
        if (voxelView) setVoxelCamera();
        if (fixedTownView) fixedCamera();
        if (portalView) setPortalCamera();
'''

DUKE_FINAL = r'''
        if (fixedTownView) fixedCamera();
        else if (portalView) setPortalCamera();
        else if (voxelView) setVoxelCamera();
        else if (auto order = Bgetenv("EDUKE32_METAL_QA_MIRROR_ORDER")) {
            // E2L7. Start at either mirror and visit the other one before
            // a third pose. The two launches must agree on all three.
            int const pose = order[qaView] - 'A';
            static const int views[][5] = {
                {32188, 19200, 4096, 73, 0}, {39420, 44032, 15872, 145, 0},
                {32188, 19200, 4096, 73, 256}
            };
            if ((unsigned)pose >= 3) abort();
            auto const &v = views[pose];
            if (v[3] >= numsectors || inside(v[0], v[1], v[3]) != 1) abort();
            CAMERA(pos) = {v[0], v[1], v[2]};
            CAMERA(sect) = v[3];
            CAMERA(q16ang) = fix16_from_int(v[4]);
            CAMERA(q16horiz) = fix16_from_int(100);
            renderSetRollAngle(0);
        }
        else {
            static const int turns[] = {0, 256, -256, 0};
            CAMERA(q16ang) = (CAMERA(q16ang) + turns[qaView]*65536) & 0x7ffffff;
        }
'''

SW_SETUP = r'''
        extern void polymostMetalBenchmarkLoaded();
        extern int qaView;
        ready2send=0;
        totalclock=ototalclock=0;
        fprintf(stderr,"QA SW game %s renderer %d size %dx%d\n",LevelName,videoGetRenderMode(),xdim,ydim);
        if (xdim!=3840 || ydim!=2160 || fullscreen!=0) abort();
        polymostMetalBenchmarkLoaded();
        while (qaView < 4) {
            totalclock=ototalclock=0;
            drawscreen(Player + screenpeek);
        }
        fflush(NULL); _Exit(0);
'''

SW_CAMERA = r'''
    extern void polymostMetalBenchmarkPose(int,int,int,int,int,int);
    extern int qaView;
    int const QaTurns[4]={0,256,-256,0};
    tq16ang=(tq16ang+QaTurns[qaView]*65536)&0x7ffffff;
    polymostMetalBenchmarkPose(tx,ty,tz,tq16ang,tq16horiz,tsectnum);
'''

READBACK = r'''
void qaReadPixels(void *pixels) {
    auto read = reinterpret_cast<void(*)(int,int,int,int,unsigned,unsigned,void*)>(driver("glReadPixels"));
    auto getInt = reinterpret_cast<void(*)(unsigned,int*)>(driver("glGetIntegerv"));
    auto error = reinterpret_cast<unsigned(*)()>(driver("glGetError"));
    if (!read || !getInt || !error) std::abort();
    int target = -1;
    getInt(GL_READ_FRAMEBUFFER_BINDING,&target);
    if (target != 0 || error()) std::abort();
    read(0,0,3840,2160,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
    if (error()) std::abort();
}
'''

CAPTURE = r'''
    constexpr size_t width=3840,height=2160;
    std::vector<uint32_t> pixels(width*height);
    if (polymostMetalEnabled()) {
        auto output=inFlight[(nextSlot+inFlight.size()-1)%inFlight.size()].benchmarkOutput;
        if (output.width!=width || output.height!=height) std::abort();
        auto data=[device newBufferWithLength:width*height*4 options:MTLResourceStorageModeShared];
        auto copy=[queue commandBuffer];
        auto blit=[copy blitCommandEncoder];
        [blit copyFromTexture:output sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
             sourceSize:MTLSizeMake(width,height,1) toBuffer:data destinationOffset:0
             destinationBytesPerRow:width*4 destinationBytesPerImage:width*height*4];
        [blit endEncoding]; [copy commit]; [copy waitUntilCompleted];
        if (copy.status!=MTLCommandBufferStatusCompleted) std::abort();
        std::memcpy(pixels.data(),data.contents,width*height*4);
    } else {
        extern void qaReadPixels(void *);
        qaReadPixels(pixels.data());
    }
    size_t lit = 0;
    for (const auto pixel : pixels)
        lit += bool(pixel & 0x00ffffff);
    std::fprintf(stderr,"QA pixels=%zu nonblack=%zu\n", pixels.size(),lit);
    if (!lit) std::abort();
    std::fprintf(stderr,"QA cam %d %d %d %d %d %d %d mode %d\n",qaView,benchmarkPose.x,benchmarkPose.y,benchmarkPose.z,benchmarkPose.angle,benchmarkPose.horizon,benchmarkPose.sector,videoGetRenderMode());
    char dst[4096]; std::snprintf(dst,sizeof(dst),"%s.%02d.raw",benchmarkPath(),qaView);
    auto out=std::fopen(dst,"wb");
    if (!out || std::fwrite(pixels.data(),4,pixels.size(),out)!=pixels.size()) std::abort();
    std::fclose(out);
    sequence=0;
    if (++qaView == 4) {
        std::fflush(nullptr);
        std::_Exit(0);
    }
    return;
'''


def instrument(name, text, sw):
    if name == "metal_backend":
        return text + READBACK
    if name == "polymost_metal":
        key = "void metalRendererFrame()\n{"
        text = replace_once(text, key, "int qaView=0;\n" + key)
        text = replace_once(text, "    if (!loaded || benchmarkFinished || rawTime() < loaded + 3000000000ull)",
                            "    static int sequence=0; if (!loaded || benchmarkFinished || ++sequence<12)")
        key = "    const uint64_t now = rawTime();\n    if (!start)"
        return replace_once(text, key, CAPTURE + key)
    if name == "draw":
        key = "    DrawOverlapRoom(tx, ty, tz, tq16ang, tq16horiz, tsectnum);"
        return replace_once(text, key, SW_CAMERA + key)
    if sw:
        text = replace_once(text, "    InitFX();   // JBF: do it down here so we get a hold of the window handle\n"
                            "    InitMusic();", "    gs.MusicOn=FALSE;")
        key = '        //MONO_PRINT("Before MoveLoop");'
        return replace_once(text, key, SW_SETUP + key)
    text = replace_once(text, "    ud.warp_on = 0;\n    KB_KeyDown[sc_Pause] = 0;", DUKE_SETUP)
    text = replace_once(text, "if (compareInitialFrame)\n            totalclock",
                        "if (metalRendererBenchmark())\n            totalclock")
    text = replace_once(text, "int const smoothratio = calc_smoothratio(totalclock, ototalclock);",
                        "totalclock = ototalclock = 89 * TICSPERFRAME; int const smoothratio = 65536;")
    event = "        int const noDraw = VM_OnEventWithReturn(EVENT_DISPLAYROOMS, pPlayer->i, playerNum, 0);"
    text = replace_once(text, event, DUKE_CAMERA + event)
    clamp = "        CAMERA(q16horiz) = fix16_clamp"
    return replace_once(text, clamp, DUKE_FINAL + clamp)


def build(directory, sw):
    """Reuse the normal make commands, redirecting changed objects and the binary to scratch."""
    directory.mkdir()
    for name in ("Frameworks", "metal-deps"):
        (directory / name).symlink_to(ROOT / name, target_is_directory=True)
    obj = Path(".build/obj-voidsw-metal" if sw else ".build/obj-metal-startup")
    engine = "voidsw" if sw else "eduke32"
    game = "sw" if sw else "duke3d"
    sources = {n: Path(f"source/build/src/{n}.mm") for n in ("polymost_metal", "metal_backend")}
    sources["game"] = Path(f"source/{game}/src/game.cpp")
    if sw:
        sources["draw"] = Path("source/sw/src/draw.cpp")
    for name, src in sources.items():
        (directory / src.name).write_text(instrument(name, src.read_text(), sw))
    deps = ROOT / ".build/deps"
    env = dict(os.environ, MACOSX_DEPLOYMENT_TARGET="14.0", PKG_CONFIG_LIBDIR=str(deps / "lib/pkgconfig"),
               PATH=f"{deps}/bin:{os.environ['PATH']}")
    steps = subprocess.check_output([
        "make", "-n", *[f"-W{src}" for src in sources.values()], "PRETTY_OUTPUT=0", engine, f"obj={obj}",
        "METAL_BACKEND=1", f"STARTUP_WINDOW={int(not sw)}", "LTO=0", "STRIP=", f"CFLAGS=-I{deps}/include",
        f"LDFLAGS=-L{deps}/lib -Wl,-rpath,@loader_path/Frameworks -Wl,-rpath,@loader_path/../Frameworks"
    ], env=env, text=True)
    binary = directory / "probe"
    for line in steps.splitlines():
        if not line.startswith("clang++ "):
            continue
        cmd = shlex.split(line)
        for name, src in sources.items():
            original = str(obj / src.parts[1] / (name + ".o"))
            if original not in cmd:
                continue
            cmd[cmd.index(original)] = str(directory / (name + ".o"))
            if "-c" in cmd:
                cmd.extend(["-iquote", str(src.parent)])
                cmd[cmd.index(str(src))] = str(directory / src.name)
        dest = cmd.index("-o") + 1
        if cmd[dest] == engine:
            cmd[dest] = str(binary)
        if Path(cmd[dest]).parent == directory:
            subprocess.run(cmd, check=True, env=env)
    subprocess.run(["codesign", "--verify", "--strict", binary], check=True)
    return binary


def check_sw_border(frame):
    # glReadPixels starts at the bottom. At 4K the default 4:3 status bar
    # leaves a 480-pixel tiled strip on either side of the screen.
    for side, x in (("left", 96), ("right", 3840 - 384)):
        start = (216 * 3840 + x) * 4
        colors = {frame[i:i + 3] for i in range(start, start + 288 * 4, 4)}
        if len(colors) < 2:
            raise RuntimeError(f"Missing {side} Shadow Warrior status-bar border")


def check_portal(samples):
    # A missing street leaves only the scripted skyline, gun and HUD. Compare
    # the center image with both neighbors to catch this even on a stable return.
    left, middle, right = samples
    def delta(a, b):
        return sum(abs(x - y) for x, y in zip(a, b)) / len(a)
    if min(delta(middle, left), delta(middle, right)) > 5 + 2 * delta(left, right):
        raise RuntimeError("Polymer lost the street at the Washington Institute portal")


def verify(directory, renderer, expected, texture_filter, voxel_view=False):
    log = (directory / "boot.log").read_text(errors="replace")
    marker = "Metal room offscreen" if renderer == "native" else "EDuke32 QA EGL pbuffer 3840x2160"
    required = [marker, "no input focus", expected]
    if renderer not in ("sw", "sw-polymer"):
        required += ["Audio output disabled for this session.", "'r_vsync' is '0'", "'r_maxfps' is '-2'",
                     f"'r_texfilter' is '{texture_filter}'"]
    if any(key not in log for key in required) or any(
            key in log for key in ("ERROR|", "ANGLE GLES validation:", "fullscreen=1", "Metal room presented")):
        raise RuntimeError(f"Incorrect scene, backend or display settings for {expected}\n{log[-1000:]}")
    mode = "4" if renderer in ("polymer", "sw-polymer") else "3"
    cameras = re.findall(r"QA cam (\d+) ([-\d ]+) mode (\d+)", log)
    if [(i, m) for i, _, m in cameras] != [(str(i), mode) for i in range(4)]:
        raise RuntimeError("Missing or unexpected camera samples")
    poses = [pose for _, pose, _ in cameras]
    if voxel_view:
        if poses[0] != poses[1] or poses[0] != poses[3] or poses[0] == poses[2]:
            raise RuntimeError("Incorrect voxel on/off camera sequence")
        if not re.search(r"Generated 3D meshes for [1-9]\d* voxels", log):
            raise RuntimeError("No voxel meshes were generated")
    elif poses[0] != poses[3] or len(set(poses)) != 3:
        raise RuntimeError("The camera did not visit three views and return to the start")
    paths = [directory / f"capture.{i:02d}.raw" for i in range(4)]
    if not all(p.stat().st_size == SIZE for p in paths):
        raise RuntimeError("Incomplete 4K readback")
    first = paths[0].read_bytes()
    if first != paths[3].read_bytes():
        raise RuntimeError(f"Return frame differs for {expected} in {renderer}, filter {texture_filter}")
    digests = []
    samples = []
    for path in paths[:3]:
        frame = first if path == paths[0] else path.read_bytes()
        if renderer in ("sw", "sw-polymer"):
            check_sw_border(frame)
        if not voxel_view and expected == "Using level: '/maps/z3a1.map'":
            samples.append(b"".join(frame[channel::4*127] for channel in range(3)))
        digests.append(hashlib.sha256(frame).hexdigest())
    if voxel_view:
        # Test the medkits themselves, excluding the weapon, quotes and HUD.
        second = paths[1].read_bytes()
        changed = sum(first[i:i+3] != second[i:i+3]
                      for y in range(800, 1320, 4)
                      for i in range((3840*y+760)*4, (3840*y+2070)*4, 16))
        if changed < 500:
            raise RuntimeError("Disabling voxel replacements did not change the medkits")
    if samples:
        check_portal(samples)
    if len(set(digests)) != 3:
        raise RuntimeError("The three camera angles did not yield three distinct images")
    return tuple(digests)


def capture(probe, data, renderer, level, texture_filter, mirror_order=None):
    with tempfile.TemporaryDirectory(dir=probe.parent) as tmp:
        directory = Path(tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("EDUKE32_METAL_", "ION_", "DYLD_"))}
        env.update(EDUKE32_METAL_BENCH=str(directory / "capture"), EDUKE32_METAL_QA_HIDDEN="1",
                   EDUKE32_METAL_QA_COMPARE="1", EDUKE32_METAL_QA_OFFSCREEN="1", EDUKE32_AUDIO_DISABLED="1",
                   SDL_MAC_BACKGROUND_APP="1", SDL_AUDIODRIVER="dummy")
        args = [str(probe), "-usecwd"]
        voxel_view = level == "voxels"
        if mirror_order:
            env["EDUKE32_METAL_QA_MIRROR_ORDER"] = mirror_order
        cfg = configparser.ConfigParser()
        cfg.optionxform = str
        cfg.read(ROOT / "scripts/qa-default.cfg")
        screen = cfg["Screen Setup"]
        screen.update({"ScreenMode": "0", "ScreenWidth": "3840", "ScreenHeight": "2160"})
        if renderer in ("sw", "sw-polymer"):
            name = "voidsw.cfg"
            screen["Polymer"] = "1" if renderer == "sw-polymer" else "0"
            if renderer == "sw-polymer":
                args.append("-polymer")
            cfg["Setup"] = {"ForceSetup": "0"}
            cfg["Sound Setup"] = {"MusicToggle": "0", "FXToggle": "0"}
            env["SWGRP"] = "SW.GRP"
            expected = "QA SW game $" + ("bullet", "dozer", "shrine", "woods")[level-1] + ".map"
            args += ["-nosetup", "-metal", "-nologo", f"-level{level}", "-s1", "-j" + str(data / "sw")]
        else:
            name = "eduke32.cfg"
            screen["MetalRenderer"] = "4" if renderer == "polymer" else "3"
            args += ["-metal-profile", "-nosetup", "-noautoload", "-nologo", "-ns", "-nm"]
            if isinstance(level, tuple):
                game, episode, number = level
                expected = f"E{episode}L{number}:"
                if game == "shareware":
                    args += ["-j", str(data / "duke"), "-gamegrp", "DUKE3D.GRP"]
                else:
                    args += ["-j", str(data / "atomic"), "-gamegrp", "duke3d.grp"]
                if game == "platoon":
                    if (episode, number) == (1, 2):
                        expected += " AMBUSH ON HIGHWAY 1"
                    elif (episode, number) == (2, 1):
                        expected += " APOCALYPSE NOW"
                    args += ["-g", "PLATOON.GRP", "-x", "PLATOON.GAM"]
                args += [f"-v{episode}", f"-l{number}"]
            else:
                if level == "aftershock":
                    env["EDUKE32_METAL_QA_TOWN_VIEW"] = "1"
                    level = "maps/dlc/10_town_1.map"
                elif voxel_view:
                    env["EDUKE32_METAL_QA_VOXEL_VIEW"] = "1"
                    level = "maps/z3a1.map"
                elif level == "maps/z3a1.map":
                    env["EDUKE32_METAL_QA_PORTAL_VIEW"] = "1"
                expected = f"Using level: '/{level}'"
                args += ["-j", str(data / "fury"), "-gamegrp", "fury.grp", "-map", level]
        with (directory / name).open("w") as cfg_file:
            cfg.write(cfg_file)
        settings = "r_vsync 0\nr_texfilter 0\nr_vsync\nr_texfilter\n"
        if renderer not in ("sw", "sw-polymer"):
            settings += ("r_maxfps -2\nr_showfps 0\nr_maxfps\nr_useindexedcolortextures 1\n"
                         f"r_texfilter {texture_filter}\nr_texfilter\nr_useindexedcolortextures\n")
        (directory / "autoexec.cfg").write_text(settings)
        with (directory / "boot.log").open("w") as log:
            proc = subprocess.run(args, cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=90)
        if proc.returncode:
            raise RuntimeError((directory / "boot.log").read_text(errors="replace")[-1200:])
        if isinstance(level, tuple):
            log = (directory / "boot.log").read_text(errors="replace")
            main_grp = "DUKE3D.GRP" if level[0] == "shareware" else "duke3d.grp"
            if f"Using {main_grp} as main data file." not in log:
                raise RuntimeError(f"Wrong game data for {level}")
            if level[0] == "platoon" and ("Compiling: PLATOON.GAM" not in log or "Loaded PLATOON.GRP" not in log):
                raise RuntimeError("Platoon data did not load")
        elif level in FURY_ROTATOR_MAPS:
            log = (directory / "boot.log").read_text(errors="replace")
            if log.count("Skipping unpaired Ion Fury rotator ") != 1:
                raise RuntimeError(f"Expected one unpaired rotator diagnostic for {level}")
        return verify(directory, renderer, expected, texture_filter, voxel_view)


def engine_checks(probe, data):
    capture(probe, data, "polymer", "maps/z3a1.map", 0)
    print("PASS Washington Institute portal crossing", flush=True)
    for level in (*FURY_ROTATOR_MAPS, ("platoon", 2, 1)):
        capture(probe, data, "polymer", level, 0)
        print("PASS startup", level, flush=True)

    first = capture(probe, data, "polymer", ("atomic", 2, 7), 0, "ABCA")
    second = capture(probe, data, "polymer", ("atomic", 2, 7), 0, "BACB")
    if first != (second[1], second[0], second[2]):
        raise RuntimeError("Polymer E2L7 lighting depends on mirror visit order")
    print("PASS E2L7 both mirror orders", flush=True)

    levels = {"shareware": [(1, 2)], "atomic": [(1, 2), (3, 2), (3, 4), (4, 5)],
              "platoon": [(1, 4), (2, 2), (2, 3), (2, 4), (2, 5)]}
    for game, entries in levels.items():
        for episode, number in entries:
            level = (game, episode, number)
            runs = [capture(probe, data, "polymer", level, 0) for _ in range(4)]
            if len(set(runs)) != 1:
                raise RuntimeError(f"Polymer lighting varies across launches for {level}")
            print("PASS four launches", level, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Local folder containing atomic, fury and sw subfolders")
    parser.add_argument("--engine-checks", action="store_true",
                        help="Also test map startup and repeat Polymer lighting across four launches")
    args = parser.parse_args()
    data = args.data.resolve()
    if args.engine_checks and not (data / "duke/DUKE3D.GRP").is_file():
        parser.error("--engine-checks requires duke/DUKE3D.GRP from Duke 3D Shareware")
    for path in ("atomic/duke3d.grp", "atomic/PLATOON.GRP", "atomic/PLATOON.GAM",
                 "fury/fury.grp", "fury/fury.grpinfo", "sw/SW.GRP", "sw/SW.RTS"):
        if not (data / path).is_file():
            parser.error(f"Missing {path}")
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory(prefix="metal-returns-") as tmp:
        for sw in (True, False):
            probe = build(Path(tmp) / ("sw" if sw else "duke"), sw)
            cases = [(mode, i, 0) for mode in ("sw", "sw-polymer") for i in range(1, 5)] if sw else [
                ("polymer", ("platoon", 1, 2), 0), ("native", "aftershock", 0),
                ("native", "aftershock", 5), ("polymer", "aftershock", 0),
                ("polymer", "voxels", 0), ("polymer", "voxels", 5)]
            for case in cases:
                digests = capture(probe, data, *case)
                print("PASS", *case, digests[0], flush=True)
            if not sw and args.engine_checks:
                engine_checks(probe, data)


if __name__ == "__main__":
    main()
