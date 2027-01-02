#!/usr/bin/env python3
"""Check owner-specific MD3/KVX geometry and shadows in Duke shareware E1L1."""
import argparse
import configparser
import hashlib
import importlib
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

from qa_build import ROOT, build_probe, replace_once

returns = importlib.import_module("qa-metal-returns")
# Look at the object, then at the floor below it. A shadow outside the
# camera would give equal frames for both shapes and invalidate the test.
OBJECT_VIEW = "28032,39744,-5500,1536,100,313"
FLOOR_VIEW = "28032,39744,-5500,1723,36,313"
MD3 = ('model "beta-tetrahedron.md3" { scale 0.8 skin { pal 0 file "beta-checker.png" } '
       'frame { name "fixture" tile 1051 pal %i } }')
KVX = 'model "box.kvx" { scale 2.0 frame { name "box" tile 1051 pal %i } }'

# Supply the final temporary sprite, including the zero-height shadow
# convention. test-voxel-resources.py covers the earlier choice to flatten.
SPRITE = r"""
    for (int k = 0; k < spritesortcnt; ++k)
    {
        auto &t = tsprite[k];
        if ((unsigned)t.owner >= MAXSPRITES || t.picnum != 1051)
            continue;
        sprite[t.owner].pal = atoi(Bgetenv("QA_OWNER_PAL"));
        t.pal = atoi(Bgetenv("QA_DRAW_PAL"));
        if (Bgetenv("QA_SHADOW"))
        {
            t.yrepeat = 0;
            t.clipdist |= TSPR_FLAGS_MDHACK | TSPR_FLAGS_NO_GLOW;
            t.shade = 127;
            t.cstat |= CSTAT_SPRITE_TRANSLUCENT | CSTAT_SPRITE_TRANSLUCENT_INVERT;
            t.z = getflorzofslope(t.sectnum, t.x, t.y);
        }
    }
"""


def instrument(name, text, sw):
    if name in ("metal_backend", "polymost_metal"):
        return returns.instrument(name, text, sw)
    if name == "game":
        text = returns.instrument(name, text, sw)
        text = replace_once(text, "static const int turns[] = {0, 256, -256, 0};",
                            "static const int turns[] = {0, 0, 0, 0};")
        key = "    g_spriteStat.numonscreen = spritesortcnt;"
        return replace_once(text, key, SPRITE + key)

    if name == "polymer":
        # Negative control. Force only the lookup to use the temporary
        # palette. The draw still receives one correctly typed mapping.
        text = replace_once(text, "    auto const *mapping = md_sprite_mapping(tspr);", """
    auto copy = *tspr;
    if (tspr->picnum == 1051 && Bgetenv("QA_TEMP_PALETTE"))
        copy.owner = MAXSPRITES;
    auto const *mapping = md_sprite_mapping(&copy);""")

    # Record the actual draw calls, after model selection and skin loading.
    for call, kind in (("m->qcnt*6, GL_UNSIGNED_INT, nullptr", "KVX"),
                       ("m->qcnt*2*3, GL_UNSIGNED_INT, 0", "KVX"),
                       ("s->numtris * 3, GL_UNSIGNED_INT, 0", "MD3"),
                       ("s->numtris * 3, GL_UNSIGNED_SHORT, 0", "MD3"),
                       ("s->numtris * 3, GL_UNSIGNED_SHORT, m->vindexes", "MD3")):
        key = f"glDrawElements(GL_TRIANGLES, {call});"
        if key in text:
            trace = (f'\n    if (tspr->picnum == 1051) fprintf(stderr, "QA model {kind} %d %d\\n", '
                     '(int)sprite[tspr->owner].pal, (int)tspr->pal);')
            text = replace_once(text, key, key + trace)
    return text


def make_box(path):
    # A single solid slab per column. X offsets include both offset tables.
    side = 20
    columns = b"".join(bytes([0, side, 63] + [40 + (x + y + z) % side for z in range(side)])
                       for x in range(side) for y in range(side))
    offsets = (side + 1) * (4 + 2 * side)
    xoff = b"".join(struct.pack("<I", offsets + i * (side + 3) * side) for i in range(side + 1))
    yoff = b"".join(struct.pack("<H", i * (side + 3)) for i in range(side + 1)) * side
    raw = struct.pack("<6i", *([side] * 3), *([side * 128] * 3)) + xoff + yoff + columns
    palette = b"".join(bytes((i % 64, 40, 25)) for i in range(256))
    path.write_bytes(struct.pack("<I", len(raw)) + raw + palette)


