#!/usr/bin/env python3
"""Exercise the three changes from EDuke32 r10676 without loading game data."""
import os
from pathlib import Path
import subprocess
import tempfile

from qa_build import build_probe, replace_once

# Instrument only the two texture cache calls. Use the real replacement table.
CACHE = r"""
static int fetches;
static pthtyp *probeFetch()
{
    static pthtyp texture{};
    texture.flags = PTH_HASALPHA;
    ++fetches;
    return &texture;
}
"""

ART = r"""
int checkArt()
{
    usehightile = 1;
    usevoxels = 0;
    tspritetype item{};
    uwalltype panel{};
    item.owner = -1;
    item.picnum = panel.picnum = 37;
    auto check = [&](bool alpha, int count) {
        fetches = 0;
        bool const spriteAlpha = polymost_spriteHasTranslucency(&item);
        bool const wallAlpha = polymost_maskWallHasTranslucency(&panel);
        return spriteAlpha == alpha && wallAlpha == alpha && fetches == count;
    };
    if (!polymost_usesReplacementTextures() || !check(false, 0))
        return 10;
    item.cstat = CSTAT_SPRITE_TRANSLUCENT;
    panel.cstat = CSTAT_WALL_TRANSLUCENT;
    if (!check(true, 0))
        return 11;
    item.cstat = panel.cstat = 0;
    if (hicsetsubsttex(37, 0, "test.png", 0, 1, 1, 1, 1, 0) || !check(true, 2))
        return 12;
    usehightile = 0;
    return check(false, 0) ? 0 : 13;
}
"""

# Set up a real pending mixer task. Only releasing the PCM lock lets the worker
# publish its result. A subprocess timeout bounds a broken wait.
AUDIO = r"""
#include <thread>

int checkDecoder()
{
    initdivtables();
    if (FX_Init(1, 2, 44100, nullptr) != FX_Ok)
        return 20;
    SoundDriver_PCM_StopPlayback();
    for (bool retire : {false, true})
    {
        auto voice = MV_AllocVoice(1);
        if (!voice || voice->task.valid())
            return 21;
        int const handle = voice->handle;
        async::event_task<int> pending;
        voice->task = pending.get_task().share();
        MV_Lock();
        MV_Lock();
        std::thread decoder([&]() {
            MV_Lock();
            MV_PlayVoice(voice);
            pending.set(retire ? MV_InvalidFile : MV_Ok);
            if (retire)
                MV_ServiceVoc();
            MV_Unlock();
        });
        int const result = MV_Kill(handle, false);
        int const depth = MV_Locked;
        while (MV_Locked > 0)
            MV_Unlock();
        decoder.join();
        if (depth != 2 || MV_Locked || result != (retire ? MV_Error : MV_Ok))
            return 22;
        if (!voice->task.valid() || voice->task.get() != (retire ? MV_InvalidFile : MV_Ok))
            return 23;
    }
    auto voice = MV_AllocVoice(1);
    if (!voice || voice->task.valid())
        return 24;
    MV_PlayVoice(voice);
    if (MV_Kill(voice->handle, false) != MV_Ok)
        return 25;
    return FX_Shutdown() == FX_Ok ? 0 : 26;
}
"""

CON = """gamevar Slot 0 0
gamevar Seen 0 0
gamevar Count 0 0
gamevar Ranges 0 0
gamevar Early 0 0
onevent EVENT_INIT
    setvar Seen 0
    setvar Count 0
    setvar Ranges 0
    setvar Early 0
    for Slot allplayers
    {
        mulvar Seen 10
        addvarvar Seen Slot
        addvar Count 1
    }
    for Slot range 4 addvarvar Ranges Slot
    for Slot allplayers
    {
        addvar Early 1
        exit
    }
    for Slot allplayers return
    setvar Early 99
endevent
"""

