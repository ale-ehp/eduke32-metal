# Licenses and attribution

This community beta is based on EDuke32 r10676-1ca05156a. [Upstream describes its licensing](https://www.eduke32.com/) as the GNU GPL and the BUILD license. Consult the notices in individual source files and the applicable texts below.

- [GNU GPL version 2](../source/duke3d/gpl-2.0.txt)
- [BUILDLIC.TXT](../source/build/buildlic.txt) and [Ken Silverman’s BUILD attribution](BUILD-ATTRIBUTION.txt)
- [GL4ES MIT](../metal-deps/gl4es-src/LICENSE)
- [ANGLE, Chromium, Electron, SDL, FLAC, libogg and libvpx provenance](BUILD.md#dependency-revisions). I keep the [source archives and revision files](../vendor/sources) with their [SHA-256 list](../vendor/source-sha256.txt). Packaging extracts the ANGLE binaries from the verified Electron release.
- [Additional component notices](third-party) for mimalloc, Dear ImGui, libtess2, libxmp-lite, voidwrap, xxHash, LZ4 and KPLIB.
- [Modified upstream files and dates](MODIFICATION-NOTICES.tsv). The notices are also in the files themselves.

## Finding a notice in the Mac release

The [app ZIP and matching source](RELEASES.md#mac-builds) are separate downloads. In the ZIP, open `Licenses/README.md` next to the app for the engine and linked component notices. The runtime notices are inside the app under `Contents/Resources/Licenses`.

In the source tree, the [archive index](../package/App%20Archive%20Notices.md) links to the original files. The packaging script rewrites those paths for the flat `Licenses` directory in the ZIP. In the 0.1.22 source archive the index already uses the ZIP paths. Use the source links above when reading that version on GitHub.

## libtess2 and the original SGI tessellator

[libtess2’s upstream LICENSE.txt](https://github.com/memononen/libtess2/blob/97cf6227aa023c30d083b9ea5231e5c95249fa57/LICENSE.txt) uses a generic date field. The [original SGI tessellator notice](https://chromium.googlesource.com/chromium/deps/mesa/%2B/3a0db227ffe90888ad760c61a63226988c974e00/src/glu/sgi/libtess/sweep.h) gives **1991–2000, Silicon Graphics, Inc.** Both texts are reproduced in [third-party](third-party). The vendored source preserves its attribution to Eric Veach (July 1994) and Mikko Mononen (July 2009). I preserve the license header in the EDuke32 snapshot and supply the documented SGI dates alongside it.

## Cocoa game picker

The upstream headers in `GameListSource.game.h` and `GameListSource.game.mm` credit **Jonathon Fowler** as author on **24 July 2009**. They also contain an unfilled Xcode company placeholder. Those original headers are preserved, with separate dated notices for this beta’s edits. The upstream project and [Fowler’s JFDuke3D project](https://www.jonof.id.au/jfduke3d/) document his contribution to the port. No specific copyright holder for the placeholder is asserted without an authoritative record.
