#!/bin/sh
# Keep the ordinary macOS build usable when integrating the renderer changes.
set -eu
cd -- "$(dirname -- "$0")/.."
deps="$PWD/.build/deps"
if [ ! -x "$deps/bin/sdl2-config" ]; then
    echo "Build the dependencies with ./build-metal.sh first." >&2
    exit 1
fi
scratch=$(mktemp -d "$PWD/.build/nonmetal.XXXXXXXX")
trap 'rm -rf "$scratch"' EXIT
cp -R GNUmakefile Common.mak EDUKE32_REVISION.mak source platform package "$scratch/"
export PATH="$deps/bin:$PATH" MACOSX_DEPLOYMENT_TARGET=14.0 PKG_CONFIG_LIBDIR="$deps/lib/pkgconfig"
for engine in eduke32 voidsw; do
    startup=0
    if [ "$engine" = eduke32 ]; then startup=1; fi
    make -C "$scratch" -j "${JOBS:-8}" "$engine" obj=".build/obj-$engine" METAL_BACKEND=0 \
        STARTUP_WINDOW="$startup" LTO=0 STRIP= CFLAGS="-I$deps/include" LDFLAGS="-L$deps/lib"
    codesign --verify --strict "$scratch/$engine"
    printf 'PASS %s linked with METAL_BACKEND=0\n' "$engine"
done
