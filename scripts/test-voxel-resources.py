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
    static GLuint bound, unit, other[3], bindCount[3];
    static unsigned char pixels[32];

    buildgl_resetStateAccounting();
    glad_glGenTextures = [](GLsizei n, GLuint *ids) {
        if (n != 1) abort();
        *ids = 41;
        ++allocs;
    };
    glad_glDeleteTextures = [](GLsizei n, GLuint const *ids) {
        if (n != 1) abort();
        ++deletes;
        for (auto &id : other)
            if (id == ids[0]) id = 0;
        bound = other[unit];
    };
    glad_glActiveTexture = [](GLenum name) {
        unit = name - GL_TEXTURE0;
        if (unit >= 3) abort();
        bound = other[unit];
    };
    glBindTexture = [](GLenum, GLuint id) {
        ++bindCount[unit];
        other[unit] = bound = id;
    };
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
    if (!vox_isavailable(7))
        return 44;

    // Model definitions can also point at KVX. A registered frame without
    // vertex data cannot take the place of the ART tile or its shadow.
    rendmode = REND_POLYMER;
    usemodels = usevoxels = mdinited = 1;
    model.mdnum = 1;
    static mdmodel_t *slots[1];
    models = slots;
    models[0] = (mdmodel_t *)&model;
    nextmodelid = 1;
    tile2model[228].modelid = tile2model[228].nexttile = -1;
    tiletovox[228] = -1;
    if (md_defineframe(0, "vox", 228, 0, 0.f, 0) || tilehasmodelorvoxel(228, 0))
        return 60;
    model.vbo = 42;
    if (!tilehasmodelorvoxel(228, 0))
        return 61;
    model.vboindex = 0;
    if (tilehasmodelorvoxel(228, 0))
        return 62;
    rendmode = REND_POLYMOST;
    if (!tilehasmodelorvoxel(228, 0))
        return 63;
    rendmode = REND_POLYMER;

    // Deleting an atlas unbinds it from every unit. A different texture
    // on unit 2 must keep its binding when the deleted name is reused.
    static GLuint skins[MAXPALOOKUPS];
    model.texid = skins;
    buildgl_activeTexture(GL_TEXTURE1);
    buildgl_bindTexture(GL_TEXTURE_2D, 41);
    buildgl_activeTexture(GL_TEXTURE2);
    buildgl_bindTexture(GL_TEXTURE_2D, 73);
    buildgl_activeTexture(GL_TEXTURE0);
    gltexinvalidatetype(INVALIDATE_ALL);
    if (bound || other[1] || other[2] != 73 || model.texid8bit || deletes != 1)
        return 64;
    if (voxbindtexture(&model, 0, true) != 41 || bound != 41 || allocs != 2 || uploads != 4)
        return 65;
    buildgl_activeTexture(GL_TEXTURE1);
    buildgl_bindTexture(GL_TEXTURE_2D, 41);
    if (bound != 41)
        return 66;
    buildgl_activeTexture(GL_TEXTURE2);
    buildgl_bindTexture(GL_TEXTURE_2D, 73);
    if (bound != 73 || bindCount[2] != 1)
        return 67;

    static int freed;
    glad_glDeleteBuffers = [](GLsizei n, GLuint const *ids) {
        for (int i = 0; i < n; ++i)
            if (ids[i]) ++freed;
    };
    model.vbo = 0;
    model.vboindex = 43;
    model.vbonormals = 44;
    voxvbofree(&model);
    voxvbofree(&model);
    if (freed != 2 || model.vbo || model.vboindex || model.vbonormals)
        return 68;

    // Reuse a deleted name for the next vertex buffer and the next index
    // buffer. Both must be rebound before glBufferData can initialise them.
    static GLuint buffers[2];
    static int allocsVBO, filled;
    glad_glGenBuffers = [](GLsizei n, GLuint *ids) {
        if (n != 1) abort();
        *ids = 42 + (allocsVBO++ % 2);
    };
    glad_glBindBuffer = [](GLenum target, GLuint id) {
        buffers[target == GL_ELEMENT_ARRAY_BUFFER] = id;
    };
    glad_glDeleteBuffers = [](GLsizei n, GLuint const *ids) {
        for (int i = 0; i < n; ++i)
            for (auto &id : buffers)
                if (id == ids[i]) id = 0;
    };
    glGetIntegerv = [](GLenum key, GLint *out) {
        *out = buffers[key == GL_ELEMENT_ARRAY_BUFFER_BINDING];
    };
    glad_glBufferData = [](GLenum target, GLsizeiptr, void const *, GLenum) {
        int const i = target == GL_ELEMENT_ARRAY_BUFFER;
        if (buffers[i] == 42u + i) ++filled;
    };
    model.vbo = 42;
    model.vboindex = 43;
    buildgl_bindBuffer(GL_ARRAY_BUFFER, model.vbo);
    buildgl_bindBuffer(GL_ELEMENT_ARRAY_BUFFER, model.vboindex);
    voxvbofree(&model);
    voxvboalloc(&model);
    if (filled != 2 || buffers[0] || buffers[1])
        return 69;
    models = nullptr;
    nextmodelid = 0;
    return 0;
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
        // A sprite removed by the parental filter has no spriteext entry.
        tspritetype removed{};
        removed.owner = -1;
        removed.picnum = 764;
        JAnalyzeSprites(&removed);
        if (removed.picnum != 764 || removed.clipdist || removed.cstat)
            return 70+enabled;
        voxmodels[7] = nullptr;
    }

    // A replacement disabled on this sprite must still leave the gun
    // barrel in its wall-aligned ART orientation.
    static mdmodel_t *slots[1];
    voxmodel_t kvx{};
    kvx.mdnum = 1;
    kvx.vbo = 42;
    kvx.vboindex = 43;
    kvx.qcnt = 2;
    kvx.scale = kvx.bscale = 1.f;
    models = slots;
    models[0] = (mdmodel_t *)&kvx;
    nextmodelid = usemodels = mdinited = 1;
    tile2model[764].modelid = tile2model[764].nexttile = -1;
    if (md_defineframe(0, "vox", 764, 0, 0.f, 0))
        return 72;
    tspritetype hidden{};
    hidden.owner = 0;
    hidden.picnum = 764;
    spriteext[0].flags = SPREXT_NOTMD;
    JAnalyzeSprites(&hidden);
    if ((hidden.cstat & CSTAT_SPRITE_ALIGNMENT) != CSTAT_SPRITE_ALIGNMENT_WALL)
        return 73;
    models = nullptr;
    nextmodelid = 0;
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
