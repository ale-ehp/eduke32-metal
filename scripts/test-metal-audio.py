#!/usr/bin/env python3
"""Exercise audio startup, decoder failures and shutdown without a sound device."""
import os
from pathlib import Path
import subprocess
import tempfile

from qa_build import build_probe, replace_once


# Run before SDL opens a window. The Mac driver rejects three channels before
# enumerating any devices. The retry uses the same software clock as hidden QA.
CHECK = r'''
    if (argc == 2)
    {
        extern int checkAudio(char);
        return checkAudio(argv[1][0]);
    }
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


# Run the mixer on its paused dummy device. Stop individual voices, all sound
# effects and the entire mixer while workers are still preparing audio.
AUDIO = r"""
#include <thread>

static int callbacks;
static void countCallback(intptr_t) { ++callbacks; }

int checkAudio(char mode)
{
    initdivtables();
    if (FX_Init(1, 2, 44100, nullptr) != FX_Ok)
        return 40;
    SoundDriver_PCM_StopPlayback();
    MV_SetCallBack(countCallback);
    if (mode == 'x' || mode == 'v')
    {
        char data[64]{};
        auto play = mode == 'x' ? MV_PlayXMP : MV_PlayVorbis;
        for (bool kill : {false, true})
        {
            MV_Lock();
            int h = play(data, sizeof(data), -1, -1, 0, 255, 255, 255, 1, fix16_one, 0);
            if (h != 1 || !MV_Voices->task.valid())
                return 41;
            if (kill)
            {
                if (MV_Kill(h) != MV_Ok)
                    return 42;
                MV_Unlock();
            }
            else
            {
                MV_Unlock();
                MV_Voices->task.wait();
                if (MV_Voices->task.get() == MV_Ok)
                    return 43;
                MV_ServiceVoc();
            }
            if (MV_Locked || MV_Handles[0] || !LL::Empty(&VoiceList) || callbacks != (kill ? 2 : 1))
                return 44;
        }
        char pcm[1024]{};
        int h = MV_PlayRAW(pcm, sizeof(pcm), 44100, nullptr, nullptr, 0, 255, 255, 255, 1, fix16_one, 0);
        if (h != 1 || MV_Voices->task.valid())
            return 45;
        MV_ServiceVoc();
        if (!MV_VoicePlaying(h) || MV_Kill(h) != MV_Ok || callbacks != 3)
            return 46;
    }
    else if (mode == 'c')
    {
        // Empty ProTracker fixture. No instruments, events or samples.
        char module[1084 + 1024]{};
        module[950] = 1;
        Bmemcpy(module + 1080, "M.K.", 4);
        MV_LazyAlloc = 1;
        void *cached = nullptr;
        for (int attempt = 0; attempt < 3; ++attempt)
        {
            int h = MV_PlayXMP(module, sizeof(module), -1, -1, 0, 255, 255, 255, 1, fix16_one, 0);
            if (h != 1 || MV_Voices->task.get() != MV_Ok)
                return 51;
            MV_ServiceVoc();
            if (!MV_VoicePlaying(h) || MV_Kill(h) != MV_Ok || !MV_Voices->rawdataptr)
                return 52;
            if (attempt == 0)
                cached = MV_Voices->rawdataptr;
            if (attempt == 1)
            {
                if (cached != MV_Voices->rawdataptr)
                    return 53;
                auto voice = MV_AllocVoice(1);
                if (!voice || voice->rawdataptr || voice->rawdatasiz)
                    return 54;
                MV_PlayVoice(voice);
                MV_Kill(voice->handle, false);
            }
        }
        if (callbacks != 3)
            return 55;
    }
    else if (mode == 'k' || mode == 'm')
    {
        MV_Lock();
        int const priority = mode == 'm' ? MV_MUSIC_PRIORITY : 1;
        auto voice = MV_AllocVoice(priority);
        voice->priority = priority;
        async::event_task<int> pending;
        voice->task = pending.get_task().share();
        std::thread worker([&]{
            MV_PlayVoice(voice);
            pending.set(MV_Ok);
        });
        int result = MV_KillAllVoices(false);
        if (mode == 'm')
        {
            // Ordinary stop-all preserves music. The shutdown path drains it.
            if (result != MV_Ok || MV_Handles[0] != voice)
                result = MV_Error;
            else
                result = MV_StopVoices(false, true);
        }
        bool stopped = MV_Handles[0] == nullptr && LL::Empty(&VoiceList);
        MV_Unlock();
        worker.join();
        if (!stopped || result != MV_Ok || callbacks || MV_Locked)
            return 47;
    }
    else if (mode == 'r')
    {
        async::event_task<int> pending;
        auto ref = pending.get_task().share();
        pending.set(MV_Ok);
        auto count = [&]{ return async::detail::get_internal_task(ref)->ref_count.load(); };
        auto before = count();
        auto voice = MV_AllocVoice(MV_MUSIC_PRIORITY);
        voice->priority = MV_MUSIC_PRIORITY;
        voice->task = ref;
        MV_PlayVoice(voice);
        if (MV_KillAllVoices(false) != MV_Ok || !MV_VoicePlaying(1))
            return 48;
        if (FX_Shutdown() != FX_Ok || callbacks != 1 || count() != before)
            return 49;
        return 0;
    }
    return FX_Shutdown() == FX_Ok ? 0 : 50;
}
"""


def instrument(name, text, sw):
    if name == "multivoc":
        destroy = "        MV_Voices[i].~VoiceNode();"
        text = replace_once(text, destroy, """    {
        if (MV_Voices[i].rawdataptr)
            _Exit(56);
        MV_Voices[i].~VoiceNode();
    }""")
        return text + AUDIO
    anchor = "    engineSetupLogging(argc, argv);"
    text = replace_once(text, '#include "build.h"', '#include "build.h"\n#include "fx_man.h"')
    return replace_once(text, anchor, anchor + CHECK)


def main():
    with tempfile.TemporaryDirectory(prefix="metal-audio-") as tmp:
        probe = build_probe(Path(tmp) / "audio", False,
                            {"sdlayer": Path("source/build/src/sdlayer.cpp"),
                             "multivoc": Path("source/audiolib/src/multivoc.cpp")}, instrument, qa=False)
        env = dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_MAC_BACKGROUND_APP="1")
        proc = subprocess.run([probe], cwd=tmp, env=env, capture_output=True, text=True, timeout=30)
        log = proc.stdout + proc.stderr
        if proc.returncode or log.count("CoreAudio playback PCM format failed") != 2 or "PASS audio" not in log:
            raise SystemExit(f"Audio regression probe failed (exit {proc.returncode})\n{log[-1800:]}")
        print("PASS audio startup failure, silent retry and shutdown")
        env["EDUKE32_AUDIO_DISABLED"] = "1"
        for case in ("xmp", "vorbis", "cache-reuse", "kill-pending-effect", "music-shutdown", "release-task"):
            proc = subprocess.run([probe, case], cwd=tmp, env=env, capture_output=True, text=True, timeout=15)
            if proc.returncode:
                raise SystemExit(f"{case} failed (exit {proc.returncode})\n{(proc.stdout + proc.stderr)[-1500:]}")
            print(f"PASS audio {case}")


if __name__ == "__main__":
    main()
