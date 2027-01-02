# Changes from EDuke32 r10673

I traced two problems on the Mac back to [EDuke32 r10673](https://voidpoint.io/terminx/eduke32/-/commit/0baaeaab4d4169e6842a45002298b4458aff49a0). A direct Polymer launch leaves Ion Fury’s medkits flat. A rotating bridge with a missing pivot can later operate on an unrelated sprite. Both fixes can be reviewed and tested without Metal.

[Try 0.1.25 on a Mac](#try-it-on-a-mac) · [Mac app, source and checksums](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.25-beta) · [Review the Mac port](#review-series) · [Apply a patch](#apply-the-patches)

## Two independent changes

For EDuke32, start with the standalone patch for the problem you want to test. Each applies directly to `0baaeaab4`. The [full mailbox](#review-series) already includes both fixes.

| Standalone patch | What changes | Relation to the Mac series |
| --- | --- | --- |
| **Polymer voxels** · [Diff](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) · [Download .patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Polymer-voxels.patch) | Reuse EDuke32’s mesher at Polymer startup and supply normals for lighting. [Desktop GL test](#desktop-gl-control) | Same source changes as commit 1. |
| **Rotating bridges** · [Diff](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...5bcc48b5c54b2670b84e1c1517d6191d78668f93) · [Download .patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Bridge-controllers.patch) | Register a controller only after finding its pivot. Check its identity again on activation. [Recycled slot test](TESTING.md#rotating-bridge-controllers) | Same gameplay fix as [commit 6](#why-the-bridge-patch-differs-from-commit-6). The patch preserves r10673’s error reporting. |

I compiled EDuke32 and VoidSW with `METAL_BACKEND=0` for each patch. For voxels I compared rendered frames on Apple OpenGL 2.1. For the bridge I tested the game logic in memory, without loading a map or opening a window. The dated comments record which upstream files I changed.

### Why the bridge patch differs from commit 6

`A_Spawn` wrote the controller index to `sector.hitag` before finding its pivot. The game could discard that controller and reuse its slot. By the time `G_OperateSectors` ran, a check for a live sprite could pass for the wrong actor. I tested both functions by [putting each original file back separately](TESTING.md#rotating-bridge-controllers).

I found [seven unpaired rotators](https://github.com/ale-ehp/eduke32-metal/issues/33) in Ion Fury and Aftershock. Only two were in bridge sectors. The controller checks use only sector and sprite state, so I kept the [standalone branch](https://github.com/ale-ehp/eduke32-metal/tree/review/bridge-logic-r10673) free of map-specific data.

In [commit 6 of the Mac series](https://github.com/ale-ehp/eduke32-metal/commit/51100b1538222872a8e811ab0e7c5d0708c0154a) I also log those seven markers at `INFO`. The [map fingerprint, sprite index, position and tag](https://github.com/ale-ehp/eduke32-metal/blob/51100b1538222872a8e811ab0e7c5d0708c0154a/source/duke3d/src/game.cpp#L1447-L1482) must match. Edited maps and dynamically spawned sprites still take the [original error path](https://github.com/ale-ehp/eduke32-metal/blob/51100b1538222872a8e811ab0e7c5d0708c0154a/source/duke3d/src/game.cpp#L3323-L3335).

[Compare the two files in Git](#inspect-the-published-commits) · [Saves and demo playback from 0.1.20](TESTING.md#saves-and-demos-from-0120)

## Review series

The [nine commits](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...e5e2e4eaed210f65b833e61c56a102640447dfea) on [`review/metal-r10673`](https://github.com/ale-ehp/eduke32-metal/tree/review/metal-r10673) start at `0baaeaab4`. I put the Finder launcher last so the engine changes can be reviewed separately. [Download the mailbox](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Metal-review.mbox) · [Frame walkthrough](RENDERING.md)

To build the current Mac app, use the [0.1.25 distribution source](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/EDuke32-Metal-0.1.25-beta-source.tar.gz). It includes the dependency sources, manifest generator, packaging scripts and [optional QA engines](BUILD.md#build-the-qa-engines). The review branch omits those tools and the engine benchmark. Supply game data separately.

The Mac app includes r10674 through r10676. The [0.1.23](RELEASES.md#four-fixes-in-0123), [0.1.24](RELEASES.md#four-changes-in-0124) and [0.1.25](RELEASES.md#seven-patches-in-0125) patches each target the preceding Metal beta. For EDuke32 r10673, use the mailbox or the two standalone patches above.

| Commit | Scope | What to inspect |
| --- | --- | --- |
| [1 · `2018c3a80`](https://github.com/ale-ehp/eduke32-metal/commit/2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) | Polymer voxels | Mesh lifetime, model precedence, pivot, winding and per-light normals. |
| [2 · `3fae4be2a`](https://github.com/ale-ehp/eduke32-metal/commit/3fae4be2a23c2328f19a4c0e833779888d5ab267) | SDL and EGL | SDL owns the window. Native presentation moves ANGLE to a 1 × 1 pbuffer. The next commit enables both Objective-C++ objects together. |
| [3 · `58d0b57d3`](https://github.com/ale-ehp/eduke32-metal/commit/58d0b57d36e8d628d1d844c64468d1cf804de061) | Native Polymost | Indexed ART, palette lookups, ordered draw batching and the individual-draw fallback. [Compare the 4K readbacks](TESTING.md#native-metal-draw-counts). |
| [4 · `d7d662403`](https://github.com/ale-ehp/eduke32-metal/commit/d7d662403c4a1926c5aaadd4c142d14743ed6b80) | Polymer traversal | Clip each portal to the inherited bounds. At the [eye-plane crossing](TESTING.md#polymer-portal-control), retain the neighboring sector. |
| [5 · `da4937b5b`](https://github.com/ale-ehp/eduke32-metal/commit/da4937b5bb32788ce1a384c9f8b1f8b33465d472) | CoreAudio | Device UID selection, silent mixer clock and cleanup after partial startup. |
| [6 · `51100b153`](https://github.com/ale-ehp/eduke32-metal/commit/51100b1538222872a8e811ab0e7c5d0708c0154a) | Bridge controllers and Ion Fury diagnostics | [Compare the general fix with the Mac-specific logging change](#why-the-bridge-patch-differs-from-commit-6). |
| [7 · `8adec961d`](https://github.com/ale-ehp/eduke32-metal/commit/8adec961d35ea19cb71aa4a8747e53c44d25e217) | EDuke32 | Setup, profile persistence, renderer switching, save thumbnails, audio startup and game-specific compatibility. |
| [8 · `83f911d3e`](https://github.com/ale-ehp/eduke32-metal/commit/83f911d3ef2a6f19104c6cf680cff1a52ad76594) | VoidSW | Video settings, display layout and audio shutdown on the shared compatibility path. |
| [9 · `e5e2e4eae`](https://github.com/ale-ehp/eduke32-metal/commit/e5e2e4eaed210f65b833e61c56a102640447dfea) | Finder launcher | Archive discovery, output selection, dependency verification and repair. The launcher clears `ION_LOAD_BENCHMARK_SAVE` before `execv`. The review engines never read it. |

## Apply the patches

Download the file you want from [Metal review 1](https://github.com/ale-ehp/eduke32-metal/releases/tag/metal-review-1). With all three files and the patch release’s `SHA256SUMS` in the same directory, `shasum -c SHA256SUMS` verifies the set. In a clean EDuke32 clone that contains r10673, set `patches` to the download directory and choose one block below.

```sh
patches="/path/to/downloads"
```

**Rotating bridges only** · Keeps upstream diagnostics.

```sh
git switch -c review-bridges 0baaeaab4d4169e6842a45002298b4458aff49a0 &&
    git am "$patches/EDuke32-r10673-Bridge-controllers.patch"
```

**Polymer voxels only** · Uses desktop OpenGL.

```sh
git switch -c review-voxels 0baaeaab4d4169e6842a45002298b4458aff49a0 &&
    git am "$patches/EDuke32-r10673-Polymer-voxels.patch"
```

**Complete Mac series** · Includes both fixes and the Ion Fury diagnostic change.

```sh
git switch -c review-mac 0baaeaab4d4169e6842a45002298b4458aff49a0 &&
    git -c core.whitespace=cr-at-eol am --keep-cr "$patches/EDuke32-r10673-Metal-review.mbox"
```

The mailbox needs `--keep-cr` to preserve CRLF in `GameListSource.game.h`, `GameListSource.game.mm` and `startosx.game.mm`. Git can print `quoted CRLF detected`. I compared the Git trees after each commit. Use `git rev-parse 'HEAD^{tree}'` to check the result after `git am`. Commit IDs can differ with the committer and date.

| Applied change | Expected Git tree |
| --- | --- |
| Voxels alone | `ca8050a488264748052881d7dab57ccd172adb1d` |
| Bridges alone | `ca835ee38bc483421e11901dcbaca61efd9aca3c` |
| Complete mailbox | `fcd6d0effae4e4c20b6b229f1d7ca52a407e337a` |

### Inspect the published commits

To inspect the changes without applying mail, clone the review branch and compare against its base.

```sh
git clone --single-branch --branch review/metal-r10673 https://github.com/ale-ehp/eduke32-metal.git eduke32-review
cd eduke32-review
git log --reverse --oneline 0baaeaab4..HEAD
git diff --stat 0baaeaab4..HEAD
```

To isolate the difference between the bridge patch and commit 6, run these commands in that clone. The first five commits leave both files untouched. Restricting the comparison to them excludes the unrelated rendering and audio changes.

```sh
git fetch --no-tags origin review/bridge-logic-r10673
git diff FETCH_HEAD 51100b153 -- source/duke3d/src/game.cpp source/duke3d/src/sector.cpp
```

`sector.cpp` is byte-identical. The diff in `game.cpp` shows the marker table, the check for a map-loaded sprite and the choice of log level. Both versions discard an unpaired controller without writing its index to the sector.

## Try it on a Mac

Use Apple silicon, macOS 14 or newer and local game data. Duke Nukem 3D Shareware is enough for the platform checks. Ion Fury or Aftershock is needed for the voxel example. The ad hoc signed app has no Apple notarization. See [first launch](QUICKSTART.md#gatekeeper).

In the folder containing the extracted app, run the following commands. Replace the last path with the location of your archive. The temporary support directory keeps this run separate from your usual saves, game registrations and settings. Keep the same terminal open for the relaunch.

```sh
launcher="./EDuke32 Metal Beta.app/Contents/MacOS/EDuke32 Metal Beta"
export EDUKE32_METAL_BETA_SUPPORT="$(mktemp -d)"
echo "$EDUKE32_METAL_BETA_SUPPORT"
"$launcher" --check-dependencies
"$launcher" --setup --game-data "/path/to/DUKE3D.GRP"
```

| Check | Expected behavior |
| --- | --- |
| Read the dependency report | Version, build number, runtime ID, Metal device and eight verified runtime files |
| Start E1L1 in native Polymost, windowed | The rooftop, sky, weapon and HUD appear. Resize the window and check the view and mouse capture. |
| Cycle with **U** or use **Options → Display Setup → Video Mode** | Classic, native Polymost and Polymer show the same level. Check the first frame after each change, including the HUD and palette. |
| Select 16:9 4K UHD, quit normally and run `"$launcher" --setup` again | Setup restores the renderer and display format. The internal 3840 × 2160 target scales to the drawable. |
| Start Ion Fury directly in Polymer | In **Options → Display Setup**, toggle **Voxels**. Compare the medkit mesh (`r_voxels 1`) and sprite (`r_voxels 0`). Use the separate light probe below to test shading. |

For a repeatable comparison, see the [4K camera checks](TESTING.md#exact-return-frames) and [Ion Fury tour](TESTING.md#playable-ion-fury-tour). The tour reserves **U** to report the active mode. Run the switching test in a normal game.

## Ion Fury voxels in Polymer

The game supplies the voxel data. In r10673, Classic can draw it in software and Polymost uses [`vox2poly`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/voxmodel.cpp#L428-L528). I reused that mesher. The integration changes three parts of the path.

1. **Startup and lifetime.** [`videoProcessVoxels`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/engine.cpp#L11997-L12045) allocates buffers for loaded models and consumes pending registrations once. [Video setup](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/engine.cpp#L12171-L12184) now calls it for both hardware modes. [`voxvbofree`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/voxmodel.cpp#L416-L426) releases the normal buffer with the vertex and index buffers.
2. **Replacement and texture orientation.** [`polymer_drawsprite`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L1663-L1717) respects explicit models, slabs and automatic tile replacements. [`voxbindtexture`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/voxmodel.cpp#L1044-L1067) tracks the indexed atlas orientation because the GL Polymost shader swaps texture coordinates. Changing modes can require a new upload. An unusable voxel replacement falls through to the sprite path.
3. **Light selection.** [`polymer_drawvoxel`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L5174-L5289) applies the pivot, scale, offsets and flips before selecting lights. A separate normal buffer adds 48 bytes per quad on the first lit draw. [Geometry, light bounds and winding](RENDERING.md#ion-fury-voxel-meshes-and-light-passes)

### Desktop GL control

I tested the [voxel change](https://github.com/ale-ehp/eduke32-metal/commit/2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) adapted to r10673, using Apple OpenGL 2.1 on the same M4 Pro. The stock Polymer frame stayed unchanged when I toggled replacements. With the patch, startup built 260 meshes. The comparison changed 20,991 of 42,640 RGB samples at filter 0 and 22,377 at filter 5. Switching replacements off restored the stock frame byte for byte with filters 0 and 5.

Both desktop GL builds logged a warning during ImGui version queries and a texture warning for empty ART tile 6135 at filter 0. The Metal build handles that tile as a depth mask. A separate check on the release source found no GL error after ImGui initialization and no empty ART texture uploads in either filter run.

### Reproduce the comparison

These commands exercise the Mac build through GL4ES and ANGLE Metal. Place your local `fury.grp` and matching `fury.grpinfo` together in `/path/to/data/fury/`. From the root of the [distribution source](BUILD.md#build-the-qa-engines), run the medkit check with just the `fury/` data directory.

```sh
./build-metal.sh --qa
./scripts/fetch-angle.sh
python3 -B scripts/qa-metal-returns.py /path/to/data --voxels-only
```

In *The Washington Institute*, the test draws the same medkits with replacements on and off, faces a hydrant, then returns to the first view with replacements on. The test checks the medkit region for a visible difference and requires an exact match of the entire first and last 4K frames. [Measured results](TESTING.md#polymer-voxel-check)

To isolate the light response while keeping the 3D models enabled, use the [controlled light test](TESTING.md#controlled-light-on-voxel-models). It uses the same Ion Fury files. The temporary probe adds one light at the medkit camera and suppresses its effect on voxel geometry in the second view.

## Provenance

The original distribution import [`4ada89a`](https://github.com/ale-ehp/eduke32-metal/commit/4ada89a6a78229117d00a3f01c6d6d3d698cf7a2) combined the upstream snapshot with port changes. I reconstructed the review series on the original Git history. The upstream `source/` tree is `5ba3ede6300c96a1875fbdd2d00108498b2f1219`. It matches the source files in the [r10673 synthesis archive](https://dukeworld.duke4.net/eduke32/synthesis/20261126-10673-0baaeaab4/eduke32_src_20261126-10673-0baaeaab4.tar.xz), SHA-256 `50d6c4bb0aceb35e29ee7c4776028a09d3c24a4f29f6bfbc2b514ebdebc61fb2`. The archive adds `EDUKE32_REVISION.mak` and omits Windows debug libraries.

The [modification index](MODIFICATION-NOTICES.tsv) covers edited upstream files in the distribution tree. It excludes new translation units and vendor archives. [Existing license terms and attribution](LICENSES.md) apply throughout.
