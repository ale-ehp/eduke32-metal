#!/usr/bin/env python3
"""Check Finder launcher archive discovery on macOS without opening any windows."""
import argparse
import json
import os
import plistlib
from pathlib import Path
import subprocess
import tempfile
import zipfile
import zlib


# Use the launcher's own discovery, selection and profile code. In the
# handoff test, provide a healthy runtime and audio device and stop at execv.
PROBE = r'''
#import <AppKit/AppKit.h>
#include <unistd.h>

static BOOL audioHelper;

static int checkHandoff(const char *file, char *const argv[])
{
    if (NSApp != nil || !file || !argv[0] || !getenv("EDUKE32_METAL_BETA_LAUNCHER"))
        _exit(10);
    if (getenv("TEST_AUDIO") && (strcmp(getenv("TEST_AUDIO"), "silent") ||
        !getenv("EDUKE32_AUDIO_DISABLED") || getenv("EDUKE32_AUDIO_OUTPUT_UID")))
        _exit(13);
    if (getenv("TEST_CHOICE"))
    {
        BOOL setup = NO;
        for (int i = 0; argv[i]; ++i)
            setup |= !strcmp(argv[i], "-setup");
        if (!setup || !getenv("EDUKE32_AUDIO_DISABLED"))
            _exit(11);
    }
    _exit(0);
}

#define execv checkHandoff
#define main launcher_main
#import "metal-beta-launch.m"
#undef main
#undef execv

NSURL *EDuke32CheckDependencies(NSURL *bundle, NSURL *support, BOOL show, BOOL textOnly, int *status)
{
    *status = 0;
    return bundle;
}

EDuke32AudioChoice EDuke32ChooseAudioOutput(NSURL *support, BOOL show)
{
    char const *response = getenv("TEST_AUDIO");
    if (response)
    {
        if (!show) _exit(14);
        if (!allowDialogs)
        {
            EDuke32PrepareLauncherDialog();
            return EDuke32AudioCancelled;
        }
        if (!audioHelper) _exit(15);
        if (!strcmp(response, "cancel")) return EDuke32AudioCancelled;
        if (!strcmp(response, "silent")) return EDuke32AudioPlaySilent;
        return EDuke32AudioReady;
    }
    return allowDialogs && getenv("TEST_CHOICE") ? EDuke32AudioPlaySilent : EDuke32AudioReady;
}

int main(int argc, char **argv)
{
    @autoreleasepool
    {
        if (argc > 1 && !strcmp(argv[1], "--dialog"))
        {
            if (getenv("TEST_AUDIO"))
            {
                audioHelper = YES;
                return launcher_main(argc, argv);
            }
            // Substitute a selection for a click in the child process. The
            // real helper writes the reply and the parent validates it.
            char *choice = getenv("TEST_CHOICE");
            if (!choice) return 12;
            if (!*choice) return 0;
            char *selected[] = {argv[0], argv[1], "--game-data", choice, "--setup", NULL};
            return launcher_main(5, selected);
        }
        if (argc > 1 && !strcmp(argv[1], "--handoff"))
        {
            int status = launcher_main(argc-1, argv+1);
            return getenv("TEST_CHOICE") && !*getenv("TEST_CHOICE") ? status : 20 + status;
        }
        if (argc != 2) return 2;
        NSArray *choices = gameChoicesAt([NSURL fileURLWithPath:@(argv[1])]) ?: @[];
        for (NSDictionary *item in choices)
            if (!validGame(item[@"Game"], item[@"Archive"])) return 3;
        NSData *data = [NSJSONSerialization dataWithJSONObject:choices options:0 error:nil];
        return data && fwrite(data.bytes, 1, data.length, stdout) == data.length ? 0 : 4;
    }
}
'''


