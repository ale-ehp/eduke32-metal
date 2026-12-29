#!/usr/bin/env python3
"""Check exact A/B/C/A returns with locally installed data and temporary camera probes."""
import argparse
import configparser
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import NamedTuple

from qa_build import ROOT, build_probe, replace_once

SIZE = 3840 * 2160 * 4
FURY_ROTATOR_MAPS = tuple(f"maps/{name}.map" for name in (
    "z3a2", "z3a4", "arrange/z1a4", "arrange/z3a2", "arrange/z3a4", "dlc/09_canal_3", "dlc/11_town_2"))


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
        std::fprintf(stderr, "QA draws %d %u %zu %zu %zu %zu %u\n", qaBatched, qaEncoded,
                     capture.draws.size(), capture.vertices.size()/3, capture.tiles.size(),
                     capture.palettes.size(), capture.skipped);
        if (!qaView)
            std::fprintf(stderr, "QA Metal %s unified=%d tier2=%d memorylessDepth=%d vertex=%zu material=%zu\n",
                         device.name.UTF8String, device.hasUnifiedMemory,
                         device.argumentBuffersSupport == MTLArgumentBuffersTier2,
                         depth.storageMode == MTLStorageModeMemoryless, sizeof(Vertex), sizeof(BatchMaterial));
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
    if name == "polymer":
        key = "static bool polymer_eyeinportal(int16_t from, int wallnum)\n{"
        text = replace_once(text, key, key + '\n    if (Bgetenv("EDUKE32_METAL_QA_SKIP_EYE")) return false;')
        key = "        portalVisibility = polymer_visibleportals(dacursectnum, viewProjection, hasSky);"
        return replace_once(text, key, key + r'''
        if (!depth && globalposy == -82375 && globalposx >= 83180 && globalposx <= 83182)
        {
            unsigned candidates = 0;
            for (const auto &bounds : portalVisibility)
                candidates += !bounds.empty();
            fprintf(stderr, "QA portal %d %u %zu\n", globalposx, candidates, portalVisibility.size());
        }''')
    if name == "metal_backend":
        return text + READBACK
    if name == "polymost_metal":
        # Snapshot the scene counter before the compositor. Read it on the same
        # thread as the offscreen frame, only when that frame is sampled.
        key = "unsigned nextSlot = 0;"
        text = replace_once(text, key, key + "\nunsigned qaEncoded;\nbool qaBatched;")
        key = "    const int presentScale = uhd ?"
        text = replace_once(text, key, "    qaEncoded = encodedDraws;\n    qaBatched = batch;\n" + key)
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


def build(directory, sw, *, portal=False):
    game = "sw" if sw else "duke3d"
    sources = {n: Path(f"source/build/src/{n}.mm") for n in ("polymost_metal", "metal_backend")}
    sources["game"] = Path(f"source/{game}/src/game.cpp")
    if sw:
        sources["draw"] = Path("source/sw/src/draw.cpp")
    if portal:
        sources["polymer"] = Path("source/build/src/polymer.cpp")
    return build_probe(directory, sw, sources, instrument)


def check_sw_border(frame):
    # glReadPixels starts at the bottom. At 4K the default 4:3 status bar
    # leaves a 480-pixel tiled strip on either side of the screen.
    for side, x in (("left", 96), ("right", 3840 - 384)):
        start = (216 * 3840 + x) * 4
        colors = {frame[i:i + 3] for i in range(start, start + 288 * 4, 4)}
        if len(colors) < 2:
            raise RuntimeError(f"Missing {side} Shadow Warrior status-bar border")


def check_portal(samples, control=None):
    # A missing street leaves only the scripted skyline, gun and HUD. Compare
    # the center image with both neighbors to catch this even on a stable return.
    left, middle, right = samples

    def delta(a, b):
        return sum(abs(x - y) for x, y in zip(a, b)) / len(a)

    difference = min(delta(middle, left), delta(middle, right))
    threshold = 5 + 2 * delta(left, right)
    if control is not None:
        mode = "bypassed" if control else "enabled"
        print(f"Eye test {mode}, smaller RGB difference {difference:.2f}, threshold {threshold:.2f}", flush=True)
    if difference > threshold and not control:
        raise RuntimeError("Polymer lost the street at the Washington Institute portal")
    if difference <= threshold and control:
        raise RuntimeError("Disabling the eye test did not reproduce the missing street")


