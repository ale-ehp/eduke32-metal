# Build and package from source

To reproduce a published app, use its [matching source archive](RELEASES.md#mac-builds) and the instructions inside it. In this checkout I build EDuke32 and VoidSW from [EDuke32 r10676](https://voidpoint.io/terminx/eduke32/-/commit/1ca05156a456ee0a60a6a0cb1c73c814369bea8c) with separate startup settings. The [nine review commits](UPSTREAM-PROPOSAL.md#review-series) remain based on r10673 and leave out the scripts and dependencies used here.

On an Apple silicon Mac, install Xcode or the Command Line Tools, CMake, pkg-config, GNU make and Python 3. I tested with Xcode 27.2. Use a source path without spaces for GNU make. The finished app can live in a path with spaces.

The build compiles SDL, FLAC, libogg, libvpx and GL4ES locally. Packaging needs network access on the first run. It [checks the Electron archive](../scripts/fetch-angle.sh) against a pinned SHA-256 and extracts the two ANGLE libraries. The [dependency table](#dependency-revisions) records the source revisions and the binary I used.

## Build the engines and app

```sh
shasum -c vendor/source-sha256.txt
./build-metal.sh
./package-metal-beta.sh
```

This produces `eduke32`, `voidsw` and `dist/EDuke32 Metal Beta.app`. For a test with no game data, [check the binaries and package](#check-the-build-without-game-data). For camera captures or timings, [build the QA engines](#build-the-qa-engines) as a separate step.

### What the compiler builds

[`build-metal.sh`](../build-metal.sh) invokes GNU make twice, with `MACOSX_DEPLOYMENT_TARGET=14.0`, `METAL_BACKEND=1` and `LTO=0`. I keep separate object directories because `STARTUP_WINDOW` changes the compilation flags.

| Executable | Object directory | `STARTUP_WINDOW` | Hardware renderers in the app |
| --- | --- | ---: | --- |
| `eduke32` | `.build/obj-metal-startup` | 1 | Native Polymost, Polymost ANGLE, Polymer |
| `voidsw` | `.build/obj-voidsw-metal` | 0 | Polymost ANGLE, Polymer |

On arm64, [`Common.mak`](../Common.mak#L395-L403) sets `NOASM=1`. [`GNUmakefile`](../GNUmakefile#L321-L343) selects `a-c.cpp` for the classic rasterizer. The Darwin Metal block defines `EDUKE32_METAL_BACKEND`, compiles `metal_backend.mm` and `polymost_metal.mm` as Objective-C++ with ARC, and links Metal, QuartzCore and Foundation. The engines share those build rules. Runtime mode selection determines which path submits the frame.

Keep `USE_OPENGL=1`. Polymer and the compatibility renderer still compile against the engine’s GL API. [`setupLibraries`](../source/build/src/metal_backend.mm#L125-L153) loads GL4ES and the ANGLE ES and EGL libraries with `dlopen` at runtime. This explains why they have no ordinary load commands in `otool -L`. For native Polymost, [`initializePipeline`](../source/build/src/polymost_metal.mm#L603-L632) compiles the embedded Metal Shading Language source with `newLibraryWithSource` on the selected device. Linking the executable alone cannot catch a shader compilation failure.

### Inspect the arm64 binaries

```sh
file eduke32 voidsw
for engine in eduke32 voidsw
do
    xcrun vtool -show-build "$engine"
    otool -L "$engine" | grep -E 'Metal.framework|QuartzCore.framework'
done
```

On my Xcode 27.2 build, both executables were arm64 Mach-O files with `minos 14.0` and `sdk 27.2`. The SDK field follows the local toolchain. The [native draw comparison](TESTING.md#native-metal-draw-counts) exercises shader compilation, argument buffers and GPU readback with Duke shareware. The [portal check](TESTING.md#polymer-portal-control) exercises the GL4ES and ANGLE path with Ion Fury.

### Inspect the SIMD transform

With Apple Clang 21.0.0 (Xcode 27.2) I checked the arm64 instructions in `submitGeometry` after the standard build. This command uses Xcode’s LLVM tools.

```sh
xcrun llvm-objdump --disassemble --demangle --no-show-raw-insn \
    .build/obj-metal-startup/build/polymost_metal.o |
    sed -n '/^[0-9a-f]* <submitGeometry(/,/^$/p' |
    grep -E 'fm(ul|la)\.4s' | head -n 8
```

These four instructions from my build form one column of the model-view and rotation product.

```asm
fmul.4s  v3, v3, v4[0]
fmla.4s  v3, v2, v4[1]
fmla.4s  v3, v1, v4[2]
fmla.4s  v3, v0, v4[3]
```

Each register contains four 32-bit floats. The first multiply scales a column by the first coefficient. Three fused multiply-adds accumulate the remaining columns. The four lanes here represent four components of one column. Register allocation and instruction order depend on the compiler. See [Arm’s matrix example](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/Neon%20Programmers%20Guide/102159_0104_01_CodingForNeon.pdf?revision=a3235e10-ded9-4ac8-a415-badcafdd56a6#page=35) and [the Metal vertex layout](RENDERING.md#vertex-data-and-draw-submission).

### Dependency revisions

The build saves a [copy of the recipe](../scripts/build-dependencies.sh) under `.build/deps` after all five dependencies install. The next build compares the script contents because CMake can preserve the timestamp of an unchanged library. I interrupted the build after FLAC and verified that the next run retried the install.

To build the C and C++ dependencies separately, run `./scripts/build-dependencies.sh` before building the engine. `./scripts/fetch-angle.sh` downloads the official Electron v43.8.13 macOS arm64 archive, verifies its SHA-256 checksum, and extracts the two ANGLE libraries and their notices. The build compiles SDL 2.30.3, FLAC 1.5.0, libogg 1.3.6, and libvpx 1.16.0 from the included source archives. `metal-deps/gl4es-src` contains the complete GL4ES source used by the port, including the Darwin adaptation.

| Component | Source or version |
| --- | --- |
| EDuke32 / BUILD | r10676-1ca05156a, with this port's changes |
| SDL | `https://www.libsdl.org/release/`, tag release-2.30.3 |
| FLAC and libogg | `https://downloads.xiph.org/releases/`, FLAC 1.5.0 and libogg 1.3.6 |
| libvpx | `https://chromium.googlesource.com/webm/libvpx/`, tag v1.16.0 |
| ANGLE runtime | Electron v43.8.13 arm64, SHA-256 `82ed76b2e3e1c8c670e135e081aa6e3b72015e72b3829cc88427c272e5489d5e` |
| ANGLE source | Chromium 150.0.7871.250, ANGLE c5bf49e78850a5335a8fa2a7bfb53b559fbfc927, and the patches in `patches/angle/` in the included Electron v43.8.13 source archive |
| GL4ES | Complete source, including Darwin changes, under the MIT license |

The packaged ANGLE runtime reports downstream revision `014b624a1886`. The Electron source and its `DEPS` files identify the base revisions and patch order. This procedure uses the two verified libraries from the Electron release. Reproducing the Electron and Chromium build bit for bit is outside its scope. The app bundles third-party notices under `Contents/Resources/Licenses`. The source kit excludes the compiled Electron app and game data.

## Check the build without game data

The [macOS workflow](../.github/workflows/macos.yml) builds EDuke32 and VoidSW on an arm64 runner. To repeat the tests locally after packaging, use a fresh filename for the ZIP.

```sh
python3 -B scripts/check-project.py
python3 -B scripts/test-project.py
python3 -B scripts/test-metal-package.py
python3 -B scripts/test-metal-runpaths.py
python3 -B scripts/test-metal-qa.py
python3 -B scripts/test-launcher-archives.py --engine-checks
python3 -B scripts/test-launcher-dialogs.py
python3 -B scripts/test-metal-audio.py
python3 -B scripts/test-upstream-10676.py
python3 -B scripts/test-voxel-resources.py
python3 -B scripts/test-polymer-uploads.py
python3 -B scripts/test-polymer-walls.py
python3 -B scripts/test-rotating-bridge.py
./package-transfer.sh --public "dist/EDuke32 Metal Beta.app" dist/app.zip
python3 -B scripts/check-metal-package.py dist/app.zip --runtime
sh scripts/check-nonmetal.sh
```

The last check links EDuke32 and VoidSW with `METAL_BACKEND=0` in a temporary directory. It catches accidental references to Metal symbols in the ordinary macOS build and leaves the packaged engines untouched.

The launcher test checks discovery through a linked folder. With `--engine-checks` I run the EDuke32 group scanner against synthetic Ion Fury and Aftershock archives, first with a fresh cache and then with a populated one. A CRC in a comment or in the wrong record must leave the profile fallback available. A matching record must override it, even when the data file has the same name as the old generated `selected-game.grpinfo`. I also check that the launcher preserves a custom profile record.

The [dialog test](../scripts/test-launcher-dialogs.py) runs the launcher and its helper against a temporary profile. I substitute the UI controls, device list and final engine launch so the test can check the saved audio preference and the engine arguments without opening a game or an audio device.

To include a local Shadow Warrior archive, add `--sw-grp /path/to/SW.GRP` to either launcher test. Otherwise the dialog test simulates recognition of a Shadow Warrior archive.

The audio probe links temporary code against the existing engine objects. It requests an unsupported PCM format twice, checks that the failed mixer has no available voices, retries with the silent driver and checks shutdown. I also run the decoder and shutdown tests on a paused SDL dummy device. No physical output is opened.

The [r10676 tests](TESTING.md#eduke32-r10676) use the same build objects. They check a masked wall and a sprite against the replacement table, block a simulated decoder on the PCM lock and compile a small CON event. The temporary executables live outside the source tree.

The ZIP check extracts into a temporary directory and validates the signatures, arm64 slices, deployment targets, library paths, version strings, notices and offline repair files. On `main` I also compare every filename in the offline notice index with the extracted files, including case. The optional `--runtime` runs the launcher's dependency check on a Mac with Metal and a fresh support directory. CI omits this hardware-dependent step. The app is ad hoc signed by default.

The engine log, app manifest and runtime report use [one version file](../package/metal-version.sh). I check both engine binaries against the [upstream revision](../EDUKE32_REVISION.mak) and the port version before packaging and again after extraction. I keep `published_version` at the last available download while testing a new build. For a release, set it to `version` and update the download links. The offline guide and archive notices always follow the build. Build with `./build-metal.sh` before packaging so both engines identify the same release.

## Build the QA engines

Starting with 0.1.22 I compile the scripted camera, frame capture, timers, menu trace and audio counters only when `METAL_QA=1`. The app uses the normal `eduke32` and `voidsw` binaries. A QA build uses separate object directories and produces `eduke32-qa` and `voidsw-qa`. It leaves the app engines in place.

```sh
./build-metal.sh
./build-metal.sh --qa
./scripts/fetch-angle.sh
python3 -B scripts/engine_profiles.py --qa
```

The [workflow](../.github/workflows/macos.yml) compares SHA-256 hashes of both app engines and all six runtime libraries before and after the QA build. The [package check](../scripts/check-metal-package.py) rejects test controls in either executable, including the copies in the offline repair payload. Temporary camera probes link the QA objects. The [bridge](TESTING.md#rotating-bridge-controllers) and audio tests link the normal objects.

### Model palettes with Duke shareware

After the QA build, run the [mixed model test](../scripts/qa-model-palettes.py) with a local shareware archive.

```sh
python3 -B scripts/qa-model-palettes.py /path/to/DUKE3D.GRP
```

The test builds a temporary probe and generates two models for tile 1051. It captures the object and the floor beneath it at 3840 × 2160 in Polymer and Polymost ANGLE. Four consecutive captures in each case must match. Switching model formats must change the image. The [test notes](TESTING.md#model-palettes-and-shadows) explain the two control runs.

## Run checks in the background

Run `python3 -B scripts/test-metal-qa.py` for offline checks of the image reader, timing report and option validation. For the engine tests, supply a local Duke shareware archive. Use a fresh output directory for each run.

```sh
engine="./eduke32-qa"
python3 scripts/qa-metal.py "$engine" /path/to/DUKE3D.GRP ./dist/qa-mirror --background --feature mirror --window 1024 768
python3 scripts/qa-metal.py "$engine" /path/to/DUKE3D.GRP ./dist/qa-motion --background --window 3840 2160
python3 scripts/qa-metal.py "$engine" /path/to/fury.grp ./dist/qa-aftershock --background --save /path/to/save0001.esv
```

With `--background`, the engine uses a hidden 960×540 SDL window by default, skips Setup and leaves the mouse free. The runner mutes music and effects and sets `EDUKE32_AUDIO_DISABLED=1` for the child process. The mixer uses a software clock and leaves the Mac’s audio output closed. This also works with the released 0.1.19 engine. It refuses fullscreen fallback. The runner checks for hidden-window support before starting the process and checks `boot.log` for an unfocused window and the silent driver. Opening a CoreAudio output fails the test. It terminates the child after collecting the result, so the log may end with `SIGTERM`. The output contains a temporary profile, including a copy of any supplied save. Keep these files private.

By default the runner disables the engine frame limiter and VSync. The CLI option `--maxfps 0` selects the same mode. Both write `r_maxfps -2` to the temporary profile because EDuke32 interprets `r_maxfps 0` as a 1,000 FPS cap. Background checks read both settings back from the engine at startup and fail if either value is missing or different. Use `--maxfps 30` through `--maxfps 1000` for a specific cap and `--vsync` to request synchronization.

Use `--feature replacements` to exercise the generated texture and model inputs. Native Metal uses its documented fallback for replacements. The manual ANGLE comparison requires a visible window and cannot run with `--background`.

For a 1:1 UHD check, use `--background --feature mirror --window 3840 2160`. The output log should show `composite=1` by default. To exercise direct rendering at 1:1, explicitly enable VSync or a positive frame cap and check for `composite=0`. A scaled UHD window always uses the compositor. The capture check requires both color images and the complete 3840 × 2160 depth buffer. At 1:1 it compares the two PPM files byte for byte.

Hidden motion runs check that the scene moves and GPU commands finish. macOS can return zero presentation timestamps for hidden windows. The report counts frames without a timestamp. It only computes presentation intervals between consecutive frames with valid timestamps. It also shows GPU work and drawable waits for the longest GPU completion interval. Only use visible runs to evaluate presentation cadence. Omitting both `--background` and `--window` selects fullscreen. The `--vsync`, `--maxfps` and `--silent` options affect the temporary profile.

### Measure offscreen throughput

Use `./eduke32-qa` or the archived 0.1.20 or 0.1.21 app. To compare the same 4K scene with and without Metal drawable acquisition, run the two commands sequentially.

```sh
python3 scripts/qa-metal.py ./eduke32-qa /path/to/DUKE3D.GRP ./dist/qa-control --background --window 3840 2160
python3 scripts/qa-metal.py ./eduke32-qa /path/to/DUKE3D.GRP ./dist/qa-offscreen --background --window 3840 2160 --offscreen
```

For Aftershock, supply the local `fury.grp` and add `--save /path/to/save0001.esv` to both commands. Use new output directories. The offscreen option requires hidden motion with VSync and the engine limiter disabled. By default it runs native Polymost, keeping scene rendering, the UHD compositor and the three frames in flight. A private Metal texture in each frame slot replaces the display surface. The GPU still completes the command buffers. The report checks for consecutive frame IDs, zero drawable acquisition time and no presentation callbacks. The [measurements](TESTING.md#offscreen-4k-throughput) describe rendering capacity under those conditions. They cannot establish visible FPS or input latency.

### Compare Classic, Polymost and Polymer

Use a fresh output directory for each scene. The following command runs the same 3840 × 2160 route three times per renderer, rotating the order each round.

```sh
python3 scripts/qa-metal.py ./eduke32-qa /path/to/DUKE3D.GRP ./dist/qa-duke \
    --background --offscreen --compare-renderer all
```

The runner prints the median FPS per renderer and saves nine measurements in `comparisons.csv`. It verifies the executable hash and starting position across runs. Each run uses a temporary profile, including a private copy of the save when requested. The runner removes that profile after each run and keeps a diagnostic log if a comparison fails.

To keep individual profiles and logs for debugging, run each renderer separately. Keep profiles and any save copies private.

```sh
for renderer in classic polymost polymer; do
    python3 scripts/qa-metal.py ./eduke32-qa /path/to/DUKE3D.GRP "./dist/qa-$renderer" \
        --background --offscreen --compare-renderer "$renderer" || break
done
```

For a separate Polymost compatibility check, use `--background --offscreen --compare-renderer polymost-angle`. The runner verifies the GL4ES driver, ANGLE and the 4K EGL surface. The standard `all` comparison still uses native Metal for Polymost.

For Aftershock, replace the game archive and add `--save` as above. Classic renders at 8 bits per pixel and converts the palette for output. Polymer uses GL4ES and ANGLE Metal. Both draw to an EGL pixel buffer instead of swapping a window surface. Polymost renders to private Metal textures.

Each comparison waits for queued work to finish after a three-second warmup, runs the same five-second motion script, then waits for the last frame to finish. The runner divides the frame count by the actual elapsed time, including the final wait. It checks the active renderer, color depth, internal size, motion and timing settings in `renderer.csv`. The [comparison results](TESTING.md#three-renderers-at-4k) cover whole frames including CPU work. Use the default Polymost benchmark for individual Metal command timings.

### Compare the two Polymost paths

I used the [0.1.21 Mac app](RELEASES.md#mac-builds) for the [published measurements](TESTING.md#native-polymost-and-angle). Set `engine` to the extracted `.app` directory to measure that build. Use `./eduke32-qa` to measure a current checkout. The latest player ZIP omits the benchmark.

```sh
engine="./eduke32-qa"
results="$(mktemp -d)"
python3 -B scripts/qa-metal.py "$engine" /path/to/DUKE3D.GRP "$results/duke" \
    --background --offscreen --compare-renderer polymost-pair
python3 -B scripts/qa-metal.py "$engine" /path/to/fury.grp "$results/town" \
    --background --offscreen --compare-renderer polymost-pair --aftershock-town
```

Use Duke Nukem 3D Shareware for the first command. The second requires Aftershock and the matching `fury.grpinfo` next to the archive. It starts at the spawn point of `maps/dlc/10_town_1.map`. To time a different scene, replace `--aftershock-town` with `--save /path/to/save0001.esv`.

Each command runs six pairs. Native Metal goes first in odd pairs, ANGLE in even pairs. The runner preserves all 12 results in `comparisons.csv`, prints the median and range, and checks for a changed engine, archive, save or starting position. Both paths report renderer 3. The runner distinguishes them by the active render target in the log and rejects ambiguous output. It also checks `r_texfilter 0`, `r_maxfps -2`, `r_vsync 0` and 3840 × 2160.

## Package the app as a ZIP

After verifying the signature, create a ZIP with the app and the multilingual offline guide side by side. The guide covers first launch, renderer choices, and video resolution.

```sh
./package-transfer.sh --public "./dist/EDuke32 Metal Beta.app" "./dist/EDuke32-Metal-Beta-Finder.zip"
shasum -a 256 "./dist/EDuke32-Metal-Beta-Finder.zip"
```

With `--public`, the ZIP also includes a `Licenses` folder with supplementary notices. The HTML guide can open the relevant System Settings pane from your browser. The script preserves the signed app bundle and requires a new output filename.

### Building the archived 0.1.21 source

**Packaging the 0.1.21 source archive with Xcode 26.** If `lipo` reports an unknown architecture followed by a file path, apply the [two-line compatibility fix](https://github.com/ale-ehp/eduke32-metal/commit/3b4fcd72a354956a7a8f2bb0739bebca9e4e5ed4) before packaging. The fix puts the input file before `-verify_arch` in both scripts. Current checkouts include it. The published Mac app needs no changes.

```sh
curl -fL https://github.com/ale-ehp/eduke32-metal/commit/3b4fcd72a354956a7a8f2bb0739bebca9e4e5ed4.patch -o xcode26.patch
git apply --check xcode26.patch && git apply xcode26.patch
```

## Developer ID signing and notarization

The standard packaging command signs the app ad hoc and checks it with `codesign --verify --deep --strict`. To sign and notarize your own build for distribution, you need a Developer ID Application certificate and a configured `notarytool` profile. The following commands submit the package to Apple's notarization service.

```sh
security find-identity -v -p codesigning
EDUKE32_CODESIGN_IDENTITY="Developer ID Application: NAME (TEAMID)" \
  ./package-metal-beta.sh "./dist/EDuke32 Metal Beta Signed.app"
./package-transfer.sh "./dist/EDuke32 Metal Beta Signed.app" "./dist/EDuke32-Metal-Beta-Signed.zip"
xcrun notarytool submit "./dist/EDuke32-Metal-Beta-Signed.zip" --keychain-profile "NOTARY-PROFILE" --wait
xcrun stapler staple "./dist/EDuke32 Metal Beta Signed.app"
xcrun stapler validate "./dist/EDuke32 Metal Beta Signed.app"
spctl --assess --type execute --verbose=4 "./dist/EDuke32 Metal Beta Signed.app"
```

After stapling the notarization ticket, create the final ZIP under a new filename and generate its checksum.

## Runtime dependency checks

The engines supply the search path for FLAC to load libogg. CMake used to add the build directory to FLAC’s load commands and remove it during installation. Its length still affected the offset of `__text`, even when all 33 object files matched. I [link FLAC with its installed paths](../scripts/build-dependencies.sh) from the start. Across three build directories of different lengths, the unsigned FLAC library had the same SHA-256. This check covers FLAC alone.

During packaging, the script verifies that the bundled dependencies contain an arm64 slice, signs the components, and generates the launcher's SHA-256 manifest. It also copies those files into an offline recovery archive. The launcher checks the archive's hash before extracting it. The universal launcher uses macOS system frameworks. The engine and game libraries require Apple silicon. The dependency check and repair work without build tools.

## Audio output

The launcher uses Core Audio to find audio outputs and remember your selection. When started through the app bundle, the engine uses the HAL callback for compatible output-only devices and `AudioQueueNewOutput` for playback on other outputs. The launcher uses the hardened runtime and has no audio input entitlement. **Play Without Audio** uses the SDL software clock.
