# EDuke32 Metal Beta 0.1.25 quick start

You need an Apple silicon Mac with macOS 14 or later and your own game files. The app includes EDuke32 for Duke Nukem 3D and Ion Fury, and VoidSW for Shadow Warrior.

1. Download the [0.1.25 Mac app ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/EDuke32-Metal-0.1.25-beta-macOS-app.zip) and its [checksum](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.25-beta/EDuke32-Metal-0.1.25-beta-macOS-app.zip.sha256). To verify the ZIP, run `shasum -c EDuke32-Metal-0.1.25-beta-macOS-app.zip.sha256` in Terminal from the download directory.
2. Double-click the ZIP in Finder and open **EDuke32 Metal Beta.app**. The app is ad hoc signed and has no Apple notarization. See [Gatekeeper](#gatekeeper) if macOS blocks it. The offline guide is next to the app.
3. Choose your game folder or one of the files below. The picker asks which game to run if it recognizes several in a folder.

| Game | Select | First test |
| --- | --- | --- |
| Duke Nukem 3D, including shareware | `DUKE3D.GRP` | Start E1L1 in native Polymost. |
| Ion Fury or Aftershock | `fury.grp` or its folder. Keep the game’s `.grpinfo` alongside it if supplied. | Launch directly in Polymer and [toggle voxels](#ion-fury-and-aftershock-voxels). |
| Shadow Warrior | `SW.GRP` | Choose a renderer in [VoidSW’s Screen Menu](#shadow-warrior). |

To switch games, choose **Choose Game…** in **Setup**. If Setup is hidden, quit the game, hold **Option (⌥)** while reopening the app and choose **Choose Game…**. You can also run `open -n -a "/path/to/EDuke32 Metal Beta.app" --args --choose-game`.

## Choosing an EDuke32 renderer

Select a mode in **Setup**, or change it in **Options → Display Setup → Video Mode** during play. With the default key bindings, **U** cycles through Classic, native Polymost and Polymer. Select **Polymost ANGLE (Mods)** from the menu. The [Ion Fury test tour](TESTING.md#playable-ion-fury-tour) assigns **U** to report the current mode.

| Setup choice | Rendering |
| --- | --- |
| **Classic (8-bit)** | Indexed software rendering. |
| **Polymost (Native Metal / MSL)** | Draws level geometry, ART textures, sprites, and the game interface directly with Metal. |
| **Polymost ANGLE (Mods)** | Runs Polymost through GL4ES and ANGLE. Use it for replacement textures, models, and mods that rely on the compatibility path. |
| **Polymer (ANGLE Metal)** | Draws dynamic lights, voxel replacements and models through GL4ES and ANGLE. |

## Ion Fury and Aftershock voxels

The launcher keeps a fallback definition in the selected profile. A record matching both the archive size and CRC takes precedence. If the game loads the wrong scripts, check that the `.grpinfo` belongs to the same edition as `fury.grp`. [How I tested archive selection](TESTING.md#ion-fury-archive-selection)

**Polymer (ANGLE Metal)** can draw voxel models supplied by the game. Select Polymer in Setup and enter a level. Under **Options → Display Setup → Voxels**, switch the setting off to see the original sprites, then on to restore their 3D replacements. You can also use `r_voxels 0` and `r_voxels 1` in the console. The menu entry appears when the game provides voxel definitions.

Try a medkit in *The Washington Institute*. Walk around it and compare the edges of the box with the flat sprite. I use a fresh Polymer launch for this check because switching to Polymost first could hide a mesh loading problem. [Replacement test](TESTING.md#polymer-voxel-check) · [Separate point light test](TESTING.md#controlled-light-on-voxel-models)

## Shadow Warrior

Choose the original `SW.GRP` or the folder containing it. The launcher follows symbolic links to the archive and its folder. With Shadow Warrior active, hold **Option (⌥)** at launch for **Play Shadow Warrior** or **Choose Game**. VoidSW handles video settings in the game.

VoidSW uses GL4ES and ANGLE Metal for both hardware renderers. In **Options → Screen Menu**, choose 8-bit **Colour** for Classic. For Polymost, choose 32-bit **Colour** with **Polymer** off. For Polymer, choose 32-bit **Colour** and turn **Polymer** on. Choose **Apply Settings**. The VoidSW console accepts `setrendermode 0`, `setrendermode 3` or `setrendermode 4` for Classic, Polymost and Polymer, respectively.

## Profiles

Each game has its own settings and saves under `~/Library/Application Support/EDuke32 Metal Beta/Profiles`. The beta remembers the selection in its own `Game.plist` and reads game files from the chosen location. The beta keeps its profiles separate from upstream EDuke32.

## Tested games, maps, and mods

See [0.1.25 checks](TESTING.md#build-26) and [my playthrough notes](TESTING.md#manual-playthroughs) for the scope of each test. The separate DOSBox checks use the games’ DOS executables.

### User maps and mods

Register the base game in the Finder picker first. The EDuke32 executable inside `EDuke32 Metal Beta.app/Contents/MacOS/` accepts `-map` for a user map, `-g` for an additional archive, `-j` for a search directory, `-mh` for a DEF module and `-mx` for a CON module. Use `-h` or `-x` to replace the main definitions or game script. Follow the mod’s own installation instructions. Choose Polymost ANGLE for high-resolution replacement textures and MD2 or MD3 models.

## Dependency checks and offline repair

Before starting the engine, the launcher checks macOS, the Apple silicon CPU, and the Metal device. It verifies the bundled SDL, FLAC, libogg, ANGLE EGL/GLESv2, GL4ES, and the engine that incorporates libvpx. Select game data separately.

The report includes the beta version, build number, runtime ID and Metal device. To view the dependency list at any time, hold **Option (⌥)** while opening the app and choose **Dependencies…**. The launcher saves the report to `~/Library/Application Support/EDuke32 Metal Beta/Runtime Dependencies.txt`. To run the check from Terminal, use one of the following commands.

```sh
open -n -a "/path/to/EDuke32 Metal Beta.app" --args --dependencies
"/path/to/EDuke32 Metal Beta.app/Contents/MacOS/EDuke32 Metal Beta" --check-dependencies
```

If a component is missing, **Install Repaired Copy** uses the verified recovery archive bundled with that version. The launcher installs a signed copy under `~/Library/Application Support/EDuke32 Metal Beta/Repaired Apps` and reuses it on subsequent launches of that beta. You can cancel before installation. The original app and game profiles stay in place. The check and repair work offline without Homebrew or Xcode.

If macOS blocks the launcher, the launcher is damaged, or the recovery archive is unavailable, extract the original ZIP again.

## EDuke32 Setup

Duke Nukem 3D and Ion Fury use the **Setup** window. Shadow Warrior uses the [in-game Screen Menu](#shadow-warrior). **Start** launches with the selected settings, and **Cancel** cancels the launch. **Always show this window at startup** controls whether Setup opens automatically for the selected game. To reopen it, hold **Option (⌥)** while opening the app and choose **Startup Setup…**, or pass `--setup` to the launcher from Terminal.

The **Game** row shows the active profile. **Choose Game…** lists registered games, and **Choose Game Folder…** adds a game or updates its path. Select the game's installation folder. **Cancel** returns to the current Setup window and keeps your unsaved choices. Use the Finder app to manage game profiles. The bundled `eduke32` executable retains the standard command-line interface. **Start** saves the selected renderer to that profile. You can still change the renderer and format in the game's **Video Mode** menu. The offline guide explains when to use each renderer.

### Fullscreen resolution

**Fullscreen** uses the logical resolution of the macOS desktop, such as 1470×956. Retina/HiDPI is disabled in this version. To select a different window size, clear **Fullscreen** in Setup and choose the size in **Video mode**.

**16:9 4K UHD** in the game's video menu renders internally at 3840×2160 and scales the scene for display. On a 3440×1440 surface the image occupies the central 2560×1440 pixels. **21:9 Native** uses the entire drawable. Since 0.1.19 Beta, UHD also works in a window across all four EDuke32 modes. See **Fullscreen resolution** in **1 - EDuke32 Metal Beta Guide.html** for the same instructions offline.

## Audio output

The beta plays music and sound effects through Core Audio. To select an output, quit the game, hold **Option (⌥)** while opening the app, and choose **Audio Output…**. The beta remembers the choice across games and leaves the macOS output setting alone. Select the default output to follow macOS on subsequent launches. When you open the app bundle, playback on devices with both output and input uses an output-only queue and does not request microphone access.

If the launcher finds no compatible output, **Play Without Audio** starts a silent session, including from the **Audio Output…** menu. **Cancel** closes the dialog without starting a game. Selecting a working device from that menu saves it for the next launch.

## Gatekeeper

The beta is ad hoc signed. If Gatekeeper blocks it after transfer, try opening it in Finder, then open **1 - EDuke32 Metal Beta Guide.html** next to the app. The guide opens in English and offers a language selector. Choose **Open Privacy & Security**, then **Open Anyway** for EDuke32 Metal Beta under **Security** and confirm in macOS if you trust the source. You can also open **System Settings → Privacy & Security** from the Apple menu. On managed Macs, follow your administrator's policy.

## Build from source

Download the matching source archive from the [0.1.25 release](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.25-beta) and follow the [build and packaging instructions](BUILD.md). Supply game data, saves and personal profiles separately.