def check_group_info(root, launcher, env):
    """Run the actual EDuke32 group scan before SDL initialization, twice per case."""
    from qa_build import build_probe, replace_once

    def instrument(name, text, sw):
        if name == "grpscan":
            return text + r'''
int checkGroupInfo(char const *directory, char const *expected)
{
    initcrc32table();
    if (addsearchpath(directory) < 0 || ScanGroups())
        return 30;
    auto const group = foundgrps;
    bool const ok = group && !group->next && !Bstrcmp(group->filename, "fury.grp")
        && group->type->defname && !Bstrcmp(group->type->defname, expected);
    FreeGroups();
    return ok ? 0 : 31;
}
'''
        start = "    engineSetupLogging(argc, argv);"
        return replace_once(text, start, start + r'''
    extern int checkGroupInfo(char const *, char const *);
    return argc == 3 ? checkGroupInfo(argv[1], argv[2]) : 32;''')

    sources = {"grpscan": Path("source/duke3d/src/grpscan.cpp"), "sdlayer": Path("source/build/src/sdlayer.cpp")}
    engine = build_probe(root / "scan", False, sources, instrument, qa=False)
    for game, definition in (("IonFury", "fury.def"), ("Aftershock", "ashock.def")):
        data = root / game
        data.mkdir()
        archive = data / "fury.grp"
        with zipfile.ZipFile(archive, "w") as sample:
            for entry in ("scripts/main.con", definition):
                sample.writestr(entry, b"")
        contents = archive.read_bytes()
        crc = zlib.crc32(contents)
        size = len(contents)
        profile = Path(env["EDUKE32_METAL_BETA_SUPPORT"]) / "Profiles" / game

        def custom(length=size, checksum=crc):
            return (f'grpinfo {{ name "Override" defname "custom.def" size {length} '
                    f'crc 0x{checksum:08X} flags 1664 dependency 0 }}\n')

        comment = f"// crc 0x{crc:08X}\n"
        cases = (("absent", "", definition), ("comment", comment, definition),
                 ("wrong size", custom(size+1), definition),
                 ("two records", custom(size+1) + custom(size, crc ^ 1), definition),
                 ("valid", comment + custom(), "custom.def"), ("removed", "", definition),
                 ("legacy name", custom(), "custom.def"), ("updated archive", custom(), "custom.def"),
                 ("profile edit", "", "custom.def"))
        legacy = profile / "selected-game.grpinfo"
        for label, body, expected in cases:
            companion = data / ("fury.grpinfo" if game == "IonFury" else "z-local.grpinfo")
            if label in ("legacy name", "updated archive"):
                # Upgrade a profile made by 0.1.24 without hiding the user's
                # same-named file in the game directory.
                (profile / "selected-game.grpinfo.fallback").rename(legacy)
                if label == "updated archive":
                    legacy.write_text(legacy.read_text().replace(f"size {size}", "size 12"))
                companion = data / legacy.name
            elif label == "profile edit":
                (data / legacy.name).unlink()
                legacy.write_text(custom())
            if body:
                companion.write_text(body)
            elif companion.exists():
                companion.unlink()
            subprocess.run([launcher, "--handoff", "--game-data", archive], env=env, cwd=root,
                           check=True, timeout=30)
            if label == "profile edit" and legacy.read_text() != custom():
                raise RuntimeError("The launcher replaced a custom profile record")
            cache = profile / "grpfiles.cache"
            if cache.exists():
                cache.unlink()
            for attempt in ("fresh", "cached"):
                result = subprocess.run([engine, data, expected], cwd=profile, env=dict(
                    env, EDUKE32_METAL_BETA_FIXED_GAME="1"), timeout=30)
                if result.returncode:
                    raise RuntimeError(f"{game}, {label}, {attempt}: expected {expected}, status {result.returncode}")
                if not cache.is_file() or "fury.grp" not in cache.read_text():
                    raise RuntimeError("The scan did not cache the test group")
            if archive.read_bytes() != contents or (companion.read_text() if companion.exists() else "") != body:
                raise RuntimeError("The original game files changed")
        print(f"PASS {game} metadata fallback and custom definition, fresh and cached scans")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sw-grp", type=Path, help="Optional path to a local Shadow Warrior base archive")
    parser.add_argument("--engine-checks", action="store_true", help="Check group selection after ./build-metal.sh")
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

        # A dialog-free launch must leave NSApplication to the engine. Start
        # a new process for the saved choice so it has to read Game.plist.
        env = dict(os.environ, EDUKE32_METAL_BETA_SUPPORT=str(root / "support"))
        for selection in (["--game-data", duke], [], ["--game-data", fury], []):
            subprocess.run([probe, "--handoff", *selection, "-nosetup"], env=env, cwd=root,
                           check=True, timeout=30)
        print("PASS explicit and saved games reach execv without an NSApplication")

        prefs = root / "support/Game.plist"
        previous = prefs.read_bytes()
        command = [probe, "--handoff", "--choose-game"]
        subprocess.run(command, env=dict(env, TEST_CHOICE=""), cwd=root, check=True, timeout=30)
        if prefs.read_bytes() != previous:
            raise RuntimeError("Cancel changed the active game")
        subprocess.run(command, env=dict(env, TEST_CHOICE=str(duke)), cwd=root, check=True, timeout=30)
        if plistlib.loads(prefs.read_bytes())["Game"] != "DukeNukem3D":
            raise RuntimeError("The selection did not reach the engine process")
        print("PASS dialog handoff, setup and silent choices, cancellation preserves the profile")

        # A normal return from launcher_main is tagged 20 by the probe.
        # Only the silent choice should reach the engine, which exits with 0.
        for choice, expected in (("saved", 20), ("cancel", 20), ("silent", 0)):
            audio = dict(env, TEST_AUDIO=choice, EDUKE32_AUDIO_OUTPUT_UID="stale")
            result = subprocess.run([probe, "--handoff", "--audio-output"], env=audio, cwd=root, timeout=30)
            if result.returncode != expected:
                raise RuntimeError(f"Audio Output {choice}: unexpected handoff, status {result.returncode}")
        print("PASS Audio Output handoff after save, cancel and Play Without Audio")

        if args.sw_grp:
            source = args.sw_grp.resolve(strict=True)
            sw = root / "SW.GRP"
            sw.symlink_to(source)
            (games / "sw.grp").symlink_to("../SW.GRP")
            check(sw, ("ShadowWarrior", source))
            check(folder, ("DukeNukem3D", duke), ("IonFury", fury), ("ShadowWarrior", source))
            print("PASS Shadow Warrior archive through direct and nested links")

        if args.engine_checks:
            check_group_info(root, probe, env)


if __name__ == "__main__":
    main()
