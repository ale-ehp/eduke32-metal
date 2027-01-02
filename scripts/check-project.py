#!/usr/bin/env python3
"""Check links, release assets, measurements and upstream modification notices."""
import csv
import html
import math
import os
from pathlib import Path
import re
import statistics
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / name for name in ("README.md", "LICENSE.md", "CONTRIBUTING.md")]
DOCS.extend(sorted((ROOT / "docs").glob("*.md")))
DOCS.extend([ROOT / "package/App Archive Notices.md", ROOT / ".github/PULL_REQUEST_TEMPLATE.md"])


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def headings(text):
    for title in re.findall(r"^#+ (.+)$", text, re.MULTILINE):
        yield re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")


def check_links():
    count = 0
    for doc in DOCS:
        for link in re.findall(r"\]\(([^)\s]+)\)", doc.read_text()):
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            target = (doc.parent / unquote(url.path)).resolve() if url.path else doc
            check(target.exists() and ROOT in target.parents, f"{doc.name} has a broken link to {link}")
            check(target.name in {p.name for p in target.parent.iterdir()}, f"{doc.name} link case mismatch: {link}")
            if url.fragment and target.suffix == ".md":
                check(unquote(url.fragment) in headings(target.read_text()), f"{doc.name} has a broken anchor {link}")
            count += 1
    print(f"PASS {count} local documentation links")


