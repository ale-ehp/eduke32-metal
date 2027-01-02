#!/bin/sh
set -eu
umask 022

standalone=0
if [ "${1:-}" = "--public" ]; then
    standalone=1
    shift
fi
if [ "$#" -ne 2 ]; then
    printf 'Usage: %s [--public] <signed-app> <new-zip>\n' "$0" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "$0")" && pwd)"
app="$(cd -- "$1" && pwd)"
archive="$(cd -- "$(dirname -- "$2")" && pwd)/$(basename -- "$2")"
work="$(mktemp -d "$(dirname -- "$archive")/.eduke32-transfer.XXXXXX")"
trap 'rm -rf -- "$work"' EXIT
stage="$work/content"
mkdir "$stage"

/usr/bin/codesign --verify --deep --strict "$app"
/usr/bin/ditto "$app" "$stage/EDuke32 Metal Beta.app"
cp "$root/package/1 - EDuke32 Metal Beta Guide.html" "$stage/"
chmod 0644 "$stage/1 - EDuke32 Metal Beta Guide.html"
if [ "$standalone" = 1 ]; then
    licenses="$stage/Licenses"
    mkdir "$licenses"
    cp "$root"/docs/third-party/*.txt "$licenses/"
    cp "$root/docs/BUILD-ATTRIBUTION.txt" "$root/source/duke3d/gpl-2.0.txt" "$licenses/"
    cp "$root/source/build/buildlic.txt" "$licenses/BUILDLIC.TXT"
    # The source links resolve on GitHub. All twelve notices sit together in the ZIP.
    sed -e 's@](\.\./docs/third-party/@](@g' \
        -e 's@](\.\./docs/BUILD-ATTRIBUTION\.txt)@](BUILD-ATTRIBUTION.txt)@g' \
        -e 's@](\.\./source/duke3d/gpl-2\.0\.txt)@](gpl-2.0.txt)@g' \
        -e 's@](\.\./source/build/buildlic\.txt)@](BUILDLIC.TXT)@g' \
        "$root/package/App Archive Notices.md" > "$licenses/README.md"
    chmod 0644 "$licenses/"*
fi
/usr/bin/ditto -c -k --sequesterRsrc "$stage" "$work/complete.zip"
# Publish only the complete archive and fail if the destination already exists.
if [ -d "$archive" ]; then
    printf 'Choose an unused output path: %s\n' "$archive" >&2
    exit 1
fi
/bin/ln -h "$work/complete.zip" "$archive"
