# EDuke32 Metal

Sorting overlapping sprites by texture can change the image. On Apple silicon I let the Metal shader select textures so Polymost can batch draws in EDuke32’s original order.

<p align="center">
  <img src="docs/images/aftershock-batching.webp" width="640" alt="The church tower, brick wall and flooded street in the opening view of Not From These Parts.">
  <br>
  <em>Ion Fury: Aftershock · Not From These Parts · native Polymost · M4 Pro<br>0.1.22 QA · one 3840 × 2160 offscreen frame · BGRA8 comparison</em>
</p>

<table align="center">
  <thead>
    <tr><th>Individual draws</th><th>Batched draws</th><th>Pixels changed</th></tr>
  </thead>
  <tbody>
    <tr><td align="center"><strong>2,301</strong></td><td align="center"><strong>510</strong></td><td align="center"><strong>0</strong></td></tr>
  </tbody>
</table>

<p align="center">
  <a href="https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/EDuke32-Metal-0.1.25-beta-macOS-app.zip"><img src="docs/images/download-mac.svg" width="214" height="42" alt="Download the Mac app as a ZIP"></a>
  <br>
  0.1.25 Beta · Apple silicon · macOS 14 or later
</p>

## Run the app

I tested [0.1.25 on a Mac mini (M4 Pro)](docs/TESTING.md#build-26). My [MacBook Air (M3) test](docs/TESTING.md#macbook-air-m3) used 0.1.22 and *Ion Fury* at 1920 × 1080 in native Polymost and Polymer.

Unzip the app, open **EDuke32 Metal Beta.app** and select your game folder. Use **Polymost** for native Metal, **Polymer** for dynamic lights or **Polymost ANGLE (Mods)** for replacement textures and models. VoidSW uses ANGLE for both hardware modes.

Supply your own game files. The app is ad hoc signed and has no Apple notarization. [First launch](docs/QUICKSTART.md) · [Seven patches in 0.1.25](docs/RELEASES.md#seven-patches-in-0125) · [Voxels and bridges for r10673](docs/UPSTREAM-PROPOSAL.md)

## Ion Fury voxels in Polymer

In [EDuke32 r10673](docs/UPSTREAM-PROPOSAL.md#desktop-gl-control), the medkit stayed a flat sprite when I enabled voxels in Polymer. *Ion Fury* supplies the models. I reused EDuke32’s [`vox2poly`](docs/RENDERING.md#ion-fury-voxel-meshes-and-light-passes) to merge exposed faces into textured quads at startup. Polymer draws the mesh using the sprite’s pivot, scale and orientation.

Polymost and Polymer read indexed textures along different axes. In 0.1.24 I changed the upload path to match the texture layout to the active renderer. The [resource test](docs/TESTING.md#voxel-resources) checks both layouts and uses a driver stub to force immediate reuse of a deleted texture name.

Start in **Polymer (ANGLE Metal)**. Walk around a medkit and toggle **Options → Display Setup → Voxels**.

<a name="voxel-and-sprite-comparison"></a>

Each view alternates between **VOXEL** and **SPRITE** every three seconds. I held the camera still and changed only the voxel setting. The FPS labels show five-second offscreen averages at 3840 × 2160 on an M4 Pro with 0.1.21.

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
<summary>Frame rates and maps for all six views</summary>

| Scene | Map | Voxels (FPS) | Sprites (FPS) |
| --- | --- | ---: | ---: |
| Medkit and SMG magazines | Cultural Divide | 1,520 | 1,554 |
| Fire hydrant | The Washington Institute | 125 | 127 |
| Soda can | The All-Seeing Eye | 573 | 595 |
| Burger and noodles | D.C. Meltdown | 366 | 374 |
| First aid bags | The Washington Institute | 1,564 | 1,601 |
| Armor shard and cup | The All-Seeing Eye | 1,503 | 1,540 |

I paused the simulation and disabled VSync and the frame cap. These rates apply to the pictured views. [Frame counts and camera coordinates](docs/measurements/ion-fury-polymer-0.1.21.csv)

</details>

### How I checked the lighting

In *The Washington Institute*, no dynamic light reached the medkits at my test position. The [shape comparison](docs/TESTING.md#polymer-voxel-check) would have passed even if lighting were broken.

Polymer needs a normal for each face. I compute it on the first lit draw and cache it separately to preserve Polymost’s vertex layout.

I [added a point light](docs/TESTING.md#controlled-light-on-voxel-models) and kept the meshes fixed. At 4K on the M4 Pro (0.1.22 QA, `r_texfilter 0`), disabling only the voxel light pass changed **16,024 of 42,640 RGB samples** around the medkits. Restoring it reproduced the entire frame byte for byte.

[Review the voxel patch for r10673](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) · [Reproduce the comparison](docs/UPSTREAM-PROPOSAL.md#reproduce-the-comparison)

## Algorithms and technical notes

<a name="from-build-sectors-to-metal-draws"></a>

### Why I kept sprite order

I tried sorting by tile within groups of sprites that shared blend and depth state. In the opening 4K view of *Not From These Parts* on the M4 Pro, the draw count stayed the same and **7,664 pixels** changed. At a different angle the sort moved 617 draw records and changed no pixels.

I put a material index in each vertex. The [Metal shader](docs/RENDERING.md#batching-without-reordering) can then switch textures within one draw. I merge only adjacent ranges with matching state.

The batched frame kept the same triangles and matched the original byte for byte. [Compare all three views](docs/TESTING.md#sprite-draw-order)

<a name="polymer-visibility-at-a-sector-boundary"></a>

### A street vanished between two matching frames

In Ion Fury’s *The Washington Institute*, the camera returned to the starting image exactly. The street still vanished on the way across wall 6111.

With the eye on the wall, the projected opening collapsed to a line. My Polymer visibility pass skipped the next sector. I now [test the eye against the open segment](docs/RENDERING.md#projecting-a-sector-opening) before projection. From inside the opening the neighbor inherits the current screen bounds.

[Bypassing that test](docs/TESTING.md#polymer-portal-control) on the M4 Pro cut the candidate list from **386 sectors to 1** at the crossing. One map unit to either side, the two 4K runs still matched.

### A valid sprite can be the wrong controller

In EDuke32 r10673 a bridge stored its controller’s sprite index before finding its pivot. If setup failed, another actor could take that slot. Checking whether the sprite was alive would let the bridge operate on that actor.

I [delayed registration](docs/UPSTREAM-PROPOSAL.md#why-the-bridge-patch-differs-from-commit-6) until the pivot lookup succeeded. On activation I also check the sprite’s sector and identity.

In an [in-memory test](docs/TESTING.md#rotating-bridge-controllers), restoring the original `game.cpp` reproduced the stale index. Restoring `sector.cpp` alone let the bridge change the wrong actor’s `extra` field. A valid bridge still toggled both ways. This test needs no map or renderer.

### Why Polymer uses ANGLE

Polymost gives me clipped polygons. Polymer generates shaders from each material and its lights. Keeping those passes in EDuke32 preserves the existing lighting and shadow code. [GL4ES and ANGLE](docs/RENDERING.md#from-a-voxel-draw-to-metal) translate the GL work to Metal. The CPU tracks GL state and converts shaders on cache misses.

In a [direct Metal prototype](docs/TESTING.md#polymer-rendering-on-metal), I cut GPU time and still waited for a drawable. A clear and a composite alone reproduced that wait. I would revisit native Polymer if it matched the image and consistently shortened the longest intervals between presentations.

Offscreen rates cannot establish [visible frame pacing](https://github.com/ale-ehp/eduke32-metal/issues/13).

<a name="polymost-throughput-at-4k"></a>

<details>
<summary>Polymost throughput at 4K · native Metal and ANGLE</summary>

I timed both Polymost paths in the same 0.1.21 executable on an M4 Pro. Each entry is the median of six five-second runs of scripted motion at 3840 × 2160 after warmup. The last row uses a private save. These offscreen rates include CPU and GPU work. They cannot establish display pacing or isolate the cost of ANGLE.

| Scene | Native Metal | GL4ES → ANGLE → Metal |
| --- | ---: | ---: |
| Duke Nukem 3D Shareware, E1L1 | 1,684.68 FPS | 1,033.76 FPS |
| Aftershock, `10_town_1` spawn | 485.65 FPS | 225.76 FPS |
| Aftershock, saved game A | 330.49 FPS | 90.19 FPS |

[All 36 samples and method](docs/TESTING.md#native-polymost-and-angle) · [Separate 0.1.22 QA runs](https://github.com/ale-ehp/eduke32-metal/issues/1)

</details>

## Build and verify

I built **0.1.25 Beta (build 26)** on [EDuke32 r10676](https://voidpoint.io/terminx/eduke32/-/commit/1ca05156a456ee0a60a6a0cb1c73c814369bea8c). The [seven patches](docs/RELEASES.md#seven-patches-in-0125) each apply to the [0.1.24 Metal port](https://github.com/ale-ehp/eduke32-metal/tree/v0.1.24-beta). For the renderer change, start with [one sprite, two model formats](docs/TESTING.md#model-palettes-and-shadows).

[0.1.25 source](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/EDuke32-Metal-0.1.25-beta-source.tar.gz) · [SHA-256](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/SHA256SUMS) · [Release notes](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.25-beta) · [All builds and patches](docs/RELEASES.md)

Install the [arm64 build dependencies](docs/BUILD.md) and run these [engine checks](https://github.com/ale-ehp/eduke32-metal/actions/workflows/macos.yml) from this checkout. They need no game data.

```sh
shasum -c vendor/source-sha256.txt
./build-metal.sh
python3 -B scripts/test-launcher-archives.py --engine-checks
python3 -B scripts/test-launcher-dialogs.py
python3 -B scripts/test-metal-audio.py
python3 -B scripts/test-upstream-10676.py
python3 -B scripts/test-voxel-resources.py
python3 -B scripts/test-polymer-uploads.py
python3 -B scripts/test-polymer-walls.py
python3 -B scripts/test-rotating-bridge.py
```

<a name="apple-gpu-memory-and-synchronization"></a>

`./build-metal.sh --qa` builds separate test engines. [Apple GPU memory](docs/RENDERING.md#apple-gpu-memory-and-synchronization) · [Arm SIMD](docs/BUILD.md#inspect-the-simd-transform) · [Test coverage](docs/TESTING.md) · [Report a bug](CONTRIBUTING.md#reproduce-a-problem)

## Upstream and licensing

I based the [review series](docs/UPSTREAM-PROPOSAL.md#review-series) and the earlier 0.1.22 app on [EDuke32 r10673](https://voidpoint.io/terminx/eduke32/-/commit/0baaeaab4d4169e6842a45002298b4458aff49a0). The [GPL, BUILD terms and component notices](docs/LICENSES.md) apply. I use Codex and Claude Code for [review and assistance with code, tests and documentation](CONTRIBUTING.md#how-i-work).
