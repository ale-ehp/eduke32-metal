#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")/.."
root=$PWD
jobs=${JOBS:-8}
export MACOSX_DEPLOYMENT_TARGET=14.0
source_paths="-ffile-prefix-map=$root=. -fdebug-prefix-map=$root=."
work="$root/.build"
cmake -S "$root/metal-deps/gl4es-src" -B "$work/gl4es" -DNOX11=ON -DNOEGL=ON \
    -DNO_LOADER=ON -DNO_INIT_CONSTRUCTOR=ON -DGLX_STUBS=ON -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=14.0 \
    -DCMAKE_C_FLAGS="$source_paths" -DCMAKE_CXX_FLAGS="$source_paths"
cmake --build "$work/gl4es" --parallel "$jobs"
mkdir -p "$root/metal-deps/gl4es/lib"
dest="$root/metal-deps/gl4es/lib/libGL.dylib"
# Replace only this checkout's generated library, even when it was a symlink.
cp "$root/metal-deps/gl4es-src/lib/libGL.dylib" "$dest.tmp.$$"
mv -f "$dest.tmp.$$" "$dest"