def portal_counts(log):
    samples = re.findall(r"^QA portal (\d+) (\d+) (\d+)$", log, re.M)
    by_x = {int(x): (int(count), int(total)) for x, count, total in samples}
    if len(set(samples)) != 3 or set(by_x) != {83182, 83181, 83180}:
        raise RuntimeError("Missing or unstable portal samples")
    if len({total for _, total in by_x.values()}) != 1 or any(not 0 < n <= t for n, t in by_x.values()):
        raise RuntimeError("Invalid portal visibility counts")
    return tuple(by_x[x][0] for x in (83182, 83181, 83180)), by_x[83181][1]


def verify(directory, renderer, expected, texture_filter, voxel_view=False, *, portal_control=None):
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
        meshes = re.search(r"Generated 3D meshes for ([1-9]\d*) voxels", log)
        if not meshes:
            raise RuntimeError("No voxel meshes were generated")
        if "Could not build voxel mesh for " in log:
            raise RuntimeError("A voxel mesh failed to load")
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
        print(f"Polymer filter {texture_filter}: {meshes[1]} meshes, {changed} medkit-area RGB samples changed, "
              f"{SIZE} bytes identical on return", flush=True)
    if samples:
        check_portal(samples, portal_control)
    if len(set(digests)) != 3:
        raise RuntimeError("The three camera angles did not yield three distinct images")
    return tuple(digests)


class FrameCounts(NamedTuple):
    batched: int
    encoded: int
    draws: int
    triangles: int
    tiles: int
    palettes: int
    skipped: int


def batch_counts(log, batched):
    readings = re.findall(r"^QA draws (\d+(?: \d+){6})$", log, re.M)
    rows = [FrameCounts(*map(int, row.split())) for row in readings]
    if len(rows) != 4 or rows[0] != rows[3]:
        raise RuntimeError("Missing or inconsistent draw counts on return")
    for row in rows:
        if row.batched != batched or row.skipped or not (0 < row.encoded <= row.draws) or not row.triangles:
            raise RuntimeError(f"Unexpected Metal path or incomplete frame: {row}")
        if not batched and row.encoded != row.draws:
            raise RuntimeError(f"Unbatched control did not issue one draw per record: {row}")
    return rows[:3]


def capture(probe, data, renderer, level, texture_filter, mirror_order=None, *, batched=None, portal_control=None):
    """Return A/B/C digests, with counters only for the paired comparisons."""
    with tempfile.TemporaryDirectory(dir=probe.parent) as tmp:
        directory = Path(tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("EDUKE32_METAL_", "ION_", "DYLD_"))}
        env.update(EDUKE32_METAL_BENCH=str(directory / "capture"), EDUKE32_METAL_QA_HIDDEN="1",
                   EDUKE32_METAL_QA_COMPARE="1", EDUKE32_METAL_QA_OFFSCREEN="1", EDUKE32_AUDIO_DISABLED="1",
                   SDL_MAC_BACKGROUND_APP="1", SDL_AUDIODRIVER="dummy")
        args = [str(probe), "-usecwd"]
        voxel_view = level == "voxels"
        if batched is False:
            env["EDUKE32_METAL_UNBATCHED"] = "1"
        if portal_control:
            env["EDUKE32_METAL_QA_SKIP_EYE"] = "1"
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
        if portal_control is not None:
            counts, total = portal_counts((directory / "boot.log").read_text(errors="replace"))
            digests = verify(directory, renderer, expected, texture_filter, portal_control=portal_control)
            return digests, counts, total
        digests = verify(directory, renderer, expected, texture_filter, voxel_view)
        if batched is None:
            return digests
        log = (directory / "boot.log").read_text(errors="replace")
        if batched:
            for line in log.splitlines():
                if line.startswith("QA Metal "):
                    print(line, flush=True)
        return digests, batch_counts(log, batched)


