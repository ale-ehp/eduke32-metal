# Reviewing the macOS and Metal changes

I started from **EDuke32 r10673-0baaeaab4**. The [Polymer voxel patch](#ion-fury-voxels-in-polymer) can run on a desktop GL build. The native Polymost path depends on the macOS surface code. I kept Polymost’s wall ordering and clipping on the CPU.

[0.1.21 Beta app and checksums](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.21-beta) · [Tagged source](https://github.com/ale-ehp/eduke32-metal/tree/v0.1.21-beta) · [Delta from 0.1.20](https://github.com/ale-ehp/eduke32-metal/compare/v0.1.20-beta...v0.1.21-beta) · [Frame walkthrough](RENDERING.md)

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

## Suggested review order

I would review the surface switch first. The native renderer assumes it has exclusive access to the drawable while ANGLE is bound to the pbuffer.

| Boundary | Change | What to check |
| --- | --- | --- |
| [SDL](../source/build/src/sdlayer.cpp) and [Metal surfaces](../source/build/src/metal_backend.mm#L375-L405) | The compatibility context stays alive on a 1 × 1 EGL pbuffer while native Polymost owns presentation. The switch drains pending native work and restores the swap interval. | Change modes and resize while windowed. Check the first displayed frame for old color, an empty HUD or a second swap. |
| [Mode persistence](../source/duke3d/src/config.cpp), [Setup](../source/duke3d/src/startosx.game.mm) and [in-game menu](../source/duke3d/src/menus.cpp) | Restore `MetalRenderer` and `MetalUHD` before allocating the target. | Quit and reopen in each mode. Verify the internal resolution separately from the drawable size. [Link both engines without Metal](BUILD.md#check-the-build-without-game-data). |
| [Polymost fans](../source/build/src/polymost.cpp#L3595-L3637) and [Metal submission](../source/build/src/polymost_metal.mm#L968-L1056) | Carry the material index with each vertex and merge contiguous draws that share GPU state. | [Disable batching](TESTING.md#native-metal-draw-counts). The command count should change while every BGRA8 sample stays identical. |
| [Polymer portal traversal](../source/build/src/polymer.cpp#L2087-L2140) | Test the camera against the segment and the opening height before projecting a portal through the eye. | [Cross wall 6111](TESTING.md#polymer-portal-control). Only the middle position should change when the eye test is bypassed. |
| [Polymer voxel patch](https://github.com/ale-ehp/eduke32-metal/commit/bf9e96229eba69595b6279ec34c958ca592d140d) | Share mesh loading with Polymost. Keep the normal buffer and lighting in Polymer. | Start directly in Polymer. Check an on/off transition and the separate point light control. |

I would keep the Finder launcher, audio output picker, dependency repair, distribution scripts, vendored libraries and test tours outside the first platform patch.

## Ion Fury voxels in Polymer

The game supplies the voxel data. In r10673, Classic can draw it in software and Polymost uses [`vox2poly`](../source/build/src/voxmodel.cpp#L428-L528). I reused that mesher. The integration changes three parts of the path.

1. **Startup and lifetime.** [`videoProcessVoxels`](../source/build/src/engine.cpp#L11997-L12045) allocates buffers for loaded models and consumes pending registrations once. [Video setup](../source/build/src/engine.cpp#L12171-L12184) now calls it for both hardware modes. [`voxvbofree`](../source/build/src/voxmodel.cpp#L416-L426) releases the normal buffer with the vertex and index buffers.
2. **Replacement and texture orientation.** [`polymer_drawsprite`](../source/build/src/polymer.cpp#L1688-L1717) respects explicit models, slabs and automatic tile replacements. [`voxbindtexture`](../source/build/src/voxmodel.cpp#L1044-L1067) tracks the indexed atlas orientation because the GL Polymost shader swaps texture coordinates. Changing modes can require a new upload. An unusable voxel replacement falls through to the sprite path.
3. **Light selection.** [`polymer_drawvoxel`](../source/build/src/polymer.cpp#L5174-L5289) applies the pivot, scale, offsets and flips before selecting lights. A separate normal buffer adds 48 bytes per quad on the first lit draw. [Geometry, light bounds and winding](RENDERING.md#ion-fury-voxel-meshes-and-light-passes)

### Desktop GL control

I also tested the seven engine files in the [voxel change](https://github.com/ale-ehp/eduke32-metal/commit/bf9e96229eba69595b6279ec34c958ca592d140d) adapted to r10673, using Apple OpenGL 2.1 on the same M4 Pro. The stock Polymer frame stayed unchanged when I toggled replacements. With the patch, startup built 260 meshes. Switching replacements off restored the stock frame byte for byte with filters 0 and 5.

Both desktop GL builds logged a warning during ImGui version queries and a texture warning for empty ART tile 6135 at filter 0. The Metal build handles that tile as a depth mask. A separate check on the release source found no GL error after ImGui initialization and no empty ART texture uploads in either filter run.

### Reproduce the comparison

Place your local `fury.grp` and `fury.grpinfo` together in `/path/to/data/fury/`. From a [built checkout](BUILD.md) of `main` with ANGLE installed, run the medkit test with Ion Fury alone.

```sh
python3 -B scripts/qa-metal-returns.py /path/to/data --voxels-only
```

In *The Washington Institute*, the test draws the same medkits with replacements on and off, faces a hydrant, then returns to the first view with replacements on. The test checks the medkit region for a visible difference and requires an exact match of the entire first and last 4K frames. [Measured results](TESTING.md#polymer-voxel-check)

To isolate the light response while keeping the 3D models enabled, use the [controlled light test](TESTING.md#controlled-light-on-voxel-models). It uses the same Ion Fury files. The temporary probe adds one light at the medkit camera and suppresses its effect on voxel geometry in the second view.

## Provenance

The [modification index](MODIFICATION-NOTICES.tsv) lists files edited relative to the upstream snapshot. It excludes new translation units and vendor archives. File history and existing license headers matter when splitting a change for upstream. The [existing licenses and notices](LICENSES.md) remain in place.