def capture(probe, archive, mode, reverse, owner, draw, shadow, *, control=False):
    with tempfile.TemporaryDirectory(dir=probe.parent) as tmp:
        folder = Path(tmp)
        subprocess.run([sys.executable, ROOT / "scripts/make-duke-fixtures.py", folder], check=True)
        make_box(folder / "box.kvx")
        base, variant = (KVX, MD3) if reverse else (MD3, KVX)
        (folder / "mix.def").write_text(base % 0 + "\n" + variant % 21 + "\n")
        cfg = configparser.ConfigParser()
        cfg.optionxform = str
        cfg.read(ROOT / "scripts/qa-default.cfg")
        cfg["Screen Setup"].update(ScreenMode="0", ScreenWidth="3840", ScreenHeight="2160",
                                   MetalRenderer=str(mode))
        with (folder / "eduke32.cfg").open("w") as stream:
            cfg.write(stream)
        (folder / "autoexec.cfg").write_text(
            "r_vsync 0\nr_maxfps -2\nr_showfps 0\nr_models 1\nr_voxels 1\nr_texfilter 0\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("EDUKE32_", "ION_", "DYLD_", "QA_"))}
        env.update(HOME=tmp, CFFIXED_USER_HOME=tmp, SDL_AUDIODRIVER="dummy", SDL_MAC_BACKGROUND_APP="1",
                   EDUKE32_AUDIO_DISABLED="1", EDUKE32_METAL_QA_HIDDEN="1", EDUKE32_METAL_QA_OFFSCREEN="1",
                   EDUKE32_METAL_QA_COMPARE="1", EDUKE32_METAL_BENCH=str(folder / "capture"),
                   EDUKE32_METAL_QA_CAMERA=FLOOR_VIEW if shadow else OBJECT_VIEW,
                   QA_OWNER_PAL=str(owner), QA_DRAW_PAL=str(draw))
        if shadow:
            env["QA_SHADOW"] = "1"
        if control:
            env["QA_TEMP_PALETTE"] = "1"
        cmd = [probe, "-usecwd", "-metal-profile", "-nosetup", "-noautoload", "-nologo", "-ns", "-nm",
               "-j", archive.parent, "-gamegrp", archive.name, "-v1", "-l1", "-h", "mix.def"]
        result = subprocess.run(cmd, cwd=folder, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=90)
        log = result.stdout.decode(errors="replace")
        renderer = 4 if mode == 4 else 3
        x, y, z, angle, horizon, sector = map(int, env["EDUKE32_METAL_QA_CAMERA"].split(","))
        pose = f"{x} {y} {z} {angle << 16} {horizon << 16} {sector} mode {renderer}"
        if (result.returncode or "ERROR|" in log or "EDuke32 QA EGL pbuffer 3840x2160" not in log
                or "ANGLE Metal Renderer" not in log or "E1L1:" not in log
                or re.findall(r"^QA cam (.*)$", log, re.M) != [f"{i} {pose}" for i in range(4)]):
            raise RuntimeError(f"Unexpected rendering path, exit {result.returncode}\n{log[-1200:]}")
        selector = draw if control else owner
        selected = variant if selector == 21 else base
        kind = "KVX" if selected == KVX else "MD3"
        actual = set(re.findall(r"^QA model (\w+) (\d+) (\d+)$", log, re.M))
        if actual != {(kind, str(owner), str(draw))}:
            raise RuntimeError(f"Expected {kind} with owner {owner}, draw {draw}. Observed {actual}")
        frames = sorted(folder.glob("capture.*.raw"))
        if len(frames) != 4 or any(p.stat().st_size != returns.SIZE for p in frames):
            raise RuntimeError("Incomplete RGBA capture")
        hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in frames}
        if len(hashes) != 1:
            raise RuntimeError(f"Unstable {kind} at owner {owner}, draw {draw}, shadow {shadow}")
        return kind, hashes.pop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Local Duke Nukem 3D shareware DUKE3D.GRP")
    archive = parser.parse_args().archive.resolve(strict=True)
    sources = {n: Path(f"source/build/src/{n}.mm") for n in ("metal_backend", "polymost_metal")}
    sources.update({n: Path(f"source/build/src/{n}.cpp") for n in ("mdsprite", "voxmodel", "polymer")})
    sources["game"] = Path("source/duke3d/src/game.cpp")
    with tempfile.TemporaryDirectory(prefix="model-palettes-") as tmp:
        probe = build_probe(Path(tmp) / "probe", False, sources, instrument)
        for mode, label in ((4, "Polymer"), (5, "Polymost ANGLE")):
            for shadow in (False, True):
                # Match a shape across both definition orders at a common tint.
                # It must produce a different frame from the other shape.
                seen = {}
                cases = [(21, 4), (0, 4)] if shadow else [(21, 4), (0, 4), (21, 0), (0, 21)]
                for reverse in (False, True):
                    for owner, draw in cases:
                        kind, digest = capture(probe, archive, mode, reverse, owner, draw, shadow)
                        if draw == 4 and seen.setdefault(kind, digest) != digest:
                            raise RuntimeError(f"Definition order changed {label} {kind} pixels")
                        print(label, "shadow" if shadow else "object", owner, draw, kind, digest, flush=True)
                if len(seen) != 2 or seen["MD3"] == seen["KVX"]:
                    raise RuntimeError(f"Indistinguishable shapes in {label}, shadow={shadow}")
                if mode == 4:
                    kind, wrong = capture(probe, archive, mode, False, 21, 4, shadow, control=True)
                    if kind != "MD3" or wrong != seen["MD3"]:
                        raise RuntimeError("The temporary-palette control did not reproduce the wrong shape")
                    print("CONTROL Polymer", "shadow" if shadow else "object", kind, wrong, flush=True)
            print(f"PASS {label} mixed models and shadows, 12 cases × 4 frames", flush=True)


if __name__ == "__main__":
    main()
