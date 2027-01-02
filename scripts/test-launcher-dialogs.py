#!/usr/bin/env python3
"""Exercise the launcher and its helper without opening a window, mixer or game."""
import argparse
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile

from qa_build import ROOT, replace_once

APPLE = ROOT / "platform/Apple"

# The parent launches a real copy of itself for each dialog. Substitute
# AppKit controls, CoreAudio discovery, dependency checks and the final exec.
PROBE = r"""
#import <AppKit/AppKit.h>
#include <unistd.h>
#include "metal-beta-dependencies.h"
#include "coreaudio_outputs.h"

@interface TestAlert : NSObject
@property(copy) NSString *messageText, *informativeText;
@property(strong) id accessoryView;
@property int count, button;
@end
@implementation TestAlert
- (void)addButtonWithTitle:(NSString *)title
{
    char const *option = getenv("QA_OPTION");
    if (option && [title isEqual:@(option)])
    {
        if ([title isEqual:@"Play Shadow Warrior"] &&
            (self.count || ![self.informativeText containsString:@"Options → Screen Menu"]))
            _exit(33);
        self.button = NSAlertFirstButtonReturn + self.count;
    }
    if ([title isEqual:@"Play Without Audio"] || [title isEqual:@"Use This Output"])
        self.button = getenv("QA_CANCEL") ? NSAlertSecondButtonReturn : NSAlertFirstButtonReturn;
    ++self.count;
}
- (NSModalResponse)runModal
{
    if (!self.button) _exit(32);
    return self.button;
}
@end

NSURL *EDuke32CheckDependencies(NSURL *bundle, NSURL *support, BOOL show, BOOL textOnly, int *status)
{
    *status = 0;
    return bundle;
}

static int recordLaunch(const char *file, char *const argv[])
{
    int setup = 0, skip = 0;
    for (int i = 0; argv[i]; ++i)
    {
        setup |= !strcmp(argv[i], "-setup");
        skip |= !strcmp(argv[i], "-nosetup");
    }
    if (NSApp || (getenv("EDUKE32_AUDIO_DISABLED") && getenv("EDUKE32_AUDIO_OUTPUT_UID")))
        _exit(34);
    fprintf(stderr, "ENGINE %s %d %d %d\n", strstr(file, "voidsw") ? "sw" : "duke",
            setup, skip, !!getenv("EDUKE32_AUDIO_DISABLED"));
    _exit(0);
}
#define execv recordLaunch
#define NSAlert TestAlert
"""

PICKER = r"""
@interface TestItem : NSObject
@property(strong) id representedObject;
@end
@implementation TestItem
@end
@interface TestPicker : NSObject
@property(strong) TestItem *selectedItem, *lastItem;
@end
@implementation TestPicker
- (instancetype)initWithFrame:(NSRect)frame pullsDown:(BOOL)down { return [super init]; }
- (void)addItemWithTitle:(NSString *)title
{
    self.lastItem = [TestItem new];
    if (!self.selectedItem || getenv("QA_DEVICE"))
        self.selectedItem = self.lastItem;
}
- (void)selectItem:(TestItem *)item { self.selectedItem = item; }
@end
#define NSPopUpButton TestPicker
"""