def compare_batches(probe, data, level):
    label = "Duke Shareware E1L1" if isinstance(level, tuple) else "Aftershock 10_town_1"
    for texture_filter in (0, 5):
        case = (probe, data, "native", level, texture_filter)
        control, single = capture(*case, batched=False)
        result, grouped = capture(*case, batched=True)
        if control != result:
            raise RuntimeError(f"Batching changed the 4K readback for {level}, filter {texture_filter}")
        for view, a, b, digest in zip("ABC", single, grouped, result):
            if a._replace(batched=1, encoded=b.encoded) != b or b.encoded >= a.encoded:
                raise RuntimeError(f"Changed input or no draw reduction in view {view}: {a} -> {b}")
            print(f"PASS {label} filter {texture_filter} {view}, {b.triangles} triangles, "
                  f"{b.tiles} tiles, {b.palettes} palettes, {a.encoded} -> {b.encoded} draws, "
                  f"BGRA8 sha256={digest}", flush=True)


def compare_portal(probe, data):
    case = (probe, data, "polymer", "maps/z3a1.map", 0)
    normal, visible, total = capture(*case, portal_control=False)
    control, bypass, other_total = capture(*case, portal_control=True)
    if total != other_total or visible[::2] != bypass[::2] or visible[1] <= bypass[1]:
        raise RuntimeError(f"Unexpected portal candidate counts: {visible} vs {bypass}")
    if normal[::2] != control[::2] or normal[1] == control[1]:
        raise RuntimeError("Only the on-edge frame should change when disabling the eye test")
    print(f"PASS Washington Institute at x=83182,83181,83180: candidates {visible} of {total}, "
          f"eye test bypassed {bypass}, both neighboring frames unchanged", flush=True)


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
    parser.add_argument("data", type=Path, help="Parent of the local game folders (duke/ for --batches duke, "
                                               "fury/ for --voxels-only, --portal-only or --batches aftershock)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--engine-checks", action="store_true",
                      help="Also test map startup and repeat Polymer lighting across four launches")
    mode.add_argument("--voxels-only", action="store_true",
                      help="Run the two Ion Fury Polymer medkit checks without any other games")
    mode.add_argument("--batches", choices=("duke", "aftershock"),
                      help="Compare native Metal draw counts and 4K pixels with and without batching")
    mode.add_argument("--portal-only", action="store_true",
                      help="Compare the Ion Fury street crossing with and without the Polymer eye test")
    args = parser.parse_args()
    data = args.data.resolve()
    if args.engine_checks and not (data / "duke/DUKE3D.GRP").is_file():
        parser.error("--engine-checks requires duke/DUKE3D.GRP from Duke 3D Shareware")
    required = ["duke/DUKE3D.GRP"] if args.batches == "duke" else ["fury/fury.grp", "fury/fury.grpinfo"]
    if not (args.voxels_only or args.batches or args.portal_only):
        required.extend(["atomic/duke3d.grp", "atomic/PLATOON.GRP", "atomic/PLATOON.GAM", "sw/SW.GRP", "sw/SW.RTS"])
    for path in required:
        if not (data / path).is_file():
            parser.error(f"Missing {path}")
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory(prefix="metal-returns-") as tmp:
        if args.portal_only:
            compare_portal(build(Path(tmp) / "duke", False, portal=True), data)
            return
        if args.batches:
            probe = build(Path(tmp) / "duke", False)
            level = ("shareware", 1, 1) if args.batches == "duke" else "aftershock"
            compare_batches(probe, data, level)
            return
        voxel_cases = [("polymer", "voxels", f) for f in (0, 5)]
        for sw in ((False,) if args.voxels_only else (True, False)):
            probe = build(Path(tmp) / ("sw" if sw else "duke"), sw)
            if sw:
                cases = [(renderer, i, 0) for renderer in ("sw", "sw-polymer") for i in range(1, 5)]
            elif args.voxels_only:
                cases = voxel_cases
            else:
                cases = [("polymer", ("platoon", 1, 2), 0), ("native", "aftershock", 0),
                         ("native", "aftershock", 5), ("polymer", "aftershock", 0)] + voxel_cases
            for case in cases:
                digests = capture(probe, data, *case)
                print("PASS", *case, digests[0], flush=True)
            if not sw and args.engine_checks:
                engine_checks(probe, data)


if __name__ == "__main__":
    main()
