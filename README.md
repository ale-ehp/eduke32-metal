# EDuke32 Metal

[![macOS build and tests](https://github.com/ale-ehp/eduke32-metal/actions/workflows/macos.yml/badge.svg?branch=main)](https://github.com/ale-ehp/eduke32-metal/actions/workflows/macos.yml)
[![Apple silicon · macOS 14+](https://img.shields.io/badge/Apple_silicon-macOS_14%2B-343a40)](docs/QUICKSTART.md)

I added a native Metal path to [EDuke32](https://www.eduke32.com/)’s **Polymost** renderer on Apple silicon. BUILD computes visibility on the CPU. I use [arm64 SIMD](docs/BUILD.md#inspect-the-simd-transform) to transform the visible geometry, then Metal rasterizes the triangles and resolves palette colors in a fragment shader.

**Polymer** keeps its OpenGL materials, lights and shadow passes. GL4ES translates the calls to OpenGL ES and ANGLE executes them on Metal. The included **VoidSW** engine uses this path for both hardware renderers.

**[Download 0.1.21 Beta for Mac](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.21-beta/EDuke32-Metal-0.1.21-beta-macOS-app.zip)** · [Release notes, source and checksums](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.21-beta) · [Setup guide](docs/QUICKSTART.md) · [Maintainer review guide](docs/UPSTREAM-PROPOSAL.md)

## From BUILD sectors to Metal draws

On the roof in *Hollywood Holocaust*, Polymost produced 186 draw records for one view. I kept the order of those records and merged only adjacent ranges with compatible depth, blending, culling, stencil and viewport state. A material index on each vertex lets the fragment shader select a different tile and palette inside the same draw.

| Fixed view at 3840 × 2160 | Triangles | Metal draws without batching | With batching |
| --- | ---: | ---: | ---: |
| Duke Nukem 3D Shareware · E1L1 | 346 | 186 | 4 |
| Ion Fury: Aftershock · Not From These Parts | 302,075 | 2,301 | 510 |

I counted scene draws in native Polymost on an M4 Pro, excluding the final fullscreen triangle. With batching on and off, the 4K images matched for three views of each map at `r_texfilter 0` and `5`. This offscreen test measures draw calls only.

[Frame walkthrough, memory layout and algorithms](docs/RENDERING.md) · [Reproduce the measurements](docs/TESTING.md#native-metal-draw-counts) · [Camera coordinates and hashes](docs/measurements/polymost-0.1.21.csv)

## Polymer visibility at a sector boundary

In *The Washington Institute*, the street disappeared when the eye sat exactly on wall 6111. The projected opening collapsed to a line. I added a [segment and height test in BUILD coordinates](docs/RENDERING.md#projecting-a-sector-opening). At that position Polymer kept 386 candidate sectors. [Bypassing the test](docs/TESTING.md#polymer-portal-control) left just one and reproduced the missing street.

## New in 0.1.21 · Ion Fury voxels in Polymer

The voxel artwork ships with *Ion Fury* and *Aftershock*. EDuke32 already converted it to triangle meshes for Polymost. I connected that mesh loader to Polymer startup and added the draw path for sprite transforms, palettes, transparency and dynamic lights. Polymer computes flat normals when a light first reaches a mesh and caches them in a separate vertex buffer.

Start directly in **Polymer (ANGLE Metal)**. In *The Washington Institute*, walk around a medkit and toggle **Options → Display Setup → Voxels**. The box switches between the original sprite and the voxel mesh. The [medkit test](docs/TESTING.md#polymer-voxel-check) checks the geometry change. I used a [controlled point light](docs/TESTING.md#controlled-light-on-voxel-models) to measure the lighting contribution separately.

![An illuminated cinema marquee on the left and a burning dumpster farther down the street.](docs/images/duke3d-hollywood-holocaust-polymer.jpg)

*The street outside the cinema in Hollywood Holocaust (Duke Nukem 3D, E1L1), rendered with Polymer via GL4ES and ANGLE Metal.*

## Run the app

1. On an **Apple silicon Mac with macOS 14 or later**, extract the ZIP in Finder. Open **EDuke32 Metal Beta.app**. The app is ad hoc signed and has no Apple notarization. See the [Gatekeeper instructions](docs/QUICKSTART.md#gatekeeper) if macOS blocks launch.
2. Select your game folder or archive. Use `DUKE3D.GRP` for Duke Nukem 3D, `fury.grp` for Ion Fury or Aftershock, or `SW.GRP` for Shadow Warrior. Keep any matching `.grpinfo` file beside its archive. **Game data is sold or distributed separately.**
3. Choose a renderer in **Setup** and click **Start**. Hold **⌥ Option** while opening the app to change games, choose audio output or check dependencies.

The ZIP includes an offline guide and the runtime libraries. Each game keeps its own settings and saves under `~/Library/Application Support/EDuke32 Metal Beta/Profiles`.

| Renderer | Best use |
| --- | --- |
| **Classic (8-bit)** | Original indexed software rendering and palette reference |
| **Polymost (Native Metal / MSL)** | Original ART, sprites, voxels and the EDuke32 game interface |
| **Polymer (ANGLE Metal)** | Dynamic lighting, voxel replacements and 3D models |
| **Polymost ANGLE (Mods)** | Replacement textures and MD2 or MD3 models |

In EDuke32, **U** cycles Classic, native Polymost and Polymer if unbound. Select Polymost ANGLE from the video menu. VoidSW uses the compatibility path for both hardware renderers. [Video modes, mods and troubleshooting](docs/QUICKSTART.md)

## Build and verify

Use an arm64 Mac, the Xcode Command Line Tools, GNU make, CMake, pkg-config and Python 3. Keep spaces out of the checkout path. The build compiles two engines with separate object directories. Packaging verifies the SHA-256 digest of a pinned Electron archive and extracts ANGLE’s `libEGL` and `libGLESv2`.

```sh
shasum -c vendor/source-sha256.txt
python3 -B scripts/test-metal-qa.py
./build-metal.sh
python3 -B scripts/test-metal-audio.py
./package-metal-beta.sh
./package-transfer.sh --public "dist/EDuke32 Metal Beta.app" dist/app.zip
python3 -B scripts/check-metal-package.py dist/app.zip --runtime
```

GitHub Actions builds both engines, exercises audio recovery and verifies a fresh ZIP extraction. Gameplay, renderer comparisons and the final Metal device check run separately on a physical Mac using local game data.

- [Build instructions and dependency versions](docs/BUILD.md)
- [My playthroughs, repeatable checks and limitations](docs/TESTING.md)
- [Report a bug](https://github.com/ale-ehp/eduke32-metal/issues/new?template=bug.yml) · [Contribute a patch](CONTRIBUTING.md)

## Upstream and licensing

This independent port is based on [EDuke32](https://voidpoint.io/terminx/eduke32) **r10673-0baaeaab4**. This community beta is distributed free of charge. The upstream GPL and BUILD terms and individual component notices apply. See [licenses and attribution](docs/LICENSES.md) and the [review guide](docs/UPSTREAM-PROPOSAL.md) for the source layout and proposed patch boundaries.
