#!/usr/bin/env python3
"""Check repository links, release references and upstream modification notices."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / name for name in ("README.md", "LICENSE.md", "CONTRIBUTING.md")]
DOCS.extend(sorted((ROOT / "docs").glob("*.md")))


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
            if url.fragment and target.suffix == ".md":
                check(unquote(url.fragment) in headings(target.read_text()), f"{doc.name} has a broken anchor {link}")
            count += 1
    print(f"PASS {count} local documentation links")


def check_version():
    config = (ROOT / "package/metal-version.sh").read_text()
    version = re.search(r"^version=(\d+\.\d+\.\d+)$", config, re.MULTILINE)[1]
    tag = f"v{version}-beta"
    archive = f"EDuke32-Metal-{version}-beta-macOS-app.zip"
    for filename in ("README.md", "docs/QUICKSTART.md", "docs/UPSTREAM-PROPOSAL.md"):
        text = (ROOT / filename).read_text()
        check(f"/releases/tag/{tag}" in text, f"Update release link in {filename}")
        if filename != "docs/UPSTREAM-PROPOSAL.md":
            check(f"/releases/download/{tag}/{archive}" in text, f"Update download in {filename}")
    for filename in ("package/1 - EDuke32 Metal Beta Guide.html", "package/App Archive Notices.md"):
        versions = set(re.findall(r"\b0\.1\.\d+\b", (ROOT / filename).read_text()))
        check(versions == {version}, f"Check beta numbers in {filename} — {versions}")
    print(f"PASS {tag} download links and offline version references")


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
    check_notices()
