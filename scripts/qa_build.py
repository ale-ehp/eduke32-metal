"""Build temporary probes from an existing Metal build without changing the engine."""
import os
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def replace_once(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise RuntimeError(f"Expected one instrumentation point for {anchor!r}")
    return text.replace(anchor, replacement)


def build_probe(directory, sw, sources, instrument, *, qa=True):
    """Relink a probe against one build profile without changing its objects or executable."""
    suffix = "-qa" if qa else ""
    obj = Path((".build/obj-voidsw-metal" if sw else ".build/obj-metal-startup") + suffix)
    engine = ("voidsw" if sw else "eduke32") + suffix
    if not (ROOT / obj).is_dir() or not (ROOT / engine).is_file():
        raise SystemExit("Build the engines first with ./build-metal.sh" + (" --qa" if qa else ""))
    directory.mkdir()
    for name in ("Frameworks", "metal-deps"):
        (directory / name).symlink_to(ROOT / name, target_is_directory=True)
    for name, src in sources.items():
        (directory / src.name).write_text(instrument(name, (ROOT / src).read_text(), sw))
    deps = ROOT / ".build/deps"
    env = dict(os.environ, MACOSX_DEPLOYMENT_TARGET="14.0", PKG_CONFIG_LIBDIR=str(deps / "lib/pkgconfig"),
               PATH=f"{deps}/bin:{os.environ['PATH']}")
    steps = subprocess.check_output([
        "make", "-n", *[f"-W{src}" for src in sources.values()], "PRETTY_OUTPUT=0", engine, f"obj={obj}",
        f"EXESUFFIX={suffix}", f"METAL_QA={int(qa)}",
        "METAL_BACKEND=1", f"STARTUP_WINDOW={int(not sw)}", "LTO=0", "STRIP=", f"CFLAGS=-I{deps}/include",
        f"LDFLAGS=-L{deps}/lib -Wl,-rpath,@loader_path/Frameworks -Wl,-rpath,@loader_path/../Frameworks"
    ], cwd=ROOT, env=env, text=True)
    binary = directory / "probe"
    for line in steps.splitlines():
        if not line.startswith("clang++ "):
            continue
        cmd = shlex.split(line)
        for name, src in sources.items():
            original = str(obj / src.parts[1] / (name + ".o"))
            if original not in cmd:
                continue
            cmd[cmd.index(original)] = str(directory / (name + ".o"))
            if "-c" in cmd:
                cmd.extend(["-iquote", str(src.parent)])
                cmd[cmd.index(str(src))] = str(directory / src.name)
        dest = cmd.index("-o") + 1
        if cmd[dest] == engine:
            cmd[dest] = str(binary)
        if Path(cmd[dest]).parent == directory:
            subprocess.run(cmd, check=True, cwd=ROOT, env=env)
    subprocess.run(["codesign", "--verify", "--strict", binary], check=True)
    return binary
