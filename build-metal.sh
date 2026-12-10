#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
root=$PWD
deps="$root/.build/deps"
if [ ! -x "$deps/bin/sdl2-config" ] || [ ! -f "$deps/lib/libvpx.a" ] ||
   [ ! -f "$root/metal-deps/gl4es/lib/libGL.dylib" ]; then
    "$root/scripts/build-dependencies.sh"
fi
mkdir -p Frameworks
for pair in libSDL2-2.0.0.dylib libFLAC.14.dylib libogg.0.dylib; do
    cp -L "$deps/lib/$pair" Frameworks/
done
PATH="$deps/bin:$PATH" PKG_CONFIG_LIBDIR="$deps/lib/pkgconfig" MACOSX_DEPLOYMENT_TARGET=14.0 \
    make -j "${JOBS:-8}" eduke32 obj=.build/obj-metal-startup METAL_BACKEND=1 STARTUP_WINDOW=1 LTO=0 STRIP= \
    CFLAGS="-I$deps/include" LDFLAGS="-L$deps/lib -Wl,-rpath,@loader_path/Frameworks -Wl,-rpath,@loader_path/../Frameworks"

# VoidSW uses Classic and the shared GL4ES/ANGLE Metal path. It does not
# use the Duke-specific native setup window or MSL renderer.
PATH="$deps/bin:$PATH" PKG_CONFIG_LIBDIR="$deps/lib/pkgconfig" MACOSX_DEPLOYMENT_TARGET=14.0 \
    make -j "${JOBS:-8}" voidsw obj=.build/obj-voidsw-metal METAL_BACKEND=1 STARTUP_WINDOW=0 LTO=0 STRIP= \
    CFLAGS="-I$deps/include" LDFLAGS="-L$deps/lib -Wl,-rpath,@loader_path/Frameworks -Wl,-rpath,@loader_path/../Frameworks"
