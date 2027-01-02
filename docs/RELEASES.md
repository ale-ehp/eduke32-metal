# Downloads and source patches

For Apple silicon, download **0.1.25 Beta**. For code review, start with the [seven patches against 0.1.24](#seven-patches-in-0125) or the [voxel and bridge patches against EDuke32 r10673](#engine-patches). Each group has a different base.

## Mac builds

The app ZIP includes the runtime libraries and an offline guide. It requires Apple silicon, macOS 14 or later and your own game files. The matching source archive includes the tools I used to package that version. [First launch](QUICKSTART.md) · [Build from source](BUILD.md)

The [0.1.25 release notes](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.25-beta) identify build **26** and the runtime ID. Hold **Option** at launch and open **Dependencies…** to check both. I run the [camera tests](TESTING.md#build-26) in [separate QA executables](BUILD.md#build-the-qa-engines). The [Polymost timings](TESTING.md#native-polymost-and-angle) use 0.1.21.

| Beta and release notes | Mac app | Matching source | Checksums |
| --- | --- | --- | --- |
| [0.1.25](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.25-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/EDuke32-Metal-0.1.25-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/EDuke32-Metal-0.1.25-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/SHA256SUMS) |
| [0.1.24](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.24-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.24-beta/EDuke32-Metal-0.1.24-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.24-beta/EDuke32-Metal-0.1.24-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.24-beta/SHA256SUMS) |
| [0.1.23](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.23-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.23-beta/EDuke32-Metal-0.1.23-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.23-beta/EDuke32-Metal-0.1.23-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.23-beta/SHA256SUMS) |
| [0.1.22](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.22-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/EDuke32-Metal-0.1.22-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/EDuke32-Metal-0.1.22-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/SHA256SUMS) |
| [0.1.21](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.21-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.21-beta/EDuke32-Metal-0.1.21-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.21-beta/EDuke32-Metal-0.1.21-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.21-beta/SHA256SUMS) |
| [0.1.20](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.20-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.20-beta/EDuke32-Metal-0.1.20-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.20-beta/EDuke32-Metal-0.1.20-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.20-beta/SHA256SUMS) |
| [0.1.19](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.19-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.19-beta/EDuke32-Metal-0.1.19-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.19-beta/EDuke32-Metal-0.1.19-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.19-beta/SHA256SUMS) |
| [0.1.18](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.18-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.18-beta/EDuke32-Metal-0.1.18-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.18-beta/EDuke32-Metal-0.1.18-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.18-beta/SHA256SUMS) |
| [0.1.17](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.17-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.17-beta/EDuke32-Metal-0.1.17-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.17-beta/EDuke32-Metal-0.1.17-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.17-beta/SHA256SUMS) |
| [0.1.16](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.16-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.16-beta/EDuke32-Metal-0.1.16-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.16-beta/EDuke32-Metal-0.1.16-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.16-beta/SHA256SUMS) |
| [0.1.15](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.15-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.15-beta/EDuke32-Metal-0.1.15-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.15-beta/EDuke32-Metal-0.1.15-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.15-beta/SHA256SUMS) |

To verify just the current app, download its [ZIP checksum](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/EDuke32-Metal-0.1.25-beta-macOS-app.zip.sha256) into the same folder and run `shasum -c EDuke32-Metal-0.1.25-beta-macOS-app.zip.sha256`. The [0.1.25 checksum list](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/SHA256SUMS) covers the app, source and all seven patches. With those nine files present, run `shasum -c SHA256SUMS`. For one file, use `shasum -a 256 filename` and compare the matching line.

## Seven patches in 0.1.25

The app and source already include all seven. To review a change in isolation, apply its patch to [0.1.24 Beta](https://github.com/ale-ehp/eduke32-metal/tree/a050d3aa76c5323fdcfcdfb16b1460bd096ef05e), commit `a050d3aa7`. That base includes the Metal port and EDuke32 r10676.

| Download | What to check |
| --- | --- |
| [01 · Ion Fury archives](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/01-ion-fury-archives.patch) | [Keep a usable fallback when a comment mentions the CRC. Let a matching game definition win.](TESTING.md#ion-fury-archive-selection) |
| [02 · Audio output](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/02-silent-audio.patch) | [Start silently from the output picker. Keep save and cancel as separate results.](TESTING.md#launcher-choices) |
| [03 · Shadow Warrior](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/03-voidsw-startup.patch) | [Offer Play Shadow Warrior when VoidSW has no startup window.](TESTING.md#launcher-choices) |
| [04 · Model palettes](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/04-model-palettes.patch) | [Keep MD3 and KVX identity stable when a shadow changes the palette.](TESTING.md#model-palettes-and-shadows) |
| [05 · ZIP permissions](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/05-package-permissions.patch) | [Check every stored mode in the distribution and repair ZIPs.](TESTING.md#package-controls) |
| [06 · Library lookup](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/06-macos-runpaths.patch) | [Resolve the app’s library paths from each engine, including FLAC’s load of libogg.](TESTING.md#package-controls) [Keep build paths out of FLAC.](BUILD.md#runtime-dependency-checks) |
| [07 · Release links](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/07-release-links.patch) | [Require the app ZIP and the checksum to have separate, current links.](TESTING.md#package-controls) |

I applied and built each patch separately. For every subset I applied each remaining patch and compared the resulting Git trees. Each subset produced a single Git tree across all 448 transitions. Applying the full set in forward and reverse order also reproduced the tree of the [seventh commit](https://github.com/ale-ehp/eduke32-metal/commit/f10616c347cfd62a6e0bfa091abf94b08d8c9f8a) before the workflow, version, additional QA and release documentation.

To check model selection without game data, use a fresh worktree in a clone of this repository.

```sh
git worktree add --detach ../eduke32-palettes v0.1.24-beta
cd ../eduke32-palettes
git -c core.whitespace=cr-at-eol am --3way --keep-cr "$HOME/Downloads/04-model-palettes.patch"
./build-metal.sh
python3 -B scripts/test-voxel-resources.py
```

For the optional [rendered shadow comparison](BUILD.md#model-palettes-with-duke-shareware), use the full 0.1.25 source and Duke Nukem 3D shareware.

## Four changes in 0.1.24

The app and source archive include all four changes. For an isolated review, apply any one patch to [EDuke32 Metal 0.1.23 Beta](https://github.com/ale-ehp/eduke32-metal/tree/b8f03fc0339e5172dbc448456f52bb15dd3527df), commit `b8f03fc03`. This base includes the port and EDuke32 r10676. Each patch carries its own test.

| Download | What to check | Test after `./build-metal.sh` |
| --- | --- | --- |
| [01 · Voxel resources](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.24-beta/01-polymer-voxel-resources.patch) | [Texture orientation, reused GL names and sprite fallback](TESTING.md#voxel-resources) | `python3 -B scripts/test-voxel-resources.py` |
| [02 · Polymer map uploads](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.24-beta/02-polymer-map-uploads.patch) | [Skip byte-identical writes on Apple OpenGL](TESTING.md#map-buffer-writes) | `python3 -B scripts/test-polymer-uploads.py` |
| [03 · Wall junctions](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.24-beta/03-polymer-wall-junctions.patch) | [Cover the first frame after a turn](TESTING.md#first-frame-after-a-turn) · [#42](https://github.com/ale-ehp/eduke32-metal/issues/42) | `python3 -B scripts/test-polymer-walls.py` |
| [04 · Mac launcher](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.24-beta/04-macos-launcher.patch) | [Pass the selected game to the engine without reusing an AppKit session](TESTING.md#launcher-and-appkit) · [#43](https://github.com/ale-ehp/eduke32-metal/issues/43) | `python3 -B scripts/test-launcher-archives.py` |

I built each patch on its own. Applying all four in each of the 24 orders produced the same engine, launcher and test files. The release also includes the CI workflow, the version change, documentation and an optional [timing probe](TESTING.md#map-buffer-writes).

From a clone with the 0.1.23 tag, try the wall change in a separate worktree. I use `--keep-cr` to preserve the original line endings in the launcher patch.

```sh
git worktree add --detach ../eduke32-check v0.1.23-beta
cd ../eduke32-check
git -c core.whitespace=cr-at-eol am --3way --keep-cr "$HOME/Downloads/03-polymer-wall-junctions.patch"
./build-metal.sh
python3 -B scripts/test-polymer-walls.py
```

## Four fixes in 0.1.23

The app and source archive already include all four changes. I exported one commit per patch and tested each on [`b48c8fd1e`](https://github.com/ale-ehp/eduke32-metal/tree/b48c8fd1efa56d7afb8c96e72c4928c6a514d41e), the **Metal port after integrating r10676 and the earlier audio changes**. Applying the four patches in forward and reverse order produced the [same source tree](https://github.com/ale-ehp/eduke32-metal/tree/fc62e047cb9e9bd69e12deba0a191f463d01accd). [Failure cases and controls](TESTING.md#four-regression-tests)

| Change and diff | Download | Test after `./build-metal.sh` |
| --- | --- | --- |
| [Bound `allplayers` after a save load](https://github.com/ale-ehp/eduke32-metal/commit/2b9ccc4bea6eb18cda14bf3d62cfcac7378ff417) | [01-allplayers-load.patch](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.23-beta/01-allplayers-load.patch) | [`test-upstream-10676.py`](../scripts/test-upstream-10676.py) |
| [Include slot zero in `EVENT_INIT`](https://github.com/ale-ehp/eduke32-metal/commit/37aec72114279c5241371594256f79cc301d87bc) | [02-allplayers-init.patch](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.23-beta/02-allplayers-init.patch) | [`test-upstream-10676.py`](../scripts/test-upstream-10676.py) |
| [Check the declared Vorbis comment length](https://github.com/ale-ehp/eduke32-metal/commit/cb7c83e0ff94d26a3197721166fe4530c974c72d) | [03-vorbis-tag-length.patch](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.23-beta/03-vorbis-tag-length.patch) | [`test-metal-audio.py`](../scripts/test-metal-audio.py) |
| [Preserve callback suppression across decoder waits](https://github.com/ale-ehp/eduke32-metal/commit/fc62e047cb9e9bd69e12deba0a191f463d01accd) | [04-mixer-callbacks.patch](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.23-beta/04-mixer-callbacks.patch) | [`test-metal-audio.py`](../scripts/test-metal-audio.py) |

To review just the reload fix in a clone of this repository, put the patch in `Downloads` and create a separate working tree.

```sh
git worktree add --detach ../eduke32-reload b48c8fd1efa56d7afb8c96e72c4928c6a514d41e
cd ../eduke32-reload
git am "$HOME/Downloads/01-allplayers-load.patch"
./build-metal.sh
python3 -B scripts/test-upstream-10676.py
```

Use the same starting commit for any other patch. The [r10673 series](#engine-patches) below has its own instructions and checksum file.

## Engine patches

The [r10673 review guide](UPSTREAM-PROPOSAL.md) covers the two standalone patches, the Mac series and the tests for each change. I prepared [Metal review 1](https://github.com/ale-ehp/eduke32-metal/releases/tag/metal-review-1) against [EDuke32 r10673](https://github.com/ale-ehp/eduke32-metal/commit/0baaeaab4d4169e6842a45002298b4458aff49a0).

| Scope | Inspect | Download |
| --- | --- | --- |
| Polymer voxel loading, rendering and lighting | [6 BUILD files and 1 VoidSW file](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) | [Voxel patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Polymer-voxels.patch) |
| Rotating bridges with upstream diagnostics | [2 game files](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...5bcc48b5c54b2670b84e1c1517d6191d78668f93) | [Bridge patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Bridge-controllers.patch) |
| Complete review series, including both changes | [9 commits](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...e5e2e4eaed210f65b833e61c56a102640447dfea) | [Mailbox](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Metal-review.mbox) |

[Patch checksums](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/SHA256SUMS) · [Application instructions and tests](UPSTREAM-PROPOSAL.md#apply-the-patches)

Apply the mailbox once to a clean r10673 checkout for the full series. It includes the voxel patch as commit 1. Commit 6 contains the bridge fix and [one port-specific change to map diagnostics](UPSTREAM-PROPOSAL.md#why-the-bridge-patch-differs-from-commit-6).

Keep the `metal-review-1` downloads separate from the Mac release. Both use the filename `SHA256SUMS` for different sets of files.
