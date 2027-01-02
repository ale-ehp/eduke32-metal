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

static int finished[4];
static void countFinished(intptr_t id) { ++finished[id]; }

static int checkStop(bool single, bool notify, bool music)
{
    if (FX_Init(2, 2, 44100, nullptr) != FX_Ok)
        return 70;
    SoundDriver_PCM_StopPlayback();
    MV_SetCallBack(countFinished);
    char pcm[32]{};
    auto play = [&](int priority, int id) {
        return MV_PlayRAW(pcm, sizeof(pcm), 44100, nullptr, nullptr, 0,
                          255, 255, 255, priority, fix16_one, id);
    };
    MV_Lock();
    if (!single && play(music ? MV_MUSIC_PRIORITY : 1, 1) <= 0)
        return 71;
    auto voice = MV_AllocVoice(1);
    if (!voice)
        return 72;
    voice->priority = 1;
    voice->callbackval = 2;
    async::event_task<int> pending;
    voice->task = pending.get_task().share();
    if (single)
        MV_PlayVoice(voice);

    // The worker can enter only when the stop releases the PCM lock.
    // Finish both the short clip and the failed decoder in that window.
    std::thread worker([&]{
        MV_Lock();
        if (!single)
            MV_PlayVoice(voice);
        pending.set(MV_InvalidFile);
        MV_ServiceVoc();
        MV_Unlock();
    });
    int result = single ? MV_Kill(voice->handle, false) : MV_KillAllVoices(notify);
    bool drained = !MV_Handles[0] && !MV_Handles[1] && LL::Empty(&VoiceList);
    MV_Unlock();
    worker.join();
    // An individually stopped voice has already retired when the waiter returns.
    if (MV_Locked || !drained || result != (single ? MV_Error : MV_Ok))
        return 73;
    if (finished[1] != int(notify || music) || finished[2] != int(notify))
        return 74;
    // Both slots must deliver callbacks when reused.
    if (play(1, 3) <= 0 || play(1, 3) <= 0)
        return 75;
    MV_ServiceVoc();
    return FX_Shutdown() == FX_Ok && finished[3] == 2 ? 0 : 76;
}

