#!/usr/bin/env python3
"""Check Finder launcher archive discovery on macOS without opening any windows."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile


# Use the launcher's own discovery and profile checks. Dead stripping drops
# the application entry point and the interactive setup and recovery paths.
PROBE = r'''
#define main launcher_main
#import "metal-beta-launch.m"
#undef main

int main(int argc, char **argv)
{
    @autoreleasepool
    {
        if (argc != 2) return 2;
        NSArray *choices = gameChoicesAt([NSURL fileURLWithPath:@(argv[1])]) ?: @[];
        for (NSDictionary *item in choices)
            if (!validGame(item[@"Game"], item[@"Archive"])) return 3;
        NSData *data = [NSJSONSerialization dataWithJSONObject:choices options:0 error:nil];
        return data && fwrite(data.bytes, 1, data.length, stdout) == data.length ? 0 : 4;
    }
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sw-grp", type=Path, help="Optional path to a local Shadow Warrior base archive")
    args = parser.parse_args()
    apple = Path(__file__).resolve().parents[1] / "platform/Apple"
    with tempfile.TemporaryDirectory(prefix="archive café ") as tmp:
        root = Path(tmp)
        probe = root / "probe"
        subprocess.run(["clang", "-O2", "-fobjc-arc", "-Wl,-dead_strip", "-framework", "Cocoa",
                        "-lz", "-I", apple, "-x", "objective-c", "-", "-o", probe],
                       input=PROBE, text=True, check=True)

        def identity(game, archive):
            # Foundation and Python may spell the same Unicode path differently.
            info = archive.stat()
            return game, info.st_dev, info.st_ino

        def check(path, *expected):
            choices = json.loads(subprocess.check_output([probe, path], timeout=30))
            if any(Path(item["Archive"]).is_symlink() for item in choices):
                raise RuntimeError(f"Launcher retained a link instead of its target for {path}")
            actual = sorted(identity(item["Game"], Path(item["Archive"])) for item in choices)
            if actual != sorted(identity(*item) for item in expected):
                raise RuntimeError(f"Unexpected game choices for {path}: {choices}")

        games = root / "games"
        games.mkdir()
        # Only the discovery signatures are needed. No game content is used.
        duke = games / "DUKE3D.GRP"
        duke.write_bytes(b"KenSilverman")
        fury = games / "fury.grp"
        with zipfile.ZipFile(fury, "w") as archive:
            for name in ("scripts/main.con", "fury.def"):
                archive.writestr(name, b"")
        (games / "second.grp").symlink_to(duke.name)
        (games / "broken.grp").symlink_to("missing.grp")
        (games / "unsupported.grp").write_bytes(b"KenSilverman")
        folder = root / "linked games"
        folder.symlink_to(games.name, target_is_directory=True)
        check(folder, ("DukeNukem3D", duke), ("IonFury", fury))
        check(folder / "second.grp", ("DukeNukem3D", duke))
        check(folder / "broken.grp")
        copy = games / "copy.grp"
        copy.write_bytes(fury.read_bytes())
        check(folder, ("DukeNukem3D", duke), ("IonFury", fury), ("IonFury", copy))
        copy.unlink()
        print("PASS linked folder, duplicate target, distinct copies and unsupported files")

        if args.sw_grp:
            source = args.sw_grp.resolve(strict=True)
            sw = root / "SW.GRP"
            sw.symlink_to(source)
            (games / "sw.grp").symlink_to("../SW.GRP")
            check(sw, ("ShadowWarrior", source))
            check(folder, ("DukeNukem3D", duke), ("IonFury", fury), ("ShadowWarrior", source))
            print("PASS Shadow Warrior archive through direct and nested links")


if __name__ == "__main__":
    main()
