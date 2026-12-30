# EDuke32 Metal

[![macOS build and tests](https://github.com/ale-ehp/eduke32-metal/actions/workflows/macos.yml/badge.svg?branch=main)](https://github.com/ale-ehp/eduke32-metal/actions/workflows/macos.yml)
[![Apple silicon · macOS 14+](https://img.shields.io/badge/Apple_silicon-macOS_14%2B-343a40)](docs/QUICKSTART.md)

I added a native Metal backend to [EDuke32](https://www.eduke32.com/)’s **Polymost** renderer on Apple silicon. **Polymer** keeps its OpenGL materials, shadow maps and light passes [through GL4ES and ANGLE](#why-polymer-uses-angle). VoidSW uses that compatibility path for both hardware renderers.

**[Download 0.1.22 Beta for Mac](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/EDuke32-Metal-0.1.22-beta-macOS-app.zip)** · [Source](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/EDuke32-Metal-0.1.22-beta-source.tar.gz) · [SHA-256](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/SHA256SUMS) · [Release notes](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.22-beta) · [All builds and patches](docs/RELEASES.md)

[Changes from EDuke32 r10673](docs/UPSTREAM-PROPOSAL.md) · [Polymer voxels only](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) · [Native Polymost vs ANGLE](#polymost-throughput-at-4k) · [Algorithms](#algorithms-and-technical-notes)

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

## Polymost throughput at 4K

I timed both paths in the same 0.1.21 executable on an M4 Pro. Each entry is the median of six five-second runs after warmup. The benchmark counts completed frames at 3840 × 2160 with presentation disabled.

| Scene | Native Metal | GL4ES → ANGLE → Metal |
| --- | ---: | ---: |
| Duke Nukem 3D Shareware, E1L1 | 1,684.68 FPS | 1,033.76 FPS |
| Aftershock, `10_town_1` spawn | 485.65 FPS | 225.76 FPS |
| Aftershock, saved game A | 330.49 FPS | 90.19 FPS |

Native Polymost reads palette indices and batches adjacent draws. The compatibility path uses expanded textures and the GL command stream. The figures include CPU work and GPU completion. They measure offscreen throughput, so they cannot predict display cadence or isolate the cost of ANGLE. [Method, ranges and raw samples](docs/TESTING.md#native-polymost-and-angle) · [Run the comparison](docs/BUILD.md#compare-the-two-polymost-paths)

## Algorithms and technical notes

**[Why ANGLE](#why-polymer-uses-angle)** · **[Rendering on Apple silicon](docs/RENDERING.md)** · **[arm64 build](docs/BUILD.md#what-the-compiler-builds)** · **[SIMD disassembly](docs/BUILD.md#inspect-the-simd-transform)** · **[4K tests and measurements](docs/TESTING.md#native-metal-draw-counts)**

| Algorithm | Implementation and source in 0.1.21 |
| --- | --- |
| [Classic texture sampling](docs/RENDERING.md#classic-translucent-columns) | For a texture of height `H` and an unsigned 32-bit coordinate `v`, [`tvlineasm1`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/a-c.cpp#L466-L501) selects `row = floor(v × H / 2³²)`. On arm64, Clang emitted `umull` followed by `lsr #32`. |
| [BUILD sector visibility](docs/RENDERING.md#polymost-visibility) | EDuke32’s [`polymost_scansector`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost.cpp#L6739-L6893) groups connected wall segments into *bunches*. Polymost compares their overlapping screen intervals and clips the visible strips before submitting polygons. |
| [Clip coordinates](docs/RENDERING.md#vertex-data-and-draw-submission) | In [`submitGeometry`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L1395-L1462) I transform vertices on the CPU using arm64 SIMD. Before perspective division, `zMetal = (zGL + w) / 2` maps OpenGL depth from `[−w, w]` to Metal’s `[0, w]`. |
| [Indexed ART filtering](docs/RENDERING.md#indexed-art-and-texture-filtering) | [`shadeRoom`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L316-L344) discards the fragment if the nearest ART texel is 255. For bilinear filtering, [`filteredArt`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L290-L314) excludes transparent neighbors. At offset `(¼, ¼)`, masking the third texel changes the weights from `(9, 3, 3, 1) / 16` to `(9, 3, 0, 1) / 13`. |
| [Polymer portals](#polymer-visibility-at-a-sector-boundary) | [`polymer_visibleportals`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L2108-L2206) intersects each projected opening with the current sector’s visible rectangle. A neighbor goes back on the queue only when its rectangle grows. |
| [Voxel lighting](#ion-fury-voxels-in-polymer) | [`polymer_modellights`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L5111-L5142) tests the squared distance between the light and mesh center against `(lightRange + modelRadius)²`. The material shader evaluates the selected lights. |

### Why Polymer uses ANGLE

[Apple deprecated OpenGL in macOS 10.14](https://developer.apple.com/library/archive/documentation/GraphicsImaging/Conceptual/OpenGL-MacProgGuide/index.html). In Polymost I can intercept [clipped polygon fans](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost.cpp#L3595-L3637) and submit their triangles directly to Metal. Polymer [assembles GLSL programs](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L6507-L6567) from material and light flags and [renders shadow maps](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L7130-L7190) into separate framebuffers. A native backend would need Metal equivalents for those shader variants and render passes.

I chose [ANGLE](https://chromium.googlesource.com/angle/angle/+/main/README.md) to keep Polymer’s material and shadow code in EDuke32. ANGLE exposes OpenGL ES 3, which lacks the [matrix stack](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/metal-deps/gl4es-src/src/gl/matrix.c#L177-L215) and [`glVertexPointer`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/metal-deps/gl4es-src/src/gl/gl4es.c#L74-L115) interface Polymer uses. GL4ES supplies those entry points and [converts desktop GLSL to GLSL ES](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/metal-deps/gl4es-src/src/gl/shader.c#L147-L184). ANGLE then translates the shaders to Metal Shading Language (MSL) and encodes Metal commands.

This path adds CPU work for GL state tracking. Shader translation happens when Polymer compiles a new variant. [The program cache](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L2829-L2833) lets later draws reuse it.

[Trace a voxel draw through both libraries](docs/RENDERING.md#from-a-voxel-draw-to-metal) · [Identify the active renderer in the log](docs/RENDERING.md#identifying-the-active-renderer)

### Apple GPU memory and synchronization

In native Polymost, I rotate through [three sets of shared buffers](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L775-L837). Each vertex takes 32 bytes and each batched material takes 64. Before writing to a slot, the CPU checks whether the GPU has finished reading it. On my M4 Pro, [depth stays in tile memory](docs/RENDERING.md#apple-gpu-memory-and-synchronization) for the duration of a render pass. The compositor only needs the color image.

### From BUILD sectors to Metal draws

For a single rooftop view in *Hollywood Holocaust*, Polymost produced 186 draw records. I [scan the list once](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L968-L1056) and merge only contiguous vertex ranges with matching depth, blending, culling, mirror, color write and viewport state. This takes `O(D)` for `D` records and keeps transparent surfaces in order. A material index on each vertex lets the fragment shader select a different tile and palette inside the same draw.

| Fixed view at 3840 × 2160 | Triangles | Metal draws without batching | With batching |
| --- | ---: | ---: | ---: |
| Duke Nukem 3D Shareware · E1L1 | 346 | 186 | 4 |
| Ion Fury: Aftershock · Not From These Parts | 302,075 | 2,301 | 510 |

I counted scene draws in native Polymost on an M4 Pro, excluding the final fullscreen triangle. With batching on and off, the 4K images matched for three views of each map at `r_texfilter 0` and `5`. This offscreen test measures draw calls only.

[Batching and fallback path](docs/RENDERING.md#batching-without-reordering) · [Reproduce the measurements](docs/TESTING.md#native-metal-draw-counts) · [Camera coordinates and hashes](docs/measurements/polymost-0.1.21.csv)

### Polymer visibility at a sector boundary

In *The Washington Institute*, the street disappeared when the eye sat exactly on wall 6111. The projected opening collapsed to a line. I [check whether the eye lies on the wall segment](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L2087-L2106) and evaluate both sectors’ slopes at the camera position. BUILD z increases downward. The eye must lie between the lower ceiling and the higher floor.

```text
max(ceilingA, ceilingB) < eyeZ < min(floorA, floorB)
                −294272 < −649 < 9204
```

The adjacent sector then inherits the current [visibility bounds](docs/RENDERING.md#projecting-a-sector-opening). At that position Polymer kept 386 candidate sectors. [Bypassing the test](docs/TESTING.md#polymer-portal-control) left just one and reproduced the missing street.

### Ion Fury voxels in Polymer

[Review the seven files](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) · [Download the standalone patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Polymer-voxels.patch) · [Desktop OpenGL control](docs/UPSTREAM-PROPOSAL.md#desktop-gl-control)

The voxel artwork ships with *Ion Fury* and *Aftershock*. EDuke32’s [`vox2poly`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/voxmodel.cpp#L428-L528) already merged exposed voxel faces into textured quads for Polymost. I connected that mesh loader to Polymer startup and added the draw path for sprite transforms, palettes, transparency and dynamic lights.

When Polymer selects the first light for a mesh, I [compute one normal per clockwise quad](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L5144-L5173) with `normalize((p₃ − p₀) × (p₁ − p₀))`. I store it at all four corners in a [separate buffer](docs/RENDERING.md#ion-fury-voxel-meshes-and-light-passes). That adds 48 bytes per quad and keeps Polymost’s vertex layout unchanged.

Start directly in **Polymer (ANGLE Metal)**. In *The Washington Institute*, walk around a medkit and toggle **Options → Display Setup → Voxels**. The box switches between the original sprite and the voxel mesh. The [medkit test](docs/TESTING.md#polymer-voxel-check) checks the geometry change. I used a [controlled point light](docs/TESTING.md#controlled-light-on-voxel-models) to measure the lighting contribution separately.

#### Voxel and sprite comparison

Each view switches between **VOXEL** (`usevoxels = 1`) and **SPRITE** (`usevoxels = 0`) every three seconds.

<p align="center">
  <picture>
    <source media="(max-width: 395px)" srcset="docs/images/ion-fury/medkit-159.webp">
    <source media="(max-width: 500px)" srcset="docs/images/ion-fury/medkit-208.webp">
    <source media="(max-width: 1100px)" srcset="docs/images/ion-fury/medkit-320.webp">
    <img width="49%" src="docs/images/ion-fury/medkit-411.webp" alt="A white medical case and two upright magazines in a pink-lit room, alternating between voxels and sprites.">
  </picture>
  <picture>
    <source media="(max-width: 395px)" srcset="docs/images/ion-fury/hydrant-159.webp">
    <source media="(max-width: 500px)" srcset="docs/images/ion-fury/hydrant-208.webp">
    <source media="(max-width: 1100px)" srcset="docs/images/ion-fury/hydrant-320.webp">
    <img width="49%" src="docs/images/ion-fury/hydrant-411.webp" alt="A green fire hydrant on a city street between two parked cars, alternating between voxels and sprites.">
  </picture>
  <br>
  <picture>
    <source media="(max-width: 395px)" srcset="docs/images/ion-fury/arcade-159.webp">
    <source media="(max-width: 500px)" srcset="docs/images/ion-fury/arcade-208.webp">
    <source media="(max-width: 1100px)" srcset="docs/images/ion-fury/arcade-320.webp">
    <img width="49%" src="docs/images/ion-fury/arcade-411.webp" alt="A red can in front of the neon sign at Flynn’s Arcade, alternating between voxels and sprites.">
  </picture>
  <picture>
    <source media="(max-width: 395px)" srcset="docs/images/ion-fury/diner-159.webp">
    <source media="(max-width: 500px)" srcset="docs/images/ion-fury/diner-208.webp">
    <source media="(max-width: 1100px)" srcset="docs/images/ion-fury/diner-320.webp">
    <img width="49%" src="docs/images/ion-fury/diner-411.webp" alt="A hamburger and an open carton of noodles on a diner counter, alternating between voxels and sprites.">
  </picture>
  <br>
  <picture>
    <source media="(max-width: 395px)" srcset="docs/images/ion-fury/first-aid-159.webp">
    <source media="(max-width: 500px)" srcset="docs/images/ion-fury/first-aid-208.webp">
    <source media="(max-width: 1100px)" srcset="docs/images/ion-fury/first-aid-320.webp">
    <img width="49%" src="docs/images/ion-fury/first-aid-411.webp" alt="Two olive green first aid bags against a concrete wall, alternating between voxels and sprites.">
  </picture>
  <picture>
    <source media="(max-width: 395px)" srcset="docs/images/ion-fury/armor-shard-159.webp">
    <source media="(max-width: 500px)" srcset="docs/images/ion-fury/armor-shard-208.webp">
    <source media="(max-width: 1100px)" srcset="docs/images/ion-fury/armor-shard-320.webp">
    <img width="49%" src="docs/images/ion-fury/armor-shard-411.webp" alt="A blue-edged armor shard beside a large pink drink cup, alternating between voxels and sprites.">
  </picture>
</p>

<details>
<summary>Frame rates for all six views</summary>

| Scene | Map | Voxels (FPS) | Sprites (FPS) |
| --- | --- | ---: | ---: |
| Medkit and SMG magazines | Cultural Divide | 1,520 | 1,554 |
| Fire hydrant | The Washington Institute | 125 | 127 |
| Soda can | The All-Seeing Eye | 573 | 595 |
| Burger and noodles | D.C. Meltdown | 366 | 374 |
| First aid bags | The Washington Institute | 1,564 | 1,601 |
| Armor shard and cup | The All-Seeing Eye | 1,503 | 1,540 |

I captured each pair in *Ion Fury* with Polymer on an M4 Pro using 0.1.21. I fixed the camera, paused the simulation and changed only `usevoxels`. The FPS labels show five-second offscreen averages at 3840 × 2160 with VSync and the frame cap disabled. [Frame counts and camera coordinates](docs/measurements/ion-fury-polymer-0.1.21.csv)

</details>

## Build and verify

[`build-metal.sh`](build-metal.sh) builds `eduke32` and `voidsw` with `METAL_BACKEND=1`. On arm64, [`GNUmakefile`](GNUmakefile#L321-L343) selects the C++ Classic rasterizer and compiles the Metal backend as Objective-C++. Native Polymost [compiles its shaders](source/build/src/polymost_metal.mm#L603-L632) for the selected GPU at runtime.

Use an arm64 Mac, the Xcode Command Line Tools, GNU make, CMake, pkg-config and Python 3. Keep spaces out of the checkout path. Packaging verifies the SHA-256 digest of a pinned Electron archive and extracts ANGLE’s `libEGL` and `libGLESv2`.

```sh
shasum -c vendor/source-sha256.txt
python3 -B scripts/test-metal-qa.py
./build-metal.sh
python3 -B scripts/test-metal-audio.py
python3 -B scripts/test-rotating-bridge.py
./package-metal-beta.sh
./package-transfer.sh --public "dist/EDuke32 Metal Beta.app" dist/app.zip
python3 -B scripts/check-metal-package.py dist/app.zip --runtime
```

I keep the camera, frame capture and benchmark code behind `EDUKE32_METAL_QA`. [`./build-metal.sh --qa`](docs/BUILD.md#build-the-qa-engines) writes `eduke32-qa` and `voidsw-qa`. GitHub Actions checks that their build leaves the two app executables unchanged and verifies a fresh ZIP extraction. Gameplay, renderer comparisons and the final Metal device check run separately on a physical Mac using local game data.

- [Build instructions and dependency versions](docs/BUILD.md)
- [My playthroughs, repeatable checks and limitations](docs/TESTING.md)
- [Report a bug](https://github.com/ale-ehp/eduke32-metal/issues/new?template=bug.yml) · [Contribute a patch](CONTRIBUTING.md)

## Upstream and licensing

This independent port is based on [EDuke32](https://voidpoint.io/terminx/eduke32) **r10673-0baaeaab4**. This community beta is distributed free of charge. The upstream GPL and BUILD terms and individual component notices apply. See [licenses and attribution](docs/LICENSES.md) and the [review guide](docs/UPSTREAM-PROPOSAL.md) for the original base, individual commits and tests.
