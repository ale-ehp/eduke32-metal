#!/usr/bin/env python3
"""Exercise rotating bridge registration and activation without loading a map."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

from qa_build import build_probe, replace_once

REFERENCE_SHA256 = {
    "game": "378f143ace35adc21d2ada0a67a70715b4942ed398663cf67cedb1192c08e84b",
    "sector": "8836d20d0cbb525d9474e8f964c1e278cbe9f3baa969f3e091e84ab55437a1d8",
}


# Use the game functions and global arrays in a short-lived process. Leave tempang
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
    bridge.lotag = ST_30_ROTATE_RISE_BRIDGE;

    // The first rotator has no pivot with a matching tag. It must leave the
    // map's original sector tag alone, even though a different pivot exists.
    initspritelists();
    G_InitDynamicNames();
    auto effector = [&](int type, int tag) {
        int const slot = insertsprite(sect, STAT_DEFAULT);
        if (slot < 0)
            return -1;
        sprite[slot].picnum = SECTOREFFECTOR;
        sprite[slot].lotag = type;
        sprite[slot].hitag = tag;
        return slot;
    };
    int const pivot = effector(SE_1_PIVOT, 41);
    int const orphan = effector(SE_0_ROTATING_SECTOR, 42);
    int const paired = effector(SE_0_ROTATING_SECTOR, 41);
    if (pivot < 0 || orphan < 0 || paired < 0)
        return 18;
    bridge.hitag = 73;
    A_Spawn(-1, orphan);
    if (sprite[orphan].statnum != STAT_ACTOR)
        return 19;
    bool const registeredOrphan = bridge.hitag == orphan;
    if (!registeredOrphan && bridge.hitag != 73)
        return 21;
    // Test the valid pair even when running against the original game.cpp.
    A_Spawn(-1, paired);
    if (sprite[paired].statnum != STAT_EFFECTOR || sprite[paired].owner != pivot || bridge.hitag != paired)
        return 22;
    if (registeredOrphan)
        return 20;

    // Exercise activation independently of the slots assigned at spawn.
    auto &controller = sprite[index];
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
    if name == "game":
        return text
    anchor = "    engineSetupLogging(argc, argv);"
    return replace_once(text, anchor, anchor + "\n    extern int checkRotatingBridge();\n    return checkRotatingBridge();")


def run_probe(executable, directory, expected):
    # The deliberately unmatched rotator must still produce a mapping error.
    result = subprocess.run([executable], cwd=directory, timeout=30, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode != expected or result.stdout.count("Found lonely Sector Effector (lotag 0)") != 1:
        raise SystemExit(f"{executable.parent.name}: expected exit {expected} and one missing-pivot diagnostic, "
                         f"got exit {result.returncode}\n{result.stdout}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="Also test the original r10673 source/duke3d/src/sector.cpp")
    parser.add_argument("--reference-game", type=Path, help="Also test the original r10673 source/duke3d/src/game.cpp")
    args = parser.parse_args()
    sources = {"sdlayer": Path("source/build/src/sdlayer.cpp"), "sector": Path("source/duke3d/src/sector.cpp")}
    with tempfile.TemporaryDirectory(prefix="rotating-bridge-") as tmp:
        # Substitute one upstream translation unit at a time. An early spawn
        # failure would otherwise hide the independent activation failure.
        for name, path, expected, symptom in (
            ("game", args.reference_game, 20, "registration without a matching pivot"),
            ("sector", args.reference, 13, "activation of a recycled actor"),
        ):
            if not path:
                continue
            original = path.read_bytes()
            if hashlib.sha256(original).hexdigest() != REFERENCE_SHA256[name]:
                parser.error(f"Expected the unmodified EDuke32 r10673 {name}.cpp")

            def control(unit, text, sw, reference=name, source=original.decode()):
                return instrument(unit, source if unit == reference else text, sw)

            inputs = dict(sources)
            inputs[name] = Path(f"source/duke3d/src/{name}.cpp")
            stock = build_probe(Path(tmp) / name, False, inputs, control, qa=False)
            run_probe(stock, tmp, expected)
            print(f"PASS reproduced r10673 {symptom}")
        probe = build_probe(Path(tmp) / "bridge", False, sources, instrument, qa=False)
        run_probe(probe, tmp, 0)
    print("PASS unmatched rotator preserves the map tag, matched rotator registers its pivot and controller")
    print("PASS rotating bridge, invalid index, freed slot, recycled actor, wrong sector, tile and effector type")


if __name__ == "__main__":
    main()
