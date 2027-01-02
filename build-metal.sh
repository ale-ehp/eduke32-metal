#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
root=$PWD
suffix=
qa=0
case "$*" in
    "") ;;
    --qa) suffix=-qa; qa=1 ;;
    *) echo "Usage: $0 [--qa]" >&2; exit 2 ;;
esac
. ./package/metal-version.sh
deps="$root/.build/deps"
gl4es="$root/metal-deps/gl4es/lib/libGL.dylib"
if [ ! -x "$deps/bin/sdl2-config" ] || [ ! -f "$deps/lib/libvpx.a" ] ||
   [ ! -f "$deps/lib/libSDL2-2.0.0.dylib" ] || [ ! -f "$deps/lib/libogg.0.dylib" ] ||
   [ ! -f "$deps/lib/libFLAC.14.dylib" ] ||
   ! cmp -s "$root/scripts/build-dependencies.sh" "$deps/.metal-dependency-recipe"; then
    "$root/scripts/build-dependencies.sh"
elif [ ! -f "$gl4es" ] || [ "$root/scripts/build-gl4es.sh" -nt "$gl4es" ] ||
     [ -n "$(find "$root/metal-deps/gl4es-src/src" "$root/metal-deps/gl4es-src/include" "$root/metal-deps/gl4es-src/CMakeLists.txt" -type f -newer "$gl4es" -print -quit)" ]; then
    "$root/scripts/build-gl4es.sh"
fi
mkdir -p Frameworks
for pair in libSDL2-2.0.0.dylib libFLAC.14.dylib libogg.0.dylib; do
    cp -L "$deps/lib/$pair" Frameworks/
done
PATH="$deps/bin:$PATH" PKG_CONFIG_LIBDIR="$deps/lib/pkgconfig" MACOSX_DEPLOYMENT_TARGET=14.0 \
    make -j "${JOBS:-8}" -W source/build/src/rev.cpp VC_BRANCH=metal VC_REV_CUSTOM="-metal-$version-beta" \
        "eduke32$suffix" obj=".build/obj-metal-startup$suffix" EXESUFFIX="$suffix" METAL_QA="$qa" \
        METAL_BACKEND=1 STARTUP_WINDOW=1 LTO=0 STRIP= \
    CFLAGS="-I$deps/include" LDFLAGS="-L$deps/lib -Wl,-rpath,@loader_path/Frameworks -Wl,-rpath,@loader_path/../Frameworks"

# VoidSW uses Classic and the shared GL4ES/ANGLE Metal path. It does not
# use the Duke-specific native setup window or MSL renderer.
PATH="$deps/bin:$PATH" PKG_CONFIG_LIBDIR="$deps/lib/pkgconfig" MACOSX_DEPLOYMENT_TARGET=14.0 \
    make -j "${JOBS:-8}" -W source/build/src/rev.cpp VC_BRANCH=metal VC_REV_CUSTOM="-metal-$version-beta" \
        "voidsw$suffix" obj=".build/obj-voidsw-metal$suffix" EXESUFFIX="$suffix" METAL_QA="$qa" \
        METAL_BACKEND=1 STARTUP_WINDOW=0 LTO=0 STRIP= \
    CFLAGS="-I$deps/include" LDFLAGS="-L$deps/lib -Wl,-rpath,@loader_path/Frameworks -Wl,-rpath,@loader_path/../Frameworks"
