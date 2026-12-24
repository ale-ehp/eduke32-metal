# EDuke32 Metal Beta 0.1.19 candidate

EDuke32 Metal is an independent community port of the EDuke32 engine for Apple silicon Macs. Based on upstream **r10673-0baaeaab4**, this free beta adds native Metal rendering for Polymost and a Metal compatibility path for Polymost and Polymer. It runs supported games and compatible user maps and mods. Bring your own game data. [Official EDuke32 website](https://www.eduke32.com/) · [Upstream source](https://voidpoint.io/terminx/eduke32) · [Quick start](docs/QUICKSTART.md)

This branch contains the **0.1.19 candidate**. [Build it from source](#build-from-source) to try the changes. The downloads below are for the published 0.1.18 beta.

[**Download 0.1.18 Beta for Apple silicon · macOS 14 or later**](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.18-beta) · [All releases](https://github.com/ale-ehp/eduke32-metal/releases)

![Duke Nukem 3D: Plutonium Pak, Hollywood Holocaust cinema street in Polymer (ANGLE Metal)](docs/images/duke3d-hollywood-holocaust-polymer.jpg)

## Install and play

**Requirements:** An Apple silicon Mac running macOS 14 or later and the data required by the game or mod you want to run.

1. Download the [macOS app ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.18-beta/EDuke32-Metal-0.1.18-beta-macOS-app.zip).
2. Double-click the ZIP in Finder, then open **EDuke32 Metal Beta.app**. The app and offline HTML guide appear together. The app is ad hoc signed. It has no Developer ID signature or Apple notarization. If Gatekeeper blocks it, the bundled **1 - EDuke32 Metal Beta Guide.html** explains the macOS confirmation flow. Continue only if you trust the source. [Apple’s guidance for opening apps](https://support.apple.com/en-us/102445)
3. **Game files are not included.** In the first-launch picker, select your own game’s installation folder or a supported archive from that installation. For Duke Nukem 3D, including shareware, select `DUKE3D.GRP`. For Ion Fury or Ion Fury: Aftershock, select the archive from your installation, such as `fury.grp`. For Shadow Warrior via bundled VoidSW, select `SW.GRP`. If your game or mod includes a `.grpinfo` file, keep it next to the archive.
4. Choose a renderer in the **Setup** window and select **Start**. To switch titles, use **Choose Game…** in Setup. Hold **⌥ Option** while opening the app to reopen Setup, change the audio output, or view the runtime dependency check.

**Optional checksum.** Download the matching `.zip.sha256` file from the [release page](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.18-beta). Keep it beside the ZIP and run `shasum -c EDuke32-Metal-0.1.18-beta-macOS-app.zip.sha256` from that folder in Terminal.

The app keeps each game’s settings and saves in its own folder under `~/Library/Application Support/EDuke32 Metal Beta/Profiles`. The app reads game archives from the selected location. The included game data wizard and dependency repair operate without Homebrew or Xcode.

### User maps and mods

The Finder picker registers base games. The bundled engine executable at `EDuke32 Metal Beta.app/Contents/MacOS/eduke32` can load a user map with `-map`, an additional game archive with `-g`, a data search directory with `-j`, a DEF module with `-mh`, or a CON module with `-mx`. It also accepts `-h` and `-x` to replace the main definitions or game script. Use compatible game data and follow the mod’s own instructions. Renderer compatibility depends on the assets the content uses.

## Renderer choices

| Setup choice | What it does |
| --- | --- |
| **Classic (8-bit)** | Indexed software rendering with the original palette. |
| **Polymost (Native Metal / MSL)** | Draws level geometry, base ART textures, sprites, indexed voxel models, and game UI directly with Metal. Use the compatibility option below for replacement textures and MD2 or MD3 models. |
| **Polymer (ANGLE Metal)** | Polymer’s dynamic lighting through GL4ES and ANGLE. |
| **Polymost ANGLE (Mods)** | The Polymost compatibility path through GL4ES and ANGLE. It provides support for high-resolution replacement textures and models. |

Choose **Polymer (ANGLE Metal)** to play with Polymer. In our 4K evaluation, this path processed more frames than the experimental direct Metal Polymer renderer, with similar presentation cadence. [Polymer test results](docs/TESTING.md#polymer-rendering-on-metal)

The Shadow Warrior profile runs in the separate VoidSW executable. VoidSW supports Polymer (ANGLE Metal) alongside Classic and Polymost. [Shadow Warrior setup](docs/QUICKSTART.md)

In EDuke32, you can also change the renderer and display format in **Options → Display Setup → Video Mode**. Press **U** during play to cycle Classic, native Polymost, and Polymer, unless that key is already bound. **16:9 4K UHD** renders to a 3840×2160 target and scales the image to fit the display. **21:9 Native** uses the full drawable. In this beta fullscreen follows the macOS desktop’s logical resolution, and Retina/HiDPI is disabled.

## What was tested

The [0.1.19 candidate checks](docs/TESTING.md#0119-beta-candidate) cover VoidSW settings, windowed 4K, renderer changes and Aftershock loading. The [QA runner](docs/BUILD.md#run-checks-in-the-background) can now run silently in a hidden window.

- **0.1.12:** Duke Nukem 3D Shareware and Ion Fury: Aftershock. Checks also covered renderer selection, windowed and fullscreen presentation, and 16:9 4K rendering.
- **0.1.15:** Duke Nukem 3D Shareware, the Platoon mod, the Retaliation map, and Shadow Warrior Shareware via bundled VoidSW. Each had a timed gameplay pass of at least one minute.
- **0.1.18:** Tested Polymer in Shadow Warrior Shareware, including renderer changes during play and mouse input.
- **0.1.17:** Fixed flickering and disappearing artwork on overlapping wall sprites in native Polymost and Polymer. Verified in Aftershock’s *Five Finger Discount*.
- **0.1.16:** Three Ion Fury levels and three Aftershock levels with level transitions and checks in Classic, native Polymost, and Polymer. The release also includes targeted fixes for Polymer skies, translucent surfaces, and intersecting sector edges.
- **Separate DOSBox checks:** Ken-Build, Witchaven, Redneck Rampage, TekWar, Rise of the Triad, Blood, PowerSlave, and Exhumed. These runs cover their DOS executables.

See the [full testing matrix](docs/TESTING.md) for renderer, route, duration, and findings, and the [QA tracker](https://github.com/ale-ehp/eduke32-metal/issues/1) for open work.

## Build from source

Use the current checkout for 0.1.19. To reproduce 0.1.18, download the matching `-source.tar.gz` asset from the [release page](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.18-beta) or check out the [v0.1.18-beta source tag](https://github.com/ale-ehp/eduke32-metal/tree/v0.1.18-beta).

On an Apple silicon Mac, install the Xcode command-line tools, GNU make, CMake, pkg-config, and Python 3. Use a checkout path without spaces. The build downloads and checks the pinned Electron archive to extract the two ANGLE libraries; the other pinned source archives are included.

```sh
shasum -c vendor/source-sha256.txt
./build-metal.sh
./package-metal-beta.sh
./package-transfer.sh --public "./dist/EDuke32 Metal Beta.app" "./dist/EDuke32-Metal-Beta-local.zip"
```

See [build and packaging details](docs/BUILD.md).

## Licenses and upstream collaboration

EDuke32 combines GNU GPL–licensed code with parts distributed under Ken Silverman’s BUILD license. BUILD derivatives must be distributed free of charge over the Internet and without commercial exploitation. See the [license and attribution index](docs/LICENSES.md) for the applicable texts and component notices.

This project welcomes reproducible macOS bug reports. Include the beta version, Mac chip, macOS version, renderer, game and map, and steps to reproduce. Keep game archives and personal saves out of reports.

We welcome feedback from EDuke32 maintainers on a first patch for macOS window and render surface handling. [Proposal for EDuke32 maintainers](docs/UPSTREAM-PROPOSAL.md)