PLAYERS = r"""
int checkPlayers()
{
#ifndef DEBUG_MAIN_ARRAYS
    static spritetype sprites[MAXSPRITES];
    sprite = sprites;
#endif
    // Slots 1 and 4 are active. Slot 2 left and slot 3 has no player state.
    g_mostConcurrentPlayers = 5;
    for (int p : {0, 1, 2, 4})
        G_MaybeAllocPlayer(p);
    for (int p : {1, 3, 4})
        g_player[p].playerquitflag = 1;
    g_scriptNamePtr = Xstrdup("test.con");
    G_CompileScripts();
    auto value = [](const char *name) { return Gv_GetVarByLabel(name, -1, 0, 0); };
    if (value("Seen") != 14 || value("Count") != 2)
        return 30;
    if (value("Ranges") != 6 || value("Early") != 1)
        return 31;
    g_player[0].playerquitflag = 1;
    g_player[1].playerquitflag = g_player[4].playerquitflag = 0;
    VM_OnEvent(EVENT_INIT);
    if (value("Seen") != 0 || value("Count") != 1)
        return 32;

    // A single-player load allocates all slots and sets every quit flag.
    g_mostConcurrentPlayers = 1;
    for (int p = 0; p < MAXPLAYERS; ++p)
    {
        G_MaybeAllocPlayer(p);
        g_player[p].playerquitflag = 1;
    }
    VM_OnEvent(EVENT_INIT);
    return value("Count") == 1 && value("Seen") == 0 ? 0 : 33;
}
"""


def startup_probe(text):
    # Exercise the actual order of slot allocation, flags and EVENT_INIT.
    # Skip networking and run just the script compiler from G_Startup.
    start = text.index("    numplayers = 1;\n    g_mostConcurrentPlayers")
    end = text.index("    auto &myplayer =", start)
    setup = replace_once(text[start:end], "    Net_GetPackets();", "")
    setup = replace_once(setup, "G_Startup();", "G_CompileScripts();")
    return r"""
int checkStartup(int players)
{
#ifndef DEBUG_MAIN_ARRAYS
    static spritetype sprites[MAXSPRITES];
    sprite = sprites;
#endif
    g_scriptNamePtr = Xstrdup("test.con");
    ud.multimode = players;
    g_fakeMultiMode = players > 1;
""" + setup + r"""
    return Gv_GetVarByLabel("Count", -1, 0, 0) == players ? 0 : 34;
}
"""


def instrument(name, text, sw):
    if name == "polymost":
        target = "int32_t polymost_maskWallHasTranslucency("
        text = replace_once(text, target, CACHE + target)
        for obj, flag in (("wall", "WALL"), ("tspr", "CLAMPED")):
            call = f"texcache_fetch({obj}->picnum, pal, 0, DAMETH_MASK | DAMETH_{flag})"
            text = replace_once(text, call, "probeFetch()")
        return text + ART
    if name == "multivoc":
        return text + AUDIO
    if name == "game":
        return text + PLAYERS + startup_probe(text)
    anchor = "    engineSetupLogging(argc, argv);"
    return replace_once(text, anchor, anchor + r"""
    extern int checkArt(), checkDecoder(), checkPlayers(), checkStartup(int);
    if (argc != 2) return 1;
    switch (argv[1][0])
    {
        case 'a': return checkArt();
        case 'd': return checkDecoder();
        case 'p': return checkPlayers();
        case 's': return checkStartup(1);
        case 'f': return checkStartup(3);
    }
    return 2;
""")


def main():
    sources = {
        "sdlayer": Path("source/build/src/sdlayer.cpp"),
        "polymost": Path("source/build/src/polymost.cpp"),
        "multivoc": Path("source/audiolib/src/multivoc.cpp"),
        "game": Path("source/duke3d/src/game.cpp"),
    }
    with tempfile.TemporaryDirectory(prefix="metal-upstream-") as tmp:
        probe = build_probe(Path(tmp) / "checks", False, sources, instrument, qa=False)
        (Path(tmp) / "test.con").write_text(CON)
        env = dict(os.environ, EDUKE32_AUDIO_DISABLED="1", SDL_AUDIODRIVER="dummy", SDL_MAC_BACKGROUND_APP="1")
        for case in ("art", "decoder", "players", "single-init", "fake-multi-init"):
            run = subprocess.run([probe, case], cwd=tmp, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, timeout=15)
            if run.returncode:
                raise SystemExit(f"{case} failed (exit {run.returncode})\n{run.stdout[-1600:]}")
            print(f"PASS r10676 {case}", flush=True)


if __name__ == "__main__":
    main()