int checkAudio(char mode)
{
    initdivtables();
    if (mode == 's' || mode == 'a' || mode == 'n' || mode == 'p')
        return checkStop(mode == 's', mode == 'n', mode == 'p');
    if (FX_Init(1, 2, 44100, nullptr) != FX_Ok)
        return 40;
    SoundDriver_PCM_StopPlayback();
    MV_SetCallBack(countCallback);
    if (mode == 'l')
    {
        extern int checkLoop();
        if (int result = checkLoop())
            return result;
    }
    else if (mode == 'x' || mode == 'v')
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
            MV_Lock();
            int h = MV_PlayXMP(module, sizeof(module), -1, -1, 0, 255, 255, 255, 1, fix16_one, 0);
            MV_SetXMPInterpolation(XMP_INTERP_SPLINE);
            MV_Unlock();
            if (h != 1 || MV_Voices->task.get() != MV_Ok)
                return 51;
            MV_ServiceVoc();
            extern int probeInterpolation(VoiceNode *);
            if (probeInterpolation(MV_Voices) != XMP_INTERP_SPLINE)
                return 57;
            MV_SetXMPInterpolation(XMP_INTERP_LINEAR);
            for (int i = 0; i < 8; ++i)
                MV_ServiceVoc();
            if (probeInterpolation(MV_Voices) != XMP_INTERP_LINEAR)
                return 58;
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
    else if (mode == 'u')
    {
        // Allocation reserves a handle before playback publishes a priority,
        // a decoder task or a list entry. Stop-all cannot stop this voice.
        auto voice = MV_AllocVoice(MV_MUSIC_PRIORITY);
        if (!voice)
            return 77;
        voice->priority = 1; // left over from an effect
        if (MV_KillAllVoices(false) != MV_Ok || MV_Handles[0] != voice)
            return 78;
        voice->priority = MV_MUSIC_PRIORITY;
        MV_PlayVoice(voice);
        if (MV_Kill(voice->handle) != MV_Ok || callbacks != 1)
            return 79;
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


# Override the decoder responses only inside the block reader. A seek may
# succeed and still return EOF. Bound the number of reads in both cases.
LOOP = r"""
static int reads, seeks, readResult, seekResult;
#define ov_read(...) (bitstream = 0, ++reads > 3 ? (_Exit(59), 0) : readResult)
#define ov_pcm_seek(...) (++seeks, seekResult)
"""

LOOP_CHECK = r"""
#undef ov_read
#undef ov_pcm_seek
int checkLoop()
{
    if (MV_ParseVorbisLoopPoint("0") != 0 || MV_ParseVorbisLoopPoint(" 123 \r\n") != 123)
        return 62;
    for (auto tag : {"", " ", "none", "0bad", "-2", "9999999999999999999999999"})
        if (MV_ParseVorbisLoopPoint(tag) >= 0)
            return 63;

    // A real zero starts a loop. A NUL followed by extra bytes must not
    // turn the same prefix into a valid tag. Supply the packet byte count.
    VoiceNode tagVoice{};
    char entry[] = "LOOP_START=0\0bad";
    char *entries[] = { entry };
    int length = sizeof(entry) - 1;
    vorbis_comment comments{};
    comments.comments = 1;
    comments.user_comments = entries;
    comments.comment_lengths = &length;
    MV_GetVorbisCommentLoops(&tagVoice, &comments);
    if (tagVoice.Loop.Size)
        return 64;
    length = sizeof("LOOP_START=0") - 1;
    MV_GetVorbisCommentLoops(&tagVoice, &comments);
    if (!tagVoice.Loop.Size || tagVoice.Loop.Start != nullptr)
        return 65;

    VoiceNode voice{};
    auto stream = Xaligned_calloc(16, 1, sizeof(vorbis_data));
    voice.rawdataptr = stream;
    for (int result : {OV_EINVAL, 0})
    {
        reads = seeks = 0;
        voice.Loop.Size = 1;
        seekResult = result;
        if (MV_GetNextVorbisBlock(&voice) != NoMoreData || seeks != 1 || voice.Loop.Size)
            return 60;
    }
    readResult = OV_EBADLINK;
    // The mixer's cleanup still owns this stream after a read error.
    if (MV_GetNextVorbisBlock(&voice) != NoMoreData || voice.rawdataptr != stream)
        return 61;
    ALIGNED_FREE_AND_NULL(stream);
    return 0;
}
"""


def instrument(name, text, sw):
    if name == "vorbis":
        start = "static playbackstatus MV_GetNextVorbisBlock(VoiceNode *voice)"
        end = "int MV_PlayVorbis3D(char *ptr,"
        # The comment test has no decoder. Give it a known stream length.
        text = replace_once(text, "ov_pcm_total(&vd->vf, -1)", "ogg_int64_t{8820}")
        text = replace_once(text, start, LOOP + start)
        return replace_once(text, end, LOOP_CHECK + end)
    if name == "xmp":
        anchor = "int  MV_GetXMPPosition(VoiceNode *voice)"
        return replace_once(text, anchor, r"""
int probeInterpolation(VoiceNode *voice)
{
    return xmp_get_player(((xmp_data *)voice->rawdataptr)->ctx, XMP_PLAYER_INTERP);
}

""" + anchor)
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
        sources = {"sdlayer": Path("source/build/src/sdlayer.cpp")}
        for name in ("multivoc", "vorbis", "xmp"):
            sources[name] = Path(f"source/audiolib/src/{name}.cpp")
        probe = build_probe(Path(tmp) / "audio", False, sources, instrument, qa=False)
        env = dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_MAC_BACKGROUND_APP="1")
        proc = subprocess.run([probe], cwd=tmp, env=env, capture_output=True, text=True, timeout=30)
        log = proc.stdout + proc.stderr
        if proc.returncode or log.count("CoreAudio playback PCM format failed") != 2 or "PASS audio" not in log:
            raise SystemExit(f"Audio regression probe failed (exit {proc.returncode})\n{log[-1800:]}")
        print("PASS audio startup failure, silent retry and shutdown")
        env["EDUKE32_AUDIO_DISABLED"] = "1"
        for case in ("xmp", "vorbis", "loop-progress", "cache-reuse-and-interpolation",
                     "kill-pending-effect", "music-shutdown", "release-task",
                     "single-silent", "all-silent", "notify-all", "preserve-music-callback",
                     "unpublished-voice"):
            proc = subprocess.run([probe, case], cwd=tmp, env=env, capture_output=True, text=True, timeout=15)
            if proc.returncode:
                raise SystemExit(f"{case} failed (exit {proc.returncode})\n{(proc.stdout + proc.stderr)[-1500:]}")
            print(f"PASS audio {case}")


if __name__ == "__main__":
    main()
