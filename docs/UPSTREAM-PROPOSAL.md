# Reviewing the macOS and Metal changes

The port starts from the EDuke32 **r10673-0baaeaab4** source snapshot. The [0.1.21 Beta release](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.21-beta) pairs a Mac app with its [source tree](https://github.com/ale-ehp/eduke32-metal/tree/v0.1.21-beta) and SHA-256 checksums. The [0.1.20 to 0.1.21 comparison](https://github.com/ale-ehp/eduke32-metal/compare/v0.1.20-beta...v0.1.21-beta) covers this release only.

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
| Start Ion Fury directly in Polymer | In **Options → Display Setup**, toggle **Voxels**. Compare medkits with `r_voxels 1` and `r_voxels 0`. Dynamic lights should affect the 3D models. |

For a repeatable comparison, see the [4K camera checks](TESTING.md#exact-return-frames) and [Ion Fury tour](TESTING.md#playable-ion-fury-tour). The tour reserves **U** to report the active mode. Run the switching test in a normal game.

## Suggested review order

Start with the macOS window and render surface lifecycle. Agree on the integration branch and interface before moving renderer-specific code. This repository contains the complete port. These are review boundaries for smaller upstream patches.

| Area | Source entry points | What to inspect |
| --- | --- | --- |
| 1. Window and surface lifecycle | [SDL platform layer](../source/build/src/sdlayer.cpp), [Metal interface](../source/build/include/metal_backend.h), [Objective-C++ implementation](../source/build/src/metal_backend.mm) | Window creation and teardown, drawable size, surface switching in `metalSelectRendererSurface`, swap interval and presentation |
| 2. Mode selection | [Engine video setup](../source/build/src/engine.cpp), [config](../source/duke3d/src/config.cpp), [macOS Setup](../source/duke3d/src/startosx.game.mm), [video menu](../source/duke3d/src/menus.cpp) | Restore `MetalRenderer` and `MetalUHD`, switch between the native and compatibility paths, preserve the non-Metal build |
| 3. Native Polymost | [Draw submission and MSL](../source/build/src/polymost_metal.mm), [Polymost integration](../source/build/src/polymost.cpp) | Indexed ART sampling, palette and shade, masking, depth, transparent draws, vertex reuse and frame completion |
| 4. Polymer voxels | [Mesh preparation](../source/build/src/engine.cpp), [voxel data](../source/build/src/voxmodel.cpp), [skin lifetime](../source/build/src/mdsprite.cpp), [Polymer](../source/build/src/polymer.cpp), [implementation commit](https://github.com/ale-ehp/eduke32-metal/commit/bf9e962) | `videoProcessVoxels` at direct startup, `polymer_drawvoxel`, normals, texture orientation, palettes, dynamic light passes and sprite fallback |

The Finder launcher, audio output picker, dependency repair, distribution scripts, vendored libraries and test tours can stay outside the initial platform patch. [Build details](BUILD.md) · [Test matrix](TESTING.md)

## Ion Fury voxels in Polymer

The original voxel artwork comes from the game. The [renderer change](https://github.com/ale-ehp/eduke32-metal/commit/bf9e96229eba69595b6279ec34c958ca592d140d) makes that artwork visible in Polymer. It can be reviewed separately from native Metal.

In the **r10673** snapshot, Classic draws voxels in software. Polymost prepares polygon meshes on startup. Polymer skips voxel models. This port runs `videoProcessVoxels` for both hardware renderers, including a direct launch in Polymer. No preliminary switch to Polymost is needed.

In [polymer.cpp](../source/build/src/polymer.cpp), `polymer_drawvoxel` positions the mesh using the sprite’s pivot, scale, offsets and flips. It sets up the palette or diffuse texture and reuses Polymer’s light selection and material passes. `polymer_bindvoxelnormals` builds a normal for each face when lighting needs it. Disabling automatic voxel replacements restores the original sprites for the medkits.

### Reproduce the comparison

After [building and packaging](BUILD.md), place your local `fury.grp` and `fury.grpinfo` together in `/path/to/data/fury/`. This test only needs Ion Fury.

```sh
python3 -B scripts/qa-metal-returns.py /path/to/data --voxels-only
```

In *The Washington Institute*, the test draws the same medkits with replacements on and off, faces a hydrant, then returns to the first view with replacements on. The test checks the medkit region for a visible difference and requires an exact match of the entire first and last 4K frames. [Measured results](TESTING.md#polymer-voxel-check)

To isolate the light response while keeping the 3D models enabled, use the [controlled light test](TESTING.md#controlled-light-on-voxel-models). It uses the same Ion Fury files.

## Provenance

The [modification index](MODIFICATION-NOTICES.tsv) lists files edited relative to the upstream snapshot. It excludes new translation units and vendor archives. File history and existing license headers matter when splitting a change for upstream. The [existing licenses and notices](LICENSES.md) remain in place.
