#!/usr/bin/env python3
"""Check the contribution of a controlled point light to Ion Fury voxels on 0.1.21."""
import argparse
import importlib.util
from pathlib import Path
import re
import sys
import tempfile


# Add a point light at the medkit camera. A load between startup and capture
# can reset the light array, so restore the fixture if the engine removes it.
LIGHT = r'''
    static int fixtureId = -1;
    if (daposx == 49541 && daposy == -63788 && dacursectnum == 674 &&
        (fixtureId < 0 || !prlights[fixtureId].flags.active))
    {
        _prlight point {};
        point.sector = dacursectnum;
        point.x = daposx;
        point.y = daposy;
        point.z = daposz;
        point.color[0] = 255;
        point.color[1] = 128;
        point.color[2] = 48;
        point.owner = -1;
        point.range = 4096;
        point.priority = PR_LIGHT_PRIO_MAX;
        point.horiz = 100;
        fixtureId = polymer_addlight(&point);
        if (fixtureId < 0) abort();
        fprintf(stderr, "QA point light added\n");
    }
'''

# Keep the rest of the world lit. Only the second medkit view omits light
# contributions to voxel models. The mesh and material selection stay on.
SELECT = r'''
    extern int qaView;
    int const candidateCount = polymer_modellights(lights, center, radius);
    int const count = qaView == 1 ? 0 : candidateCount;
    if (candidateCount)
        fprintf(stderr, "QA voxel lights %d %d %d\n", qaView, candidateCount, count);
'''


def verify_light_passes(log):
    hits = [(int(v), int(n), int(active)) for v, n, active in
            re.findall(r"QA voxel lights (\d+) (\d+) (\d+)", log)]
    if "QA point light added" not in log or not {0, 1, 3} <= {v for v, n, _ in hits if n}:
        raise RuntimeError("The test light did not reach models in all three medkit views")
    for view, candidates, active in hits:
        if active != (0 if view == 1 else candidates):
            raise RuntimeError("Unexpected voxel lighting state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Parent of fury/fury.grp and fury/fury.grpinfo")
    args = parser.parse_args()
    scripts = Path.cwd() / "scripts"
    sources = scripts / "qa-metal-returns.py"
    if not sources.exists() or not (Path.cwd() / ".build/obj-metal-startup").is_dir():
        parser.error("Run from the root of a built EDuke32 Metal 0.1.21 Beta source tree")
    for filename in ("fury.grp", "fury.grpinfo"):
        if not (args.data / "fury" / filename).is_file():
            parser.error(f"Missing fury/{filename}")
    sys.path.insert(0, str(scripts))
    spec = importlib.util.spec_from_file_location("returns", sources)
    qa = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(qa)
    qa.DUKE_CAMERA = qa.replace_once(qa.DUKE_CAMERA, "usevoxels = qaView != 1;", "usevoxels = 1;")
    stock_verify = qa.verify

    def verify(directory, renderer, expected, texture_filter, voxel_view):
        verify_light_passes((directory / "boot.log").read_text(errors="replace"))
        return stock_verify(directory, renderer, expected, texture_filter, voxel_view)

    def instrument(name, text, sw):
        if name != "polymer":
            return qa.instrument(name, text, sw)
        anchor = "    const auto sampleStart = profilePhases ? timerGetFractionalTicks() : 0.;"
        text = qa.replace_once(text, anchor, LIGHT + anchor)
        return qa.replace_once(text, "    int const count = polymer_modellights(lights, center, radius);", SELECT)

    qa.verify = verify
    files = {n: Path(f"source/build/src/{n}.mm") for n in ("polymost_metal", "metal_backend")}
    files.update(game=Path("source/duke3d/src/game.cpp"), polymer=Path("source/build/src/polymer.cpp"))
    with tempfile.TemporaryDirectory(prefix="voxel-light-") as work:
        probe = qa.build_probe(Path(work) / "duke", False, files, instrument)
        for texture_filter in (0, 5):
            digests = qa.capture(probe, args.data.resolve(), "polymer", "voxels", texture_filter)
            print("PASS controlled voxel lighting", texture_filter, digests[0], flush=True)


if __name__ == "__main__":
    main()
