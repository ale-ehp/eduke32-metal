#!/bin/sh
set -eu
umask 022
cd -- "$(dirname -- "$0")"
. ./package/metal-version.sh
python3 -B scripts/engine_profiles.py
app="${1:-$PWD/dist/EDuke32 Metal Beta.app}"
if [ -e "$app" ]; then
    printf 'Choose an unused output path: %s\n' "$app" >&2
    exit 1
fi
root="$app/Contents"
frameworks="$root/Frameworks"
resources="$root/Resources"
mkdir -p "$root/MacOS" "$frameworks" "$resources/metal-deps/angle" "$resources/metal-deps/gl4es/lib" "$resources/Licenses"
if [ ! -s metal-deps/angle/libEGL.dylib ] || [ ! -s metal-deps/angle/libGLESv2.dylib ] ||
   [ ! -s .build/notices/Electron-LICENSE.txt ] || [ ! -s .build/notices/Electron-LICENSES.chromium.html ]; then
    ./scripts/fetch-angle.sh
fi
cp eduke32 voidsw "$root/MacOS/"
upstream_resources=platform/Apple/bundles/EDuke32.app/Contents/Resources
cp "$upstream_resources/game.png" "$upstream_resources/eduke32.icns" "$resources/"
cp -L Frameworks/libSDL2-2.0.0.dylib Frameworks/libFLAC.14.dylib Frameworks/libogg.0.dylib "$frameworks/"
cp metal-deps/angle/libEGL.dylib metal-deps/angle/libGLESv2.dylib "$resources/metal-deps/angle/"
cp metal-deps/gl4es/lib/libGL.dylib "$resources/metal-deps/gl4es/lib/"
licenses="$resources/Licenses"
cp source/build/buildlic.txt "$licenses/BUILDLIC.TXT"
cp docs/BUILD-ATTRIBUTION.txt source/duke3d/gpl-2.0.txt metal-deps/gl4es-src/LICENSE "$licenses/"
mv "$licenses/LICENSE" "$licenses/GL4ES-LICENSE.txt"
cp .build/sources/sdl/LICENSE.txt "$licenses/SDL2-LICENSE.txt"
cp .build/sources/ogg/COPYING "$licenses/libogg-COPYING.txt"
cp .build/sources/flac/COPYING.Xiph "$licenses/FLAC-COPYING.Xiph.txt"
cp .build/sources/vpx/LICENSE "$licenses/libvpx-LICENSE.txt"
cp .build/sources/vpx/PATENTS "$licenses/libvpx-PATENTS.txt"
cp .build/notices/Electron-LICENSE.txt .build/notices/Electron-LICENSES.chromium.html "$licenses/"
tar -xOf vendor/sources/angle-c5bf49e78850a5335a8fa2a7bfb53b559fbfc927.tar.gz \
    angle-c5bf49e78850a5335a8fa2a7bfb53b559fbfc927/LICENSE >"$licenses/ANGLE-LICENSE.txt"
cp vendor/sources/chromium-LICENSE "$licenses/Chromium-LICENSE.txt"
cat > "$root/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>EDuke32 Metal Beta</string>
  <key>CFBundleDisplayName</key><string>EDuke32 Metal Beta</string>
  <key>CFBundleIdentifier</key><string>local.eduke32.metal.beta</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleIconFile</key><string>eduke32.icns</string>
  <key>CFBundleExecutable</key><string>EDuke32 Metal Beta</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleVersion</key><string>$build_number</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
# cp can preserve owner-only permissions from a private source checkout.
# Set modes on the new bundle before signing and building the repair ZIP.
find "$app" -type d -exec chmod 0755 {} +
find "$app" -type f -exec chmod 0644 {} +
chmod 0755 "$root/MacOS/eduke32" "$root/MacOS/voidsw" \
    "$frameworks/"*.dylib "$resources/metal-deps/gl4es/lib/libGL.dylib"
identity=${EDUKE32_CODESIGN_IDENTITY:--}
sign() {
    if [ "$identity" = '-' ]; then
        codesign --force --sign - --timestamp=none "$1"
    else
        codesign --force --sign "$identity" --timestamp --options runtime "$1"
    fi
}
for dylib in "$frameworks/"*.dylib "$resources/metal-deps/angle/"*.dylib "$resources/metal-deps/gl4es/lib/libGL.dylib"; do
    sign "$dylib"
done
sign "$root/MacOS/eduke32"
sign "$root/MacOS/voidsw"
# Hash the final signed runtime bytes and embed their catalog in the launcher.
build_dir="$(mktemp -d)"
trap 'rm -rf -- "$build_dir"' EXIT
app="$(cd "$app" && pwd)"
payload="$app/Contents/Resources/runtime-repair.zip"
catalog="$build_dir/metal-beta-manifest.h"
cat > "$build_dir/runtime-files" <<'LIST'
Contents/MacOS/eduke32|EDuke32 engine (includes static libvpx 1.16.0)
Contents/MacOS/voidsw|VoidSW engine
Contents/Frameworks/libSDL2-2.0.0.dylib|SDL 2.30.3 (linked by engine)
Contents/Frameworks/libFLAC.14.dylib|FLAC 1.5.0 (linked by engine)
Contents/Frameworks/libogg.0.dylib|libogg 1.3.6 (linked by FLAC)
Contents/Resources/metal-deps/angle/libEGL.dylib|ANGLE EGL (loaded by Metal backend)
Contents/Resources/metal-deps/angle/libGLESv2.dylib|ANGLE GLESv2 (loaded by Metal backend)
Contents/Resources/metal-deps/gl4es/lib/libGL.dylib|GL4ES (loaded by Metal backend)
LIST
{
    printf 'static NSString *const RuntimeRelease = @"%s";\n' "$version"
    printf '%s\n' 'static const struct { __unsafe_unretained NSString *path, *name, *digest; } RuntimeFiles[] = {'
    while IFS='|' read -r path label; do
        lipo "$app/$path" -verify_arch arm64
        digest="$(/usr/bin/shasum -a 256 "$app/$path" | cut -d ' ' -f1)"
        printf '    { @"%s", @"%s", @"%s" },\n' "$path" "$label" "$digest"
        (cd "$app" && /usr/bin/zip -q -X "$payload" "$path")
    done < "$build_dir/runtime-files"
    printf '%s\n' '};' 'static const NSUInteger RuntimeFileCount = sizeof(RuntimeFiles) / sizeof(*RuntimeFiles);'
    digest="$(/usr/bin/shasum -a 256 "$payload" | cut -d ' ' -f1)"
    printf 'static NSString *const RuntimePayloadDigest = @"%s";\n' "$digest"
} > "$catalog"
clang -Wall -Wextra -Werror -fobjc-arc -arch arm64 -arch x86_64 -mmacosx-version-min=14.0 -O2 \
    -framework Cocoa -framework Metal -framework Security -framework CoreAudio -lz -I"$build_dir" -Isource/audiolib/include \
    platform/Apple/metal-beta-launch.m platform/Apple/metal-beta-dependencies.m platform/Apple/metal-beta-audio.m -o "$app/Contents/MacOS/EDuke32 Metal Beta"
# Keep the Finder launcher hardened without an audio-input entitlement.
if [ "$identity" = "-" ]; then
    codesign --force --sign - --options runtime "$app"
else
    sign "$app"
fi
codesign --verify --deep --strict --verbose=2 "$app"
