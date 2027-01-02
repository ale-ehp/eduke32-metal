#!/usr/bin/env python3
"""Check Polymer map buffer updates against an in-memory GL buffer on macOS."""
import os
from pathlib import Path
import subprocess
import tempfile

from qa_build import build_probe, replace_once

CHECK = r"""
int checkMapUploads()
{
    g_metalBackend = MetalBackendMode::Full;
    if (polymer_deduplicateuploads())
        return 10;
    g_metalBackend = MetalBackendMode::Off;
    if (!polymer_deduplicateuploads())
        return 11;

    static unsigned char gpu[16];
    static int writes;
    glad_glBufferSubData = [](GLenum target, GLintptr offset, GLsizeiptr size, void const *src) {
        if (target != GL_ARRAY_BUFFER || offset < 0 || size < 0 || size > 16 || offset > 16 - size)
            abort();
        Bmemcpy(gpu + offset, src, size);
        ++writes;
    };

    // The OpenGL path starts with an all-zero glBufferData upload.
    polymerMapVertices.assign(sizeof(gpu), 0);
    uint32_t v = 0;
    auto update = [&](GLintptr offset) { polymer_updatemapbuffer(offset, sizeof(v), &v); };
    update(0);
    if (writes)
        return 20;
    v = 0x12345678;
    update(12);
    update(12);
    if (writes != 1 || Bmemcmp(gpu + 12, &v, sizeof(v)))
        return 21;
    update(0);
    v ^= 1;
    update(12);
    update(12);
    if (writes != 3 || Bmemcmp(gpu + 12, &v, sizeof(v)) || !Bmemcmp(gpu, &v, sizeof(v)))
        return 22;
    v = 0;
    update(12);
    if (writes != 4 || Bmemcmp(gpu, polymerMapVertices.data(), sizeof(gpu)))
        return 23;

    // A new board cannot reuse the previous map's equality decisions.
    polymer_freeboard();
    if (polymerMapVertices.capacity() != 0 || polymerBuildingMapBuffer)
        return 30;
    v = 0x12345678;
    update(0);
    if (writes != 5)
        return 31;

    // Metal stages vertices in memory and uploads the whole map once.
    g_metalBackend = MetalBackendMode::Full;
    polymerMapVertices.assign(sizeof(gpu), 0);
    polymerBuildingMapBuffer = true;
    update(8);
    if (writes != 5 || Bmemcmp(polymerMapVertices.data() + 8, &v, sizeof(v)))
        return 32;
    polymer_freeboard();
    return (polymerMapVertices.capacity() != 0 || polymerBuildingMapBuffer) ? 33 : 0;
}
"""


def instrument(name, text, sw):
    if name == "polymer":
        return text + CHECK
    anchor = "    engineSetupLogging(argc, argv);"
    return replace_once(text, anchor, anchor + "\n    extern int checkMapUploads();\n    return checkMapUploads();")


def main():
    with tempfile.TemporaryDirectory(prefix="metal-map-") as tmp:
        sources = {name: Path("source/build/src") / (name + ".cpp") for name in ("sdlayer", "polymer")}
        probe = build_probe(Path(tmp) / "duke", False, sources, instrument, qa=False)
        env = dict(os.environ, SDL_MAC_BACKGROUND_APP="1", SDL_AUDIODRIVER="dummy")
        result = subprocess.run([probe], cwd=tmp, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=15)
        if result.returncode:
            raise SystemExit(f"Map uploads failed (exit {result.returncode})\n{result.stdout[-1200:]}")
        print("PASS Polymer map updates, board reset and Metal staging")


if __name__ == "__main__":
    main()
