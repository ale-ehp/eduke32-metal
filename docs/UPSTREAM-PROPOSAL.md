# Changes from EDuke32 r10673

I traced two problems on the Mac back to EDuke32 r10673. Starting directly in Polymer leaves Ion Fury’s medkits flat. A rotating bridge with a missing pivot can later operate on an unrelated sprite. I separated those changes so each can be tested without building the Mac port.

Both standalone patches start at [Voidpoint’s r10673, `0baaeaab4`](https://voidpoint.io/terminx/eduke32/-/commit/0baaeaab4d4169e6842a45002298b4458aff49a0). That exact commit is also the parent of the first patch in the [nine-commit series](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...e5e2e4eaed210f65b833e61c56a102640447dfea). The distribution history stays on `main`.

[Mac app, source and checksums](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.22-beta) · [Try it on a Mac](#try-it-on-a-mac) · [Patch downloads](https://github.com/ale-ehp/eduke32-metal/releases/tag/metal-review-1) · [Frame walkthrough](RENDERING.md)

## Two independent changes

| Patch against r10673 | Scope | Control |
| --- | --- | --- |
| [Polymer voxels](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) · [patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Polymer-voxels.patch) | Six files in `source/build` and VoidSW’s `jsector.cpp`. Reuse EDuke32’s mesher, preserve texture orientation and bind face normals for Polymer’s light passes. | [Start on desktop GL](#desktop-gl-control) and disable replacements. The frame should return to the original sprite image. |
| [Rotating bridges](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...5bcc48b5c54b2670b84e1c1517d6191d78668f93) · [patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Bridge-controllers.patch) | Two game files. Wait for the pivot before registering a bridge controller. Check the sprite type, status and sector before toggling it. | [Exercise a recycled slot](TESTING.md#rotating-bridge-controllers) and a valid controller. |

I compiled EDuke32 and VoidSW with `METAL_BACKEND=0` for each patch. For voxels I compared rendered frames on Apple OpenGL 2.1. For the bridge I tested the game logic in memory, without loading a map or opening a window. The dated comments record which upstream files I changed.

The bridge failure spans two functions. `A_Spawn` wrote the controller index to `sector.hitag` before finding its pivot. The game could discard that controller and reuse its slot. By the time `G_OperateSectors` ran, a check for a live sprite could pass for the wrong actor. I tested both ends by [putting each original file back separately](TESTING.md#rotating-bridge-controllers).

The [standalone bridge fix](https://github.com/ale-ehp/eduke32-metal/tree/review/bridge-logic-r10673) keeps the original map diagnostics. In [commit 6 of the series](https://github.com/ale-ehp/eduke32-metal/commit/51100b1538222872a8e811ab0e7c5d0708c0154a) I also changed the log level for seven unpaired Ion Fury rotators. The map fingerprint, sprite index, position and tag must all match. Edited maps still report the error. I also checked [saves and demo playback from 0.1.20](TESTING.md#saves-and-demos-from-0120).

## Review series

The [`review/metal-r10673` branch](https://github.com/ale-ehp/eduke32-metal/tree/review/metal-r10673) includes both changes. I put the Finder launcher last so the engine changes can be reviewed separately. The launcher clears the legacy `ION_LOAD_BENCHMARK_SAVE` variable before `execv`. The review engines never read it.

To build the Mac app or reproduce the camera tests, use the [0.1.22 distribution source](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/EDuke32-Metal-0.1.22-beta-source.tar.gz). It includes the dependency sources, manifest generator, packaging scripts and [optional QA engines](BUILD.md#build-the-qa-engines). The review branch omits those tools and the engine benchmark. Supply game data separately.

| Commit | Scope | What to inspect |
| --- | --- | --- |
| [1 · `2018c3a80`](https://github.com/ale-ehp/eduke32-metal/commit/2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) | Polymer voxels | Mesh lifetime, model precedence, pivot, winding and per-light normals. |
| [2 · `3fae4be2a`](https://github.com/ale-ehp/eduke32-metal/commit/3fae4be2a23c2328f19a4c0e833779888d5ab267) | SDL and EGL | SDL owns the window. Native presentation moves ANGLE to a 1 × 1 pbuffer. The next commit enables both Objective-C++ objects together. |
| [3 · `58d0b57d3`](https://github.com/ale-ehp/eduke32-metal/commit/58d0b57d36e8d628d1d844c64468d1cf804de061) | Native Polymost | Indexed ART, palette lookups, ordered draw batching and the individual-draw fallback. [Compare the 4K readbacks](TESTING.md#native-metal-draw-counts). |
| [4 · `d7d662403`](https://github.com/ale-ehp/eduke32-metal/commit/d7d662403c4a1926c5aaadd4c142d14743ed6b80) | Polymer traversal | Clip each portal to the inherited bounds. At the [eye-plane crossing](TESTING.md#polymer-portal-control), retain the neighboring sector. |
| [5 · `da4937b5b`](https://github.com/ale-ehp/eduke32-metal/commit/da4937b5bb32788ce1a384c9f8b1f8b33465d472) | CoreAudio | Device UID selection, silent mixer clock and cleanup after partial startup. |
| [6 · `51100b153`](https://github.com/ale-ehp/eduke32-metal/commit/51100b1538222872a8e811ab0e7c5d0708c0154a) | Bridge controllers | Gameplay fix. The standalone patch above isolates the controller checks. This commit also classifies the seven known unpaired markers. |
| [7 · `8adec961d`](https://github.com/ale-ehp/eduke32-metal/commit/8adec961d35ea19cb71aa4a8747e53c44d25e217) | EDuke32 | Setup, profile persistence, renderer switching, save thumbnails, audio startup and game-specific compatibility. |
| [8 · `83f911d3e`](https://github.com/ale-ehp/eduke32-metal/commit/83f911d3ef2a6f19104c6cf680cff1a52ad76594) | VoidSW | Video settings, display layout and audio shutdown on the shared compatibility path. |
| [9 · `e5e2e4eae`](https://github.com/ale-ehp/eduke32-metal/commit/e5e2e4eaed210f65b833e61c56a102640447dfea) | Finder launcher | Downstream app code for archive discovery, output selection, dependency verification and repair. |

## Apply the patches

Download the files from [Metal review 1](https://github.com/ale-ehp/eduke32-metal/releases/tag/metal-review-1). In a clean EDuke32 clone with the original commit available, choose **one** of the commands below for each fresh branch. Set `patches` to the download directory. To verify all three files, run `shasum -c SHA256SUMS` in that directory.

```sh
patches="/path/to/downloads"
git switch -c review-local 0baaeaab4d4169e6842a45002298b4458aff49a0

# Choose one
git am "$patches/EDuke32-r10673-Polymer-voxels.patch"
# git am "$patches/EDuke32-r10673-Bridge-controllers.patch"
# git -c core.whitespace=cr-at-eol am --keep-cr "$patches/EDuke32-r10673-Metal-review.mbox"
```

The mailbox already contains both fixes. Use `--keep-cr` to preserve CRLF in `GameListSource.game.h`, `GameListSource.game.mm` and `startosx.game.mm`. Git can print `quoted CRLF detected`. I applied the mailbox to a clean worktree and compared the Git trees after each commit. After `git am`, check `git rev-parse 'HEAD^{tree}'`. Commit IDs can differ with the committer and date.

| Applied change | Expected Git tree |
| --- | --- |
| Voxels alone | `ca8050a488264748052881d7dab57ccd172adb1d` |
| Bridges alone | `ca835ee38bc483421e11901dcbaca61efd9aca3c` |
| Complete mailbox | `fcd6d0effae4e4c20b6b229f1d7ca52a407e337a` |

To inspect the changes without applying mail, clone the review branch and compare against its base.

```sh
git clone --single-branch --branch review/metal-r10673 https://github.com/ale-ehp/eduke32-metal.git eduke32-review
cd eduke32-review
git log --reverse --oneline 0baaeaab4..HEAD
git diff --stat 0baaeaab4..HEAD
```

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
