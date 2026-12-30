#!/usr/bin/env python3
"""Exercise failed audio startup, silent recovery and shutdown without a sound device."""
import os
from pathlib import Path
import subprocess
import tempfile

from qa_build import build_probe, replace_once


# Run before SDL opens a window. The Mac driver rejects three channels before
# enumerating any devices. The retry uses the same software clock as hidden QA.
CHECK = r'''
    initdivtables();
    unsetenv("EDUKE32_AUDIO_DISABLED");
    unsetenv("EDUKE32_METAL_QA_HIDDEN");
    for (int attempt = 0; attempt < 2; ++attempt)
    {
        if (FX_Init(8, 3, 44100, nullptr) == FX_Ok)
            return 10;
        if (FX_VoiceAvailable(0) || FX_SoundValidAndActive(1))
            return 11;
        if (FX_Shutdown() != FX_Ok)
            return 12;
    }
    setenv("EDUKE32_AUDIO_DISABLED", "1", 1);
    if (FX_Init(8, 2, 44100, nullptr) != FX_Ok || !FX_VoiceAvailable(0))
        return 13;
    if (FX_Shutdown() != FX_Ok || FX_VoiceAvailable(0) || FX_SoundValidAndActive(1))
        return 14;
    fprintf(stderr, "PASS audio startup failure, silent retry and shutdown\n");
    return 0;
'''


def instrument(name, text, sw):
    anchor = "    engineSetupLogging(argc, argv);"
    text = replace_once(text, '#include "build.h"', '#include "build.h"\n#include "fx_man.h"')
    return replace_once(text, anchor, anchor + CHECK)


def main():
    with tempfile.TemporaryDirectory(prefix="metal-audio-") as tmp:
        probe = build_probe(Path(tmp) / "audio", False,
                            {"sdlayer": Path("source/build/src/sdlayer.cpp")}, instrument, qa=False)
        env = dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_MAC_BACKGROUND_APP="1")
        proc = subprocess.run([probe], cwd=tmp, env=env, capture_output=True, text=True, timeout=30)
        log = proc.stdout + proc.stderr
        if proc.returncode or log.count("CoreAudio playback PCM format failed") != 2 or "PASS audio" not in log:
            raise SystemExit(f"Audio regression probe failed (exit {proc.returncode})\n{log[-1800:]}")
        print("PASS audio startup failure, silent retry and shutdown")


if __name__ == "__main__":
    main()
