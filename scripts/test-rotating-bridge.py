#!/usr/bin/env python3
"""Exercise a valid rotating bridge and stale controller slots without loading a map."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

from qa_build import build_probe, replace_once

REFERENCE_SHA256 = "8836d20d0cbb525d9474e8f964c1e278cbe9f3baa969f3e091e84ab55437a1d8"


# Use the game function and global arrays in a short-lived process. Leave tempang
# between sound endpoints so a valid switch does not open the sound system.
CHECK = r"""
int checkRotatingBridge()
{
#ifndef DEBUG_MAIN_ARRAYS
    // enginePreInit normally installs these pointers after SDL startup.
    static sectortype sectors[MAXSECTORS];
    static spritetype sprites[MAXSPRITES];
    sector = sectors;
    sprite = sprites;
#endif
    constexpr int sect = 1, index = 7;
    auto &bridge = sector[sect];
    auto &controller = sprite[index];
    bridge.lotag = ST_30_ROTATE_RISE_BRIDGE;
    controller.sectnum = sect;
    controller.statnum = STAT_EFFECTOR;
    controller.picnum = SECTOREFFECTOR;
    controller.lotag = SE_0_ROTATING_SECTOR;
    controller.extra = 1;
    actor[index].tempang = 1;

    auto operate = [&](int slot) {
        bridge.hitag = slot;
        G_OperateSectors(sect, -1);
        return controller.extra;
    };
    if (operate(index) != 3 || operate(index) != 1)
        return 10;
    if (operate(-1) != 1 || operate(MAXSPRITES) != 1)
        return 11;
    controller.statnum = MAXSTATUS;
    if (operate(index) != 1)
        return 12;

    controller.statnum = STAT_ACTOR;
    if (operate(index) != 1)
        return 13;
    controller.statnum = STAT_EFFECTOR;
    controller.sectnum = sect + 1;
    if (operate(index) != 1)
        return 14;
    controller.sectnum = sect;
    controller.picnum = SECTOREFFECTOR + 1;
    if (operate(index) != 1)
        return 15;
    controller.picnum = SECTOREFFECTOR;
    controller.lotag = SE_1_PIVOT;
    if (operate(index) != 1)
        return 16;
    controller.lotag = SE_0_ROTATING_SECTOR;
    return operate(index) == 3 ? 0 : 17;
}
"""


def instrument(name, text, sw):
    if name == "sector":
        return text + "\n" + CHECK
    anchor = "    engineSetupLogging(argc, argv);"
    return replace_once(text, anchor, anchor + "\n    extern int checkRotatingBridge();\n    return checkRotatingBridge();")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="Also test the original r10673 source/duke3d/src/sector.cpp")
    args = parser.parse_args()
    sources = {"sdlayer": Path("source/build/src/sdlayer.cpp"), "sector": Path("source/duke3d/src/sector.cpp")}
    with tempfile.TemporaryDirectory(prefix="rotating-bridge-") as tmp:
        if args.reference:
            original = args.reference.read_bytes()
            if hashlib.sha256(original).hexdigest() != REFERENCE_SHA256:
                parser.error("Expected the unmodified EDuke32 r10673 sector.cpp")

            def control(name, text, sw):
                return instrument(name, original.decode() if name == "sector" else text, sw)

            stock = build_probe(Path(tmp) / "reference", False, sources, control, qa=False)
            result = subprocess.run([stock], cwd=tmp, timeout=30)
            if result.returncode != 13:
                raise SystemExit(f"Expected the recycled actor to change in r10673, got exit {result.returncode}")
            print("PASS reproduced the r10673 change to an unrelated actor")
        probe = build_probe(Path(tmp) / "bridge", False, sources, instrument, qa=False)
        subprocess.run([probe], cwd=tmp, timeout=30, check=True)
    print("PASS rotating bridge, invalid index, freed slot, recycled actor, wrong sector, tile and effector type")


if __name__ == "__main__":
    main()
