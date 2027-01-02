#!/usr/bin/env python3
"""Exercise the actual voxel mapping and texture upload code without a game archive."""
import os
from pathlib import Path
import subprocess
import tempfile

from qa_build import build_probe, replace_once

# Supply a GL driver that immediately recycles the last released name. The
# engine's texture state cache and indexed atlas conversion are left intact.
VOXELS = r"""
#include "glbuild.h"

int checkVoxelResources()
{
    static int allocs, deletes, uploads, width, height;
    static GLuint bound;
    static unsigned char pixels[32];

    buildgl_resetStateAccounting();
    glad_glGenTextures = [](GLsizei n, GLuint *ids) {
        if (n != 1) abort();
        *ids = 41;
        ++allocs;
    };
    glad_glDeleteTextures = [](GLsizei, GLuint const *) { ++deletes; bound = 0; };
    glBindTexture = [](GLenum, GLuint id) { bound = id; };
    glTexParameteri = [](GLenum, GLenum, GLint) {};
    glTexParameterf = [](GLenum, GLenum, GLfloat) {};
    glTexImage2D = [](GLenum, GLint, GLint, GLsizei w, GLsizei h, GLint, GLenum format,
                      GLenum type, void const *src) {
        if (w*h != 32 || format != GL_RED || type != GL_UNSIGNED_BYTE) abort();
        width = w;
        height = h;
        Bmemcpy(pixels, src, sizeof(pixels));
        ++uploads;
    };

    int32_t texels[32] = {};
    for (int i = 0; i < 32; ++i)
        ((coltype *)texels)[i].a = i+1;
    voxmodel_t model{};
    model.mytex = texels;
    model.mytexx = 8;
    model.mytexy = 4;
    int const modes[] = { REND_POLYMER, REND_POLYMOST, REND_POLYMOST, REND_POLYMER };
    int const counts[] = { 1, 2, 2, 3 };
    for (int pass = 0; pass < 4; ++pass)
    {
        rendmode = modes[pass];
        bool const swap = rendmode == REND_POLYMOST;
        if (voxbindtexture(&model, 0, true) != 41 || bound != 41 || allocs != 1 || deletes)
            return 10+pass;
        if (uploads != counts[pass] || width != (swap ? 4 : 8) || height != (swap ? 8 : 4))
            return 20+pass;
        for (int y = 0; y < 4; ++y)
            for (int x = 0; x < 8; ++x)
                if (pixels[swap ? x*4+y : y*8+x] != y*8+x+1)
                    return 30+pass;
    }

    // Converting an ART tile to a slab loses the tile number. In Polymer
    // require the mesh and both buffers before making that conversion.
    if (vox_isavailable(-1) || vox_isavailable(MAXVOXELS) || vox_isavailable(7))
        return 40;
    voxmodels[7] = &model;
    model.qcnt = 2;
    model.scale = model.bscale = 1.f;
    model.vbo = 42;
    if (vox_isavailable(7))
        return 41;
    model.vboindex = 43;
    if (!vox_isavailable(7))
        return 42;
    model.vbo = 0;
    if (vox_isavailable(7))
        return 43;
    voxmodels[7] = nullptr;
    rendmode = REND_CLASSIC;
    return vox_isavailable(7) ? 0 : 44;
}
"""

BARREL = r"""
#include "mdsprite.h"
int checkBarrel()
{
#ifndef DEBUG_MAIN_ARRAYS
    static spriteext_t ext[1];
    spriteext = ext;
#endif
    usemodels = 0;
    usevoxels = 1;
    rendmode = REND_POLYMER;
    aVoxelArray[764].Voxel = 7;

    for (int enabled = 0; enabled <= 1; ++enabled)
    {
        gs.Voxels = enabled;
        tspritetype barrel{};
        barrel.owner = 0;
        barrel.picnum = 764;
        JAnalyzeSprites(&barrel);
        if (barrel.picnum != 764 || (barrel.clipdist & TSPR_FLAGS_SLAB) ||
            (barrel.cstat & CSTAT_SPRITE_ALIGNMENT) != CSTAT_SPRITE_ALIGNMENT_WALL)
            return 50+enabled;

        // A missing model must not change the orientation of an ordinary tile.
        tspritetype item{};
        item.owner = 0;
        item.picnum = 765;
        aVoxelArray[765].Voxel = 7;
        JAnalyzeSprites(&item);
        if (item.picnum != 765 || item.clipdist & TSPR_FLAGS_SLAB ||
            (item.cstat & CSTAT_SPRITE_ALIGNMENT) != CSTAT_SPRITE_ALIGNMENT_FACING)
            return 52+enabled;

        voxmodel_t model{};
        model.vbo = 42;
        model.vboindex = 43;
        model.qcnt = 2;
        model.scale = model.bscale = 1.f;
        voxmodels[7] = &model;
        auto hidden = barrel;
        spriteext[0].flags = SPREXT_NOTMD;
        JAnalyzeSprites(&hidden);
        if (hidden.picnum != 764 || (hidden.clipdist & TSPR_FLAGS_SLAB))
            return 54+enabled;

        spriteext[0].flags = 0;
        JAnalyzeSprites(&item);
        if (item.picnum != (enabled ? 7 : 765) || !!(item.clipdist & TSPR_FLAGS_SLAB) != !!enabled)
            return 58+enabled;

        JAnalyzeSprites(&barrel);
        if (barrel.picnum != 7 || !(barrel.clipdist & TSPR_FLAGS_SLAB) ||
            (barrel.cstat & CSTAT_SPRITE_ALIGNMENT) != CSTAT_SPRITE_ALIGNMENT_FACING)
            return 56+enabled;
        voxmodels[7] = nullptr;
    }
    return 0;
}
"""


def instrument(name, text, sw):
    if name == "voxmodel":
        return text + VOXELS
    if name == "jsector":
        return text + BARREL
    anchor = "    engineSetupLogging(argc, argv);"
    check = "checkBarrel" if sw else "checkVoxelResources"
    return replace_once(text, anchor, f"{anchor}\n    extern int {check}();\n    return {check}();")


def main():
    with tempfile.TemporaryDirectory(prefix="metal-voxel-") as tmp:
        env = dict(os.environ, SDL_MAC_BACKGROUND_APP="1", SDL_AUDIODRIVER="dummy")
        for sw, case in ((False, "layout and mesh availability"), (True, "gun barrel fallback")):
            sources = {"sdlayer": Path("source/build/src/sdlayer.cpp")}
            if sw:
                sources["jsector"] = Path("source/sw/src/jsector.cpp")
            else:
                sources["voxmodel"] = Path("source/build/src/voxmodel.cpp")
            probe = build_probe(Path(tmp) / ("sw" if sw else "duke"), sw, sources, instrument, qa=False)
            result = subprocess.run([probe], cwd=tmp, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, timeout=15)
            if result.returncode:
                raise SystemExit(f"{case} failed (exit {result.returncode})\n{result.stdout[-1200:]}")
            print(f"PASS voxel {case}", flush=True)


if __name__ == "__main__":
    main()
