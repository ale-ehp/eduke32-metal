#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")/.."
root=$PWD
jobs=${JOBS:-8}
export MACOSX_DEPLOYMENT_TARGET=14.0
source_paths="-ffile-prefix-map=$root=. -fdebug-prefix-map=$root=."
work="$root/.build"
prefix="$work/deps"
mkdir -p "$work/sources" "$prefix"
rm -f "$prefix/.metal-dependency-recipe"
shasum -c vendor/source-sha256.txt
src() {
    dest="$work/sources/$1"
    if [ ! -d "$dest" ]; then
        mkdir "$dest"
        tar -xf "$root/vendor/sources/$2" --strip-components=1 -C "$dest"
    fi
}
build() {
    name="$1"
    shift
    cmake -S "$work/sources/$name" -B "$work/$name" -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_NAME_DIR=@rpath \
        -DCMAKE_PREFIX_PATH="$prefix" -DCMAKE_OSX_ARCHITECTURES=arm64 \
        -DCMAKE_OSX_DEPLOYMENT_TARGET=14.0 -DCMAKE_C_FLAGS="$source_paths" \
        -DCMAKE_CXX_FLAGS="$source_paths" "$@"
    cmake --build "$work/$name" --parallel "$jobs"
    cmake --install "$work/$name"
}

src sdl SDL2-2.30.3-source.tar.gz
src ogg libogg-1.3.6.tar.xz
src flac flac-1.5.0-source.tar.xz
src vpx libvpx-1.16.0-source.tar.gz
build sdl -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TEST=OFF -DSDL_TESTS=OFF
build ogg -DBUILD_SHARED_LIBS=ON -DBUILD_TESTING=OFF
# FLAC inherits the engine's run paths for libogg. Adding the build
# directory here and removing it at install time still shifts __text
# by a path-dependent number of bytes in the linked Mach-O image.
build flac -DBUILD_SHARED_LIBS=ON -DBUILD_CXXLIBS=OFF -DBUILD_PROGRAMS=OFF \
    -DBUILD_EXAMPLES=OFF -DBUILD_TESTING=OFF -DBUILD_DOCS=OFF -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON
if [ ! -e "$work/vpx/Makefile" ]; then
    mkdir -p "$work/vpx"
    (cd "$work/vpx" && "$work/sources/vpx/configure" --prefix="$prefix" --target=arm64-darwin20-gcc \
        --disable-examples --disable-tools --disable-unit-tests --disable-docs --enable-pic --enable-vp8 --enable-vp9)
fi
make -C "$work/vpx" -j "$jobs"
make -C "$work/vpx" install
"$root/scripts/build-gl4es.sh"
# An unchanged library can keep its old mtime after a successful install.
# Record the recipe only once all dependencies have been installed.
cp "$root/scripts/build-dependencies.sh" "$prefix/.metal-dependency-recipe"
