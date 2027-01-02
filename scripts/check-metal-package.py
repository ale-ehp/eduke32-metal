#!/usr/bin/env python3
"""Check a public app ZIP on macOS, including its offline repair payload."""
import argparse
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import tempfile
import zipfile

from engine_profiles import BUILD, verify_engine

ROOT = Path(__file__).resolve().parents[1]
APP = "EDuke32 Metal Beta.app"
GUIDE = "1 - EDuke32 Metal Beta Guide.html"
RUNTIME = {
    "MacOS/eduke32", "MacOS/voidsw",
    "Frameworks/libSDL2-2.0.0.dylib", "Frameworks/libFLAC.14.dylib", "Frameworks/libogg.0.dylib",
    "Resources/metal-deps/angle/libEGL.dylib", "Resources/metal-deps/angle/libGLESv2.dylib",
    "Resources/metal-deps/gl4es/lib/libGL.dylib",
}
NOTICES = {
    "ANGLE-LICENSE.txt", "BUILD-ATTRIBUTION.txt", "BUILDLIC.TXT", "Chromium-LICENSE.txt",
    "Electron-LICENSE.txt", "Electron-LICENSES.chromium.html", "FLAC-COPYING.Xiph.txt",
    "GL4ES-LICENSE.txt", "SDL2-LICENSE.txt", "gpl-2.0.txt", "libogg-COPYING.txt",
    "libvpx-LICENSE.txt", "libvpx-PATENTS.txt",
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def verify_permissions(archive):
    """Inspect stored modes before ditto applies the extracting account's umask."""
    for entry in archive.infolist():
        path = Path(entry.filename)
        if path.parts[0] == "__MACOSX":
            continue
        mode = stat.S_IMODE(entry.external_attr >> 16)
        executable = entry.is_dir() or path.parent.name == "MacOS"
        required = 0o555 if executable else 0o444
        require(mode & required == required,
                f"Permissions {mode:04o} prevent a shared install — {entry.filename}")


def verify_binary(path, minimum):
    subprocess.run(["codesign", "--verify", "--strict", path], check=True)
    subprocess.run(["lipo", path, "-verify_arch", "arm64"], check=True)
    load = subprocess.check_output(["otool", "-arch", "arm64", "-l", path], text=True)
    target = re.search(r"^\s*minos (\d+\.\d+)", load, re.MULTILINE)
    require(target and tuple(map(int, target[1].split("."))) <= minimum,
            f"Missing or incompatible macOS deployment target in {path.name}")
    # otool -L also lists each dylib's own install name. Only inspect loads.
    dependencies = re.findall(r"cmd LC_(?:LOAD|LOAD_WEAK|REEXPORT|LOAD_UPWARD)_DYLIB\s+cmdsize \d+\s+name (.+?) \(offset", load)
    paths = re.findall(r"cmd LC_RPATH\s+cmdsize \d+\s+path (.+?) \(offset", load)
    require(dependencies, f"No load commands found for {path.name}")
    bundled = []
    for dep in dependencies:
        if dep.startswith(("/System/Library/", "/usr/lib/")):
            continue
        require(dep.startswith("@rpath/") and dep.replace("@rpath/", "Frameworks/") in RUNTIME,
                f"Unexpected dependency in {path.name} — {dep}")
        bundled.append(dep)
    return paths, bundled


def verify_runpaths(contents, images):
    """Check declared loads against this bundle, without using the build directory."""
    for executable in (path for path in images if path.parent == contents / "MacOS"):
        visited = set()

        def visit(binary, inherited):
            if binary in visited:
                return
            visited.add(binary)
            paths, dependencies = images[binary]
            search = []
            for path in paths:
                anchor, _, suffix = path.partition("/")
                require(anchor in ("@loader_path", "@executable_path"),
                        f"Non-portable run path in {binary.name} — {path}")
                origin = binary.parent if anchor == "@loader_path" else executable.parent
                folder = (origin / suffix).resolve()
                require(folder == contents or contents in folder.parents,
                        f"Run path outside the app in {binary.name} — {path}")
                search.append(folder)
            # FLAC loads libogg through the engine's inherited run paths.
            search.extend(inherited)
            for dep in dependencies:
                name = dep.removeprefix("@rpath/")
                target = contents / "Frameworks" / name
                require(target in images and any((folder / name).resolve() == target for folder in search),
                        f"Unresolved {dep} in {binary.name} when starting {executable.name}")
                visit(target, search)

        visit(executable, [])


def verify(root, runtime):
    app = root / APP
    contents = app / "Contents"
    resources = contents / "Resources"
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    version = info["CFBundleShortVersionString"]
    require(version == BUILD["version"] and info["CFBundleVersion"] == BUILD["build_number"],
            "App version or build number disagrees with package/metal-version.sh")
    launcher = contents / "MacOS" / info["CFBundleExecutable"]
    require(info["LSMinimumSystemVersion"] == "14.0", "Unexpected minimum macOS version")
    require(info["CFBundleIdentifier"] == "local.eduke32.metal.beta", "Unexpected bundle ID")
    tag = os.environ.get("GITHUB_REF", "")
    if tag.startswith("refs/tags/"):
        require(tag == f"refs/tags/v{version}-beta", f"Tag {tag} disagrees with app {version}")
    for engine in ("eduke32", "voidsw"):
        verify_engine(contents / "MacOS" / engine)
    guide = (root / GUIDE).read_bytes()
    require(guide == (ROOT / "package" / GUIDE).read_bytes() and version.encode() in guide,
            "Missing or out-of-date offline guide")
    notices = root / "Licenses"
    notice_index = (notices / "README.md").read_text()
    require(version in notice_index, "Out-of-date archive notices")
    # Compare names literally even when the Mac uses a case-insensitive volume.
    linked = {link for link in re.findall(r"\]\(([^)]+)\)", notice_index) if "://" not in link}
    staged = {path.name for path in notices.iterdir() if path.is_file() and path.name != "README.md"
              and not path.name.startswith(".")}
    require(linked == staged, f"Archive notice links and files differ: {sorted(linked ^ staged)}")
    for src in (ROOT / "docs/third-party").glob("*.txt"):
        require((notices / src.name).read_bytes() == src.read_bytes(), f"Incorrect notice {src.name}")
    for name in NOTICES:
        path = resources / "Licenses" / name
        require(path.stat().st_size, f"Empty notice {name}")
        if name in {"BUILDLIC.TXT", "BUILD-ATTRIBUTION.txt", "gpl-2.0.txt"}:
            require((notices / name).read_bytes() == path.read_bytes(), f"Mismatched notice {name}")

    files = {path.relative_to(contents).as_posix() for path in contents.rglob("*")
             if path.is_file() and (path.suffix == ".dylib" or path.parent.name == "MacOS")}
    require(files == RUNTIME | {"MacOS/" + launcher.name}, f"Unexpected runtime files {files}")
    with zipfile.ZipFile(resources / "runtime-repair.zip") as payload:
        verify_permissions(payload)
        names = sorted("Contents/" + name for name in RUNTIME)
        require(sorted(payload.namelist()) == names, "Unexpected repair archive contents")
        for name in names:
            require(payload.read(name) == (app / name).read_bytes(), f"Repair mismatch for {name}")
    images = {contents / name: verify_binary(contents / name, (14, 0)) for name in sorted(files)}
    verify_runpaths(contents, images)

    if runtime:
        env = dict(os.environ, EDUKE32_METAL_BETA_SUPPORT=str(root / "test-profile"))
        report = subprocess.check_output([launcher, "--check-dependencies"], env=env, text=True, timeout=30)
        require(f"EDuke32 Metal {version} Beta (build {info['CFBundleVersion']})" in report and
                report.count("— verified") == len(RUNTIME), report)
        print(report.strip())
    print(f"PASS {version} build {info['CFBundleVersion']} · {len(files)} signed arm64 binaries · repair and notices")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--runtime", action="store_true", help="Run the launcher check on a Mac with Metal")
    args = parser.parse_args()
    with zipfile.ZipFile(args.archive) as z:
        verify_permissions(z)
        for name in z.namelist():
            path = Path(name)
            require(path.parts[0] in {APP, GUIDE, "Licenses", "__MACOSX"} and ".." not in path.parts,
                    f"Unexpected package entry {name}")
            require(path.suffix.lower() not in {".grp", ".grpinfo", ".rts", ".map", ".art", ".con", ".esv",
                                                ".sav", ".cfg", ".log", ".dmo"}, f"Unexpected data file {name}")
    with tempfile.TemporaryDirectory(prefix="Metal ZIP test ") as tmp:
        subprocess.run(["ditto", "-x", "-k", args.archive, tmp], check=True)
        verify(Path(tmp).resolve(), args.runtime)


if __name__ == "__main__":
    main()
