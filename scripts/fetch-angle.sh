#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")/.."
version=43.8.13
name="electron-v$version-darwin-arm64.zip"
source_url="https://github.com/electron/electron/releases/download/v$version/$name"
sha=82ed76b2e3e1c8c670e135e081aa6e3b72015e72b3829cc88427c272e5489d5e
mkdir -p .build/inputs metal-deps/angle .build/notices
input=".build/inputs/$name"
if [ ! -f "$input" ]; then
    curl -fL --retry 2 "$source_url" -o "$input.part"
    printf '%s  %s\n' "$sha" "$input.part" | shasum -c
    mv "$input.part" "$input"
fi
printf '%s  %s\n' "$sha" "$input" | shasum -c
prefix='Electron.app/Contents/Frameworks/Electron Framework.framework/Versions/A/Libraries'
for name in libEGL.dylib libGLESv2.dylib; do
    unzip -p "$input" "$prefix/$name" >"metal-deps/angle/$name"
done
unzip -p "$input" LICENSE >.build/notices/Electron-LICENSE.txt
unzip -p "$input" LICENSES.chromium.html >.build/notices/Electron-LICENSES.chromium.html
