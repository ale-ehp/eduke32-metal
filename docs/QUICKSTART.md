# EDuke32 Metal Beta 0.1.21 quick start

EDuke32 Metal is an independent community port of the EDuke32 engine for Apple silicon, with Metal rendering. It requires macOS 14 or later and your own game files. The Finder picker registers supported base games. The bundled engine can also load maps and mods compatible with this version of EDuke32. Graphics compatibility depends on the renderer and the assets used.

1. Download the [0.1.21 macOS app ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.21-beta/EDuke32-Metal-0.1.21-beta-macOS-app.zip).
2. Double-click the ZIP in Finder and open **EDuke32 Metal Beta.app**. The offline HTML guide is next to it. Supply the game's installation folder or its archive. Select `DUKE3D.GRP` for Duke Nukem 3D, including shareware, the archive from your installation for Ion Fury or Aftershock (for example, `fury.grp`), or `SW.GRP` for Shadow Warrior. Leave any supplied `.grpinfo` next to the game archive. If a folder contains several recognized games, the picker asks which one to launch.
3. To switch games, choose **Choose Game…** in **Setup**. If Setup is hidden, quit the game, hold **Option (⌥)** while reopening the app, and choose **Choose Game…**. You can also run `open -n -a "/path/to/EDuke32 Metal Beta.app" --args --choose-game`.
4. To change the renderer or display format, open **Options → Display Setup → Video Mode** in the game and apply your choices. **16:9 4K UHD** renders at 3840×2160 and scales the image to fit while preserving its proportions. **21:9 Native** uses the entire drawable. On a 3440×1440 surface, the 16:9 mode uses the central 2560×1440 pixels.
5. Press **U** during play to cycle through Classic, native Polymost, and Polymer. An existing custom binding takes precedence. You can also select **Polymost ANGLE (Mods)** in the video menu.

To verify the 0.1.21 download, save the matching `.zip.sha256` file next to the ZIP and run `shasum -c EDuke32-Metal-0.1.21-beta-macOS-app.zip.sha256` in Terminal from that folder. The same release page provides the matching source archive. [Release downloads](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.21-beta)

| Setup choice | Rendering |
| --- | --- |
| **Classic (8-bit)** | Indexed software rendering. |
| **Polymost (Native Metal / MSL)** | Draws level geometry, ART textures, sprites, and the game interface directly with Metal. |
| **Polymost ANGLE (Mods)** | Runs Polymost through GL4ES and ANGLE. Use it for replacement textures, models, and mods that rely on the compatibility path. |
| **Polymer (ANGLE Metal)** | Draws dynamic lights, voxel replacements and models through GL4ES and ANGLE. |

## Ion Fury and Aftershock voxels

In 0.1.21, **Polymer (ANGLE Metal)** can draw voxel models supplied by the game. Select Polymer in Setup and enter a level. Under **Options → Display Setup → Voxels**, switch the setting off to see the original sprites, then on to restore their 3D replacements. You can also use `r_voxels 0` and `r_voxels 1` in the console. The menu entry appears when the game provides voxel definitions.

Try a medkit in *The Washington Institute*. Move around it and compare its silhouette and lighting with the sprite. A fresh launch directly into Polymer now prepares the meshes. No switch to Polymost is needed. [Technical test](TESTING.md#exact-return-frames)

## Shadow Warrior

In the 0.1.21 Beta download, choose the original `SW.GRP` or the folder containing it. The launcher in the current source tree also follows symbolic links to the archive and its folder.

The Shadow Warrior profile runs the bundled VoidSW executable. In **Options → Screen Menu**, choose 8-bit **Colour** for Classic or 32-bit for Polymost. To use Polymer, select 32-bit **Colour**, enable **Polymer**, then choose **Apply Settings**. The VoidSW console accepts `setrendermode 0`, `setrendermode 3`, or `setrendermode 4` for Classic, Polymost, and Polymer, respectively.

## Profiles

Each game has its own settings and saves under `~/Library/Application Support/EDuke32 Metal Beta/Profiles`. The beta remembers the selection in its own `Game.plist` and reads game files from the chosen location. The beta keeps its profiles separate from upstream EDuke32.

## Tested games, maps, and mods

See [my playthrough notes and renderer checks](TESTING.md#0121-beta) for the scope of each test. The separate DOSBox checks use the games’ DOS executables.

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

The standard **Setup** window opens before the game. **Start** launches with the selected settings, and **Cancel** cancels the launch. **Always show this window at startup** controls whether Setup opens automatically for the selected game. To reopen it, hold **Option (⌥)** while opening the app and choose **Startup Setup…**, or pass `--setup` to the launcher from Terminal.

The **Game** row shows the active profile. **Choose Game…** lists registered games, and **Choose Game Folder…** adds a game or updates its path. Select the game's installation folder. **Cancel** returns to the current Setup window and keeps your unsaved choices. Use the Finder app to manage game profiles. The bundled `eduke32` executable retains the standard command-line interface. **Start** saves the selected renderer to that profile. You can still change the renderer and format in the game's **Video Mode** menu. The offline guide explains when to use each renderer.

### Fullscreen resolution

**Fullscreen** uses the logical resolution of the macOS desktop, such as 1470×956. Retina/HiDPI is disabled in this version. To select a different window size, clear **Fullscreen** in Setup and choose the size in **Video mode**.

**16:9 4K UHD** in the game's video menu renders internally at 3840×2160 and scales the scene for display. Since 0.1.19 Beta, this also works in a window across all four EDuke32 renderers. See **Fullscreen resolution** in **1 - EDuke32 Metal Beta Guide.html** for the same instructions offline.

## Audio output

The beta plays music and sound effects through Core Audio. To select an output, quit the game, hold **Option (⌥)** while opening the app, and choose **Audio Output…**. The beta remembers the choice across games and leaves the macOS output setting alone. Select the default output to follow macOS on subsequent launches. When you open the app bundle, playback on devices with both output and input uses an output-only queue and does not request microphone access.

If the launcher finds no compatible output, select **Play Without Audio** to continue for that session.

## Gatekeeper

The beta is ad hoc signed. If Gatekeeper blocks it after transfer, try opening it in Finder, then open **1 - EDuke32 Metal Beta Guide.html** next to the app. The guide opens in English and offers a language selector. Choose **Open Privacy & Security**, then **Open Anyway** for EDuke32 Metal Beta under **Security** and confirm in macOS if you trust the source. You can also open **System Settings → Privacy & Security** from the Apple menu. On managed Macs, follow your administrator's policy.

## Build from source

Download the source archive from the release and follow the [build and packaging instructions](BUILD.md). Supply game data, saves, and personal profiles separately.