def release_links(text):
    """Read the Markdown links and HTML buttons used by the entry pages."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n.*?^ {0,3}\1[ \t]*$", "", text)
    text = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "", text, flags=re.DOTALL)
    links = set(re.findall(r"(?<!!)\[[^\]\n]*\]\(\s*<?(https://[^>\s)]+)>?(?:\s+\"[^\"]*\")?\s*\)", text))
    links.update(re.findall(r"""<a\b[^>]*?\bhref\s*=\s*["'](https://[^"']+)["']""", text, re.I))
    links.update(re.findall(r"<(https://[^>\s]+)>", text))
    return {html.unescape(link) for link in links}


def check_downloads(filename, text, published):
    tag = f"v{published}-beta"
    releases = "https://github.com/ale-ehp/eduke32-metal/releases"
    base = f"{releases}/download/{tag}/"
    app = f"{base}EDuke32-Metal-{published}-beta-macOS-app.zip"
    required = {f"{releases}/tag/{tag}"}
    if filename != "docs/UPSTREAM-PROPOSAL.md":
        required.add(app)
    if filename in ("docs/QUICKSTART.md", "docs/RELEASES.md"):
        required.add(app + ".sha256")
    if filename != "docs/QUICKSTART.md":
        required.add(f"{base}EDuke32-Metal-{published}-beta-source.tar.gz")
    if filename in ("README.md", "docs/RELEASES.md"):
        required.add(base + "SHA256SUMS")
    links = release_links(text)
    missing = required - links
    check(not missing, f"Missing download in {filename} — {sorted(missing)}")
    if filename in ("README.md", "docs/QUICKSTART.md"):
        for link in links:
            if link.startswith(releases + "/download/") and link.endswith(("-macOS-app.zip", "-macOS-app.zip.sha256")):
                check(link in (app, app + ".sha256"), f"Conflicting download in {filename} — {link}")


def check_version():
    config = (ROOT / "package/metal-version.sh").read_text()
    version = re.search(r"^version=(\d+\.\d+\.\d+)$", config, re.MULTILINE)[1]
    published = re.search(r"^published_version=(\d+\.\d+\.\d+)$", config, re.MULTILINE)[1]
    if os.environ.get("GITHUB_REF", "").startswith("refs/tags/v"):
        check(published == version, "Update published_version and the release links before tagging")
        check(os.environ["GITHUB_REF"] == f"refs/tags/v{version}-beta", "Release tag disagrees with the build")
    tag = f"v{published}-beta"
    for filename in ("README.md", "docs/QUICKSTART.md", "docs/UPSTREAM-PROPOSAL.md", "docs/RELEASES.md"):
        check_downloads(filename, (ROOT / filename).read_text(), published)
    build = re.search(r"^build_number=(\d+)$", config, re.MULTILINE)[1]
    form = (ROOT / ".github/ISSUE_TEMPLATE/bug.yml").read_text()
    check(f"{version} Beta, build {build}" in form, "Update the issue form example")
    for filename in ("package/1 - EDuke32 Metal Beta Guide.html", "package/App Archive Notices.md"):
        versions = set(re.findall(r"\b0\.1\.\d+\b", (ROOT / filename).read_text()))
        check(versions == {version}, f"Check beta numbers in {filename} — {versions}")
    print(f"PASS {tag} download links and {version} offline version references")


def check_polymost_measurements():
    """Recompute the published medians from frame counts and unrounded elapsed times."""
    data = ROOT / "docs/measurements/polymost-backends-0.1.21.csv"
    with data.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    scenes = {
        "E1L1": ("983ad923", -31243, 7160),
        "Aftershock-save-A": ("e175fb41", 37154, 18456),
        "Aftershock-town": ("e175fb41", 52872, 23880),
    }
    digest = "7dcf4820783f17ca7ed8ba1d3c599f89152b96a7c2219af3bf2f99b884501405"
    check(len(rows) == 12 * len(scenes), "Expected six pairs per scene")
    home = (ROOT / "README.md").read_text()
    notes = (ROOT / "docs/TESTING.md").read_text()
    for scene, start in scenes.items():
        samples = [row for row in rows if row["scene"] == scene]
        native, angle = "polymost", "polymost-angle"
        check([r["mode"] for r in samples] == [native, angle, angle, native] * 3, f"Run order for {scene}")
        rates = {native: [], angle: []}
        for i, row in enumerate(samples):
            check(row["engine_sha256"] == digest and int(row["run"]) == 1 + i // 2, f"Build or pair in {scene}")
            check((row["grp_crc32"], int(row["x0"]), int(row["y0"])) == start, f"Start for {scene}")
            check((row["x0"], row["y0"]) != (row["x1"], row["y1"]), f"No movement in {scene}")
            settings = tuple(int(row[k]) for k in ("renderer", "bpp", "width", "height", "maxfps", "vsync"))
            check(settings == (3, 32, 3840, 2160, -2, 0), f"Unexpected settings for {scene}")
            frames, elapsed = int(row["frames"]), int(row["elapsed_ns"])
            check(frames > 0 and elapsed >= 5_000_000_000, f"Short sample in {scene}")
            rate = frames * 1e9 / elapsed
            check(row["fps"] == f"{rate:.3f}", f"FPS differs from measured time in {scene}")
            rates[row["mode"]].append(rate)
        medians = [statistics.median(r) for r in rates.values()]
        check(f"| {medians[0]:,.2f} FPS | {medians[1]:,.2f} FPS |" in home, f"README medians for {scene}")
        ranges = [f"{statistics.median(r):,.2f} ({min(r):,.2f}–{max(r):,.2f})" for r in rates.values()]
        check(f"| {ranges[0]} | {ranges[1]} | {medians[0] / medians[1]:.2f}× |" in notes,
              f"Published range or ratio for {scene}")
    print(f"PASS {len(rows)} offscreen measurements, ranges and medians")


def check_polymer_measurements():
    data = ROOT / "docs/measurements/polymer-uploads-0.1.24.csv"
    notes = (ROOT / "docs/TESTING.md").read_text()
    with data.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    check(len(rows) == 96, "Expected two 48-frame Polymer runs")
    for driver, label, requests in (("ANGLE", "ANGLE Metal", 0), ("OpenGL", "Apple OpenGL", 4095)):
        run = [r for r in rows if r["driver"] == driver]
        schedule = [0, 1, 1, 0, 1, 0, 0, 1] * 6
        check(len(run) == len(schedule), f"Missing frames for {driver}")
        samples = {0: [], 1: []}
        for i, (row, mode) in enumerate(zip(run, schedule)):
            check(int(row["frame"]) == i and int(row["forward_all"]) == mode, f"{driver} order at {i}")
            check(int(row["map_requests"]) == requests and int(row["map_writes"]) == mode * requests,
                  f"{driver} map updates at {i}")
            ms = float(row["elapsed_ms"])
            check(math.isfinite(ms) and ms > 0, f"{driver} timing at {i}")
            samples[mode].append(ms)
        medians = [statistics.median(samples[mode]) for mode in (1, 0)]
        check(f"| {label} | {requests:,} | {requests:,} | 0 | {medians[0]:.3f} | {medians[1]:.3f} |" in notes,
              f"Published map writes or draw times for {label}")
    print(f"PASS {len(rows)} Polymer samples, map writes and medians")


def check_notices():
    rows = (ROOT / "docs/MODIFICATION-NOTICES.tsv").read_text().splitlines()[1:]
    names = set()
    for row in rows:
        path, notice = row.split("\t")
        check(path not in names, f"Duplicate notice for {path}")
        names.add(path)
        with (ROOT / path).open("rb") as source:
            check(source.readline().decode().strip() == notice, f"Check modification notice in {path}")
    print(f"PASS {len(names)} indexed source notices")


if __name__ == "__main__":
    check_links()
    check_version()
    check_polymost_measurements()
    check_polymer_measurements()
    check_notices()