def compile_launcher(binary, mock_sw):
    launch = (APPLE / "metal-beta-launch.m").read_text()
    launch = replace_once(launch, """    NSApplication *app = NSApplication.sharedApplication;
    [app setActivationPolicy:dialogPolicy];
    [app activate];""", "")
    launch = replace_once(launch, "(NSEvent.modifierFlags & NSEventModifierFlagOption) != 0",
                         'getenv("QA_OPTION") != NULL')
    if mock_sw:
        # The archive test covers real SW identification separately.
        launch = replace_once(launch, "if (isShadowWarriorArchive(url))",
                              'if ([url.lastPathComponent isEqual:@"fixture-sw.grp"])')
    audio = (APPLE / "metal-beta-audio.m").read_text()
    audio = replace_once(audio, "AudioDeviceID systemOutput = edukeDefaultAudioOutput();", "")
    audio = replace_once(audio, "BOOL systemOutputSupported = edukeAudioQueueRate(systemOutput);",
                         'BOOL systemOutputSupported = !getenv("QA_NO_DEVICE");')
    audio = replace_once(audio, "edukeAudioQueueRate(edukeAudioOutputForUID((__bridge CFStringRef)uid))",
                         '[uid isEqual:@"test-output"]')
    audio = replace_once(audio, "NSArray<NSDictionary *> *outputs = playbackOutputs();",
                         'NSArray *outputs = getenv("QA_DEVICE") ? '
                         '@[@{@"name": @"Test", @"uid": @"test-output"}] : @[];')
    subprocess.run(["clang", "-O2", "-fobjc-arc", "-Wl,-dead_strip", "-framework", "Cocoa",
                    "-framework", "CoreAudio", "-lz", "-I", APPLE, "-I", ROOT / "source/audiolib/include",
                    "-x", "objective-c", "-", "-o", binary],
                   input="\n".join((PROBE, launch, PICKER, audio)), text=True, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sw-grp", type=Path, help="Use a real SW archive instead of simulated identification")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="dialog choices ") as tmp:
        folder = Path(tmp)
        binary = folder / "launcher"
        compile_launcher(binary, not args.sw_grp)
        duke = folder / "DUKE3D.GRP"
        duke.write_bytes(b"KenSilverman")
        sw = args.sw_grp.resolve(strict=True) if args.sw_grp else folder / "fixture-sw.grp"
        if not args.sw_grp:
            sw.write_bytes(b"KenSilverman")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("EDUKE32_", "QA_", "DYLD_"))}
        env.update(HOME=tmp, CFFIXED_USER_HOME=tmp, EDUKE32_METAL_BETA_SUPPORT=str(folder / "support"),
                   EDUKE32_AUDIO_OUTPUT_UID="stale")
        prefs = folder / "support/Audio Output.plist"

        def run(expected, *flags, option=None, absent=False, cancel=False, device=False):
            scenario = env.copy()
            if option:
                scenario["QA_OPTION"] = option
            for key, enabled in (("QA_NO_DEVICE", absent), ("QA_CANCEL", cancel), ("QA_DEVICE", device)):
                if enabled:
                    scenario[key] = "1"
            result = subprocess.run([binary, *flags], cwd=folder, env=scenario, timeout=30,
                                    capture_output=True, text=True)
            actual = [line[7:] for line in result.stderr.splitlines() if line.startswith("ENGINE ")]
            if result.returncode or actual != ([expected] if expected else []):
                raise RuntimeError(f"{flags} {option}: expected {expected}, exit {result.returncode}\n{result.stderr}")

        run("duke 0 0 0", "--game-data", duke)
        for flags, option in (((), None), (("--audio-output",), None), ((), "Audio Output…")):
            run("duke 0 0 1", *flags, option=option, absent=True)
            run(None, *flags, option=option, absent=True, cancel=True)
        if prefs.exists():
            raise RuntimeError("A silent session or cancellation created an audio preference")
        run(None, "--audio-output", device=True)
        saved = prefs.read_bytes()
        if plistlib.loads(saved)["DeviceUID"] != "test-output":
            raise RuntimeError("The chosen output was not saved")
        run(None, option="Audio Output…", cancel=True)
        if prefs.read_bytes() != saved:
            raise RuntimeError("Cancelling changed the selected device")
        run(None, option="Audio Output…")
        if plistlib.loads(prefs.read_bytes())["DeviceUID"] != "":
            raise RuntimeError("Saving the default output retained an explicit device")
        print("PASS silent launch, cancellation, device selection and default output")

        run("duke 1 0 0", option="Startup Setup…")
        run("sw 0 1 0", "--game-data", sw, option="Play Shadow Warrior")
        run("sw 0 1 0", option="Play Shadow Warrior")
        run("duke 1 0 0", "--game-data", duke, option="Startup Setup…")
        run("duke 1 0 0", option="Startup Setup…")
        print("PASS Option choices for saved and explicit archives")


if __name__ == "__main__":
    main()
