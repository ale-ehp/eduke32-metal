# EDuke32 Metal

[![macOS build and tests](https://github.com/ale-ehp/eduke32-metal/actions/workflows/macos.yml/badge.svg?branch=main)](https://github.com/ale-ehp/eduke32-metal/actions/workflows/macos.yml)
[![Apple silicon · macOS 14+](https://img.shields.io/badge/Apple_silicon-macOS_14%2B-343a40)](docs/QUICKSTART.md)

Play Duke Nukem 3D, Ion Fury, Aftershock and Shadow Warrior on an Apple silicon Mac. This independent community port of [EDuke32](https://www.eduke32.com/) draws Polymost directly with Metal and runs Polymer through GL4ES and ANGLE Metal. Shadow Warrior uses the bundled VoidSW engine.

**[Download 0.1.21 Beta for Mac](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.21-beta/EDuke32-Metal-0.1.21-beta-macOS-app.zip)** · [Release notes, source and checksums](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.21-beta) · [Setup guide](docs/QUICKSTART.md) · [Maintainer review guide](docs/UPSTREAM-PROPOSAL.md)

![Hollywood Holocaust in Duke Nukem 3D, rendered with Polymer through ANGLE Metal](docs/images/duke3d-hollywood-holocaust-polymer.jpg)

## New in 0.1.21 · Ion Fury voxels in Polymer

Start **Ion Fury** or **Aftershock** directly in **Polymer (ANGLE Metal)**. The renderer now draws the games’ voxel models with dynamic lighting. Turn **Options → Display Setup → Voxels** off and on to compare the original sprites with the 3D objects. No separate model pack is required.

In *The Washington Institute*, try looking at a medkit from different angles. The [4K test](docs/TESTING.md#polymer-voxel-check) changes the setting at a fixed camera, looks at a hydrant, then checks that the original view returns pixel for pixel. On my test installation, Polymer generated 260 voxel meshes. [How Polymer draws the voxels and how to reproduce the test](docs/UPSTREAM-PROPOSAL.md#ion-fury-voxels-in-polymer)

This beta also fixes filtered ART shading, mirror artifacts, missing sky panels and a disappearing street at a sector boundary. [Changes and test coverage](docs/TESTING.md#0121-beta)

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

Start in a checkout without spaces in its path. Install the Xcode Command Line Tools, GNU make, CMake, pkg-config and Python 3. Packaging downloads a pinned Electron archive for the two ANGLE libraries and verifies its SHA-256 digest.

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

Based on [EDuke32](https://voidpoint.io/terminx/eduke32) **r10673-0baaeaab4**. This community beta is distributed free of charge. The upstream GPL and BUILD terms and individual component notices apply. See [licenses and attribution](docs/LICENSES.md) and the [review guide](docs/UPSTREAM-PROPOSAL.md) for the source layout and proposed patch boundaries.
