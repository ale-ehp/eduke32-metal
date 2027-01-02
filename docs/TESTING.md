# Compatibility and testing

To try the published app, start with the [Mac checks](UPSTREAM-PROPOSAL.md#try-it-on-a-mac). To repeat a rendering result, choose the test that measures it.

| Question | What I hold fixed | What I compare |
| --- | --- | --- |
| Does batching change a frame? | Camera, simulation tick, filter and native renderer | [Individual and batched draws](#native-metal-draw-counts), including RGB and alpha |
| Can a sector disappear for one frame? | Camera angle, height and map state | [Three adjacent positions](#polymer-portal-control), including the exact crossing |
| What changes on the first frame after a turn? | Simulation tick and camera at each stop | [The first draw and three repeats](#first-frame-after-a-turn), with and without wall splits |
| Which path spends time rewriting the map buffer? | Camera, simulation tick and requested ranges | [Map writes and draw time](#map-buffer-writes) on Apple OpenGL and ANGLE Metal |
| Do the voxels receive light? | Camera and voxel geometry | [One light’s contribution](#controlled-light-on-voxel-models), separately from [sprite replacement](#polymer-voxel-check) |
| How fast are the two Polymost paths? | Executable, route, target size and frame settings | [Completed offscreen frames](#native-polymost-and-angle) over six pairs of runs on 0.1.21 |

## Checks on main

### Build 26

I tested [0.1.25 Beta](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.25-beta) on 2 January 2027 on a Mac mini M4 Pro with macOS 27.2.1 (26B131) and Xcode 27.2. The [MacBook Air M3 results](#macbook-air-m3) are from 0.1.22.

The QA engines entered [41 Duke Atomic maps](#atomic-map-tour) and [44 Ion Fury and Aftershock maps](#playable-ion-fury-tour) in each of native Polymost and Polymer. Both Ion Fury runs found 260 voxel meshes. These 170 entries check level startup. I keep [full playthroughs](#manual-playthroughs) separate.

#### Ion Fury archive selection

On 0.1.24, a comment containing the archive’s CRC could suppress the generated record. EDuke32 then found no game definition. I now keep the fallback outside `*.grpinfo` and [load it first](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.25-beta/source/duke3d/src/grpscan.cpp#L248-L260). EDuke32 prepends parsed records, so an installed definition with matching CRC and byte count takes priority. The separate filename matters because the file search discards duplicate names before parsing.

The [scanner probe](../scripts/test-launcher-archives.py) runs nine cases per game with a fresh and a populated cache. I checked comments, wrong sizes, fields split across two records, custom definitions and migration from the old profile name. With a local Aftershock archive, the first three invalid inputs still selected `ashock.def`. A matching override selected `custom.def`. EDuke32 still checks dependencies on the selected record.

#### Launcher choices

The audio picker can save a preference, cancel or start a silent session. The last choice used to exit before calling the engine. I now pass that decision back from the dialog process. In the [dialog test](../scripts/test-launcher-dialogs.py), only **Play Without Audio** starts a game from that picker. The child process and preference file are real. Device discovery, button clicks and the final engine launch are simulated. This test cannot establish audible playback.

VoidSW has no EDuke32 startup window. I checked that Option offers **Play Shadow Warrior**, then switched to Duke with `--game-data` and checked for **Startup Setup…** and `-setup`. I also ran the reverse transition with a local `SW.GRP`.

#### Model palettes and shadows

The [old dispatch](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.24-beta/source/build/src/polymer.cpp#L1749-L1766) could select MD3, then the [draw routine](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.24-beta/source/build/src/polymer.cpp#L5483-L5486) could look up a KVX on the same tile. I now [carry one mapping through the draw](RENDERING.md#model-identity-and-draw-palette).

I generated a tetrahedron (MD3) and a box (KVX) for tile 1051 in Duke shareware E1L1. The [QA probe](../scripts/qa-model-palettes.py) records the model at the draw call and hashes the complete 3840 × 2160 RGBA buffer. My first camera showed the object but missed the shadow on the floor. I added a second camera pointing down and required the two shapes to produce different images in each view.

| Renderer on the M4 Pro | Object cases | Flattened shadow cases | Identical frames per case |
| --- | ---: | ---: | ---: |
| Polymer via ANGLE | 8 | 4 | 4 of 4 |
| Polymost via ANGLE | 8 | 4 | 4 of 4 |

With the tint fixed at palette 4, swapping the definitions and the owner palette together preserved the image. In two extra Polymer controls I forced the temporary palette into the lookup. Both the object and its shadow changed from the box to the tetrahedron. The probe supplies the temporary sprite directly. A [CPU test](../scripts/test-voxel-resources.py) covers the earlier decision to flatten it, the missing-buffer fallback, HUD selection and VoidSW barrel alignment. [Reproduction commands](BUILD.md#model-palettes-with-duke-shareware)

#### Package controls

I packaged from a private checkout with `umask 077`. The [ZIP check](../scripts/check-metal-package.py) verified nine signed arm64 components and compared all eight repair entries with the installed files. Building QA left the SHA-256 hashes of both production engines and six libraries unchanged.

| Deliberate change to a test copy | Expected failure |
| --- | --- |
| [Store the launcher as 0700](../scripts/test-metal-package.py) without changing its bytes | Another account cannot execute the launcher. |
| [Keep only the build-tree library path](../scripts/test-metal-runpaths.py) | The installed engine cannot resolve SDL from `Contents/MacOS`. |
| [Pair an old ZIP with the current checksum](../scripts/test-project.py) | The quick start lacks a direct link to the current ZIP. |

All three copies passed the 0.1.24 verifier and failed the new checks. The unmodified 0.1.24 downloads passed both.

### Build 25

I tested [0.1.24 Beta](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.24-beta) on 2 January 2027 on a Mac mini M4 Pro running macOS 27.2.1 (26B131). The [MacBook Air M3 check](#macbook-air-m3) covers 0.1.22. [Download the four independent patches](RELEASES.md#four-changes-in-0124).

With the QA engines I entered [41 Atomic maps](#atomic-map-tour) and [28 Ion Fury campaign maps plus 16 Aftershock maps](#playable-ion-fury-tour) in both Polymost and Polymer. The tours check map entry and selected actions. The [manual playthroughs](#manual-playthroughs) used an earlier build. I also ran the [return-frame tests](../scripts/qa-metal-returns.py) including Shadow Warrior and checked that building the QA engines left both app executables byte-identical.

#### Voxel resources

I started from [Voidpoint issue 218](https://voidpoint.io/terminx/eduke32/-/work_items/218). The Mac port has drawn Ion Fury voxels in Polymer since 0.1.21. In this build I checked what happens to the texture and buffers when a renderer reuses a mesh.

The [fixture](../scripts/test-voxel-resources.py) gives the two renderers the same 8 × 4 atlas with 32 distinct indices. The expected dimensions are 8 × 4, 4 × 8, 4 × 8 and 8 × 4 for Polymer, Polymost, Polymost and Polymer. I check every index and require three uploads. I then invalidate the texture and force the driver stub to reuse name 41. A stale cache skips the next bind. The test checks two affected texture units, a third unrelated binding and immediate reuse of both buffer names. It also checks [fallback when the mesh is incomplete](RENDERING.md#reusing-a-voxel-in-another-renderer).

I repeated 64 buffer allocation cycles on each real driver. Apple OpenGL reused 128 names and ANGLE Metal reused none. Both runs completed without a binding mismatch. The stub makes reuse deterministic on either path.

#### Map buffer writes

In *The All-Seeing Eye* a fixed camera was enough to reproduce the stall on Apple OpenGL. I kept the [CPU copy of the map buffer](RENDERING.md#polymer-map-updates) in both OpenGL configurations. I changed only whether an equal range still reached `glBufferSubData`. This isolates the cost of forwarding the writes within the same build.

| Polymer path | Requests per frame | Writes per frame, forward all | Writes per frame, changed only | Median ms, forward all | Median ms, changed only |
| --- | ---: | ---: | ---: | ---: | ---: |
| Apple OpenGL | 4,095 | 4,095 | 0 | 140.819 | 28.666 |
| ANGLE Metal | 0 | 0 | 0 | 13.151 | 13.528 |

[96 measurements](measurements/polymer-uploads-0.1.24.csv) · M4 Pro, Ion Fury with Aftershock, Z1A1, 1920 × 1080, sector 2204, angle 1101, horizon 127, `r_texfilter 0`, voxels on. I stopped simulation after 140 updates. On each driver I discarded eight warm-up frames and alternated ABBA and BAAB for 24 samples per setting. All 48 RGBA readbacks matched within each driver.

I timed from entry to `G_DrawRooms` through `glFinish` in a hidden window, including sector traversal and game scripts. Compare the two settings within each row. Only the ANGLE run uses the Metal profile. The interval excludes pixel readback and presentation. The counters cover only updates to the shared map buffer. ANGLE Metal can still upload individual planes. These measurements tell me where the optimization applies. They cannot predict gameplay FPS or frame pacing.

#### First frame after a turn

In [#42](https://github.com/ale-ehp/eduke32-metal/issues/42), pixel (1195, 576) from the top left changed between the first and second frames after a turn from angle 589 to 759. Warming up every direction hid the failure. I traced the pixel through the draw calls. The foreground missed it, so it showed the clear color first and the scripted sky on the next frame.

The upper panels of walls 2720 and 2946 meet at (30656, 21952) with different heights. I [split the longer edge at the shared heights](RENDERING.md#vertical-wall-junctions). The sky script and portal traversal stay unchanged.

I used the same scene and settings as the table, at (37154, 18456, 13696). I warmed up only the initial direction. For each of 12 angles I compared the first full RGBA image with three repeats at the same tick.

| 1920 × 1080, 48 frames per run | Apple OpenGL | ANGLE Metal |
| --- | --- | --- |
| Wall split disabled | 1 pixel in each of 3 repeats | 1 pixel in each of 3 repeats |
| Wall split enabled | 0 differences | 0 differences |

The pixel’s alpha went from 0 to 255 in the control. With the split it was 255 in all four frames at angle 759. This checks stability within each view. Splitting triangles can change texture sampling relative to the old geometry.

To repeat both checks, supply `fury.grp` and `fury.grpinfo` under a directory named `fury` in your data root. Use the Aftershock data and a new CSV filename. The [probe](../scripts/qa-polymer-turn.py) links temporary code against the QA build.

```sh
./scripts/fetch-angle.sh
./build-metal.sh --qa
python3 -B scripts/qa-polymer-turn.py /path/to/data
python3 -B scripts/qa-polymer-turn.py /path/to/data --uploads-csv /tmp/ion-uploads.csv
```

#### Launcher and AppKit

In [#43](https://github.com/ale-ehp/eduke32-metal/issues/43), the game started but macOS printed `Task policy set failed: 4 ((os/kern) invalid argument)`. I could trigger the message by creating an `NSApplication` before replacing the launcher process with the engine. A CoreAudio device query alone did not reproduce it.

The [launcher](../platform/Apple/metal-beta-launch.m) now goes straight to the engine when the stored or explicit choice is valid and no dialog is needed. A separate process owns the picker. The launcher checks its reply before saving anything. EDuke32 Setup already owns an AppKit session, so [switching games](../source/duke3d/src/startosx.game.mm) starts a new process. [Automated checks](../scripts/test-launcher-archives.py) cover the direct path, picker, silent mode, Setup request and cancellation.

I extracted both signed apps from their release ZIPs. With Ion Fury I passed the archive explicitly, then reopened the saved choice. I saw the warning in both 0.1.23 starts and in neither 0.1.24 start. I ended those runs at `autoexec.cfg` after loading `ashock.def`.

In a separate instrumented run I entered Z1A1 at 1920 × 1080 with a Creative Xmod at 44.1 kHz stereo. I rendered 25 frames each in Polymer, Classic, Polymost and Polymer without that warning. I also switched from Duke to Aftershock through Setup and repeated the test with Cancel. Cancel kept Duke selected.

## 0.1.23 Beta

### EDuke32 r10676

On 2 January 2027 I tested **0.1.23 Beta, build 24** on the Mac mini M4 Pro. The [MacBook Air M3 results](#macbook-air-m3) below cover 0.1.22.

I applied three upstream commits in order. The [regression test](../scripts/test-upstream-10676.py) links against the production objects and needs no game data.

| EDuke32 change | What I checked |
| --- | --- |
| [r10674 · texture lookup](https://voidpoint.io/terminx/eduke32/-/commit/6eb32928ef78f355a35bf6e196032016df0ac2a4) | A translucency query could upload an ART tile before it was ready. With replacements enabled and no matching texture, a masked wall and a sprite now make zero cache requests. Registering an alpha texture makes one request each. I count the calls with a stand-in for the cache. Native Polymost already selects indexed ART earlier. |
| [r10675 · decoder waits](https://voidpoint.io/terminx/eduke32/-/commit/1aafc86777b29ecc59542d41f95b2c9205998318) | A worker needs the PCM lock to publish a voice. I stop that voice while holding the lock twice. The caller must get both levels back and detect a handle the mixer retired. Keeping the lock during the wait reproduces the stall. |
| [r10676 · CON iteration](https://voidpoint.io/terminx/eduke32/-/commit/1ca05156a456ee0a60a6a0cb1c73c814369bea8c) | I compiled an event that visits active slots 1 and 4, skipping a disconnected slot and a missing player. I repeated it with only slot 0 active and checked the following `range` loop, `exit` and `return`. This checks the interpreter with synthetic state. |

**Additional mixer fixes in this port.** A failed Vorbis or XMP open could leave a voice pointing at a decoder that had already been closed. I kept its completion callback and cleared the format before putting it on the play list. A second issue required looking outside that list. A voice can own a handle while a worker is still opening it. Stop-all drains pending effects. Shutdown drains music as well, then releases cached buffers and task references.

I also stop a Vorbis loop if a seek fails or returns no samples. I apply XMP interpolation at the next tracker frame so a setting changed during loading reaches the new voice. The [audio tests](../scripts/test-metal-audio.py) exercise failure, reuse and shutdown with SDL’s dummy device. They do not measure physical output latency.

**Game checks.** With each renderer I entered [41 Atomic maps](#atomic-map-tour) and [28 Ion Fury campaign maps plus 16 Aftershock maps](#playable-ion-fury-tour). The automated Ion Fury tour forces transitions. It checks level entry, wall origins and the selected mode. I tested Arrange separately on `maps/arrange/z3a4.map`. I did not replay the campaigns on 0.1.23.

**Earlier saves.** I built the [0.1.22 QA engine](https://github.com/ale-ehp/eduke32-metal/tree/v0.1.22-beta) and made two autosaves on `z3a4.map`. In 0.1.23 QA I required a successful load and a completed five-second offscreen camera run in both native Polymost and Polymer. All four passed. I tested these two files only.

<details>
<summary>Save identifiers and reload command</summary>

| 0.1.22 QA input | SHA-256 of my local save |
| --- | --- |
| `maps/z3a4.map` | `68762ae6db82d05884a2aca05f1391f0e1d8599e716132666e90c31c35ce1414` |
| `maps/arrange/z3a4.map` | `7bb45cecaa56c135f981ca01866f4e3284d46db0814daec2f08c71cb2d69ff97` |

Use your own save from each map and a fresh output directory for each run. Substitute `polymer` for the second renderer. The saves contain game state and stay local.

```sh
python3 -B scripts/qa-metal.py ./eduke32-qa /path/to/fury/fury.grp /path/to/results \
    --save /path/to/save0000.esv --background --offscreen --compare-renderer polymost
```

</details>

### Four regression tests

I applied each [patch](RELEASES.md#four-fixes-in-0123) to a fresh checkout of [`b48c8fd1e`](https://github.com/ale-ehp/eduke32-metal/tree/b48c8fd1efa56d7afb8c96e72c4928c6a514d41e) on the M4 Pro and built both engines. To check that each test catches its own defect, I also ran just its test changes on that base. All four failed as expected.

| Probe | Before | With the patch |
| --- | --- | --- |
| [`allplayers` on load](https://github.com/ale-ehp/eduke32-metal/commit/2b9ccc4bea6eb18cda14bf3d62cfcac7378ff417) | Restoring a single-player save sets `playerquitflag` on all allocated slots. A loop counted 16 players. | Bound the scan by `g_mostConcurrentPlayers`. The loop counts one and still finds a higher active slot after a gap. |
| [`EVENT_INIT`](https://github.com/ale-ehp/eduke32-metal/commit/37aec72114279c5241371594256f79cc301d87bc) | The compiler dispatches the event before the local flag is set. I counted zero players in single-player and two with `-q3`. | Mark slot zero after allocation and before compilation. The counts are one and three. The second case simulates players locally. |
| [Vorbis comment length](https://github.com/ale-ehp/eduke32-metal/commit/cb7c83e0ff94d26a3197721166fe4530c974c72d) | A NUL inside a comment hid the bytes after `LOOP_START=0`. A one-shot clip looped. | Check the byte count from libvorbis. A complete zero still starts a loop. The malformed tag is ignored. |
| [Callbacks during a decoder wait](https://github.com/ale-ehp/eduke32-metal/commit/fc62e047cb9e9bd69e12deba0a191f463d01accd) | A stop released the PCM lock while waiting for a worker. The mixer retired two voices and delivered two unwanted callbacks. | Mark the affected voices before the wait. I get zero callbacks for a silent stop and two when requested. A reserved handle with no task or list entry keeps its callback. |

I forced that mixer interleaving with a paused dummy device. Ordinary map transitions request callbacks. This test proves the stop behavior under that ordering and says nothing about its frequency in a game. The [build instructions](BUILD.md) cover the two tests that need no game data.

**Ion Fury save check.** I added a [temporary CON module](../scripts/qa-allplayers.py) to count visits at startup, level entry, load and the first world update. For each map and renderer both builds read the same autosave. The count after loading fell from 16 to one in all six pairs on the M4 Pro. I found no `allplayers` token in the 96 CON files in my local archive. The module supplies the loop. I used a local installation with Aftershock and separate QA engines at 960 × 540. I did not test network play.

```sh
./build-metal.sh --qa
for map in maps/z3a4.map maps/arrange/z3a4.map maps/dlc/10_town_1.map
do
    python3 -B scripts/qa-allplayers.py /path/to/fury --map "$map"
done
```

Add `--before /path/to/b48c8fd1e/eduke32-qa` to repeat the comparison against the earlier build. This test uses disposable profiles. It never writes to the game directory.

**Audio scope.** In the same local `fury.grp` (SHA-256 `33d8f414d2ca92044c033d0986d107131fcb94810ec201992b4485c804e80eeb`), I inspected the declared comment lengths and the seven loop tag spellings recognized by the mixer. I found no matching loop tags in 1,443 Vorbis headers. I used separate silent clips to exercise the parser. The map tour runs with audio disabled.

**Known limits.** In isolated playback tests I could still lose the next track when a failed Ogg open left a stale handle. Rejected three-channel FLAC inputs could exhaust the voice pool. A malformed FLAC loop tag could be read as zero. My XMP fixture stopped above 49,170 Hz. I also reproduced a stalled XA read at a trailing data sector and a wait on an already retired skill voice in bounded test harnesses. These cases are outside the four patches.

## 0.1.22 Beta

I ran the build and rendering checks on a [Mac mini (M4 Pro)](#mac-mini-m4-pro). On a [MacBook Air (M3)](#macbook-air-m3) I tested the published app in two Ion Fury scenes.

### Sprite draw order

I froze *Ion Fury: Aftershock* on `10_town_1.map` and changed only the camera angle between views. View A is the [frame on the project page](../README.md). I used 0.1.22 QA objects on an M4 Pro, native Polymost, `r_texfilter 0` and a 3840 × 2160 offscreen target.

I compared each BGRA8 readback with individual draws in EDuke32’s order. Batching changes the draw count. The sorting runs keep individual draws and change the order. The images test these three views only.

| View | Original draws | Ordered batches | Pixels changed by batching | Records moved by tile sort | Pixels changed by sorting |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 2,301 | 510 | 0 | 945 | 7,664 |
| B | 2,135 | 395 | 0 | 1,053 | 60,177 |
| C | 1,822 | 420 | 0 | 617 | 0 |

C alone would have passed despite 617 records changing position. In A, the two runs with 2,301 draws differ. The run with only 510 draws matches the reference exactly.

The [probe](../scripts/qa-sprite-order.py) visits [A → B → C → A](#native-metal-draw-counts) in four fresh processes with the simulation frozen. It checks camera position, draw inputs and exact return to A in each run.

1. Draw each record in its original position.
2. Batch adjacent records in the same order. Check that the draw count drops and compare complete BGRA8 buffers, including alpha.
3. Issue individual draws again. Within each contiguous run of textured, color-writing sprites with blending enabled, use a stable sort by tile number. Blend factors, depth state, culling and viewport must match. Keep the vertex range and material together. Exclude mirrors, HUD and text.
4. Repeat the sort with one more condition, material alpha below one. This moved only three records in B and none in A or C. All three images matched. The test isolates an ordering error in the broader set of draws with blending enabled.

A record has moved if the starting vertex at its position in the list changes. A pixel counts once if any of its four bytes differs. The probe compares every pixel. It reports a failed control if the broader sort leaves all three views unchanged.

Use a checkout of `main` with the [QA engines](BUILD.md#build-the-qa-engines), `fury/fury.grp` and `fury/fury.grpinfo` with Aftershock. The 0.1.22 source archive predates this probe. It builds temporary executables and leaves the app untouched.

```sh
python3 -B scripts/qa-sprite-order.py /path/to/data
```

The original frame hashes match the [0.1.21 data](measurements/polymost-0.1.21.csv). On another machine the probe compares local frames.

### Mac mini M4 Pro

The Mac mini has 12 CPU cores, 16 GPU cores and 24 GiB of unified memory. I ran these checks on 30 December 2026 on macOS 27.2.1 with Xcode 27.2 and a macOS 14 deployment target.

| Check | Result |
| --- | --- |
| App and QA builds | The SHA-256 hashes of both app engines stayed unchanged after building `eduke32-qa` and `voidsw-qa`. The app engines contained none of the [checked test controls](../scripts/engine_profiles.py). |
| App ZIP | A fresh extraction passed the arm64, signature, minimum OS, library path and repair payload checks. The launcher reported the M4 Pro. The app is ad hoc signed. |
| Normal renderer objects | I relinked the normal objects with a temporary SDL layer that keeps the window hidden. Duke Shareware entered E1L1 in all four modes. Ion Fury entered Z3A1 in native Polymost and Polymer. VoidSW loaded `$bullet.map` in Polymost and Polymer through ANGLE. |
| Native draw batching | The individual and batched paths matched for [12 images at 4K](#native-metal-draw-counts). |
| Polymer | The [portal crossing](#polymer-portal-control), [voxel replacement](#polymer-voxel-check) and [separate light control](#controlled-light-on-voxel-models) repeated the 0.1.21 results with filters 0 and 5 for the voxel cases. |
| Camera and startup probes | All 14 [return cases](#exact-return-frames) passed, along with the map startup, mirror order and four-launch [lighting checks](#startup-and-polymer-lighting-across-launches). |
| Accelerated map tours | Both renderers completed 41 Atomic maps, 26 outdoor Atomic starts with noclip, and all 44 Ion Fury and Aftershock entries. I checked the menu pause and direct map jump in both Ion Fury runs. |
| Build without Metal | EDuke32 and VoidSW linked with `METAL_BACKEND=0`. I also compiled both engines at each step of the [review series](UPSTREAM-PROPOSAL.md#review-series). |

The camera tests and accelerated tours use the [separate QA engines](BUILD.md#build-the-qa-engines). These checks cover selected views and state transitions. My [full playthroughs](#manual-playthroughs) took place during development.

### MacBook Air M3

On 31 December 2026 I verified the [published ZIP](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.22-beta) against its SHA-256 checksum and ran build 23 on a MacBook Air with 16 GiB of memory and macOS 15.6.1. The Air ran on battery power with Screen Sharing active. I loaded a temporary CON script to control the camera in Ion Fury (`fury.grp` CRC32 `e175fb41`).

**Window size.** In a regular window the engine reported 1920 × 1080, but Metal reported a 1920 × 832 drawable. I discarded that run. With `r_borderless 1` and UHD off, native Polymost reported a 1920 × 1080 drawable and viewport. In Polymer (ANGLE Metal) I checked the engine dimensions and the 1920 × 1080 screenshots. I did not measure the ANGLE drawable directly.

**The All-Seeing Eye.** After five seconds of warmup, I rotated the camera through 360° in 20 seconds with VSync on and a 60 FPS cap. I sampled the [engine counter](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.22-beta/source/duke3d/src/screens.cpp#L881-L887) once per second. Native Polymost returned 60 FPS in 19 samples and 59 in one. Polymer returned 60 in all 20. One turn per renderer cannot establish frame pacing or sustained performance.

**The Washington Institute.** I started directly in Polymer and kept the camera fixed on two medkits. Switching to sprites changed 129,608 of 432,000 pixels in an 800 × 540 region starting at (300, 360) from the top left. After I restored voxels, every RGB value in that region matched the first capture. The same region matched again after switching from Polymer to Classic, native Polymost and back to Polymer.

**Capture issue.** The game was visible in native Polymost, but the in-game `screenshot` command saved black or nearly black PNGs in both scenes. The Polymer captures showed the scene.

### Rotating bridge controllers

In [r10673](https://github.com/ale-ehp/eduke32-metal/blob/0baaeaab4d4169e6842a45002298b4458aff49a0/source/duke3d/src/sector.cpp#L598-L610), a rotating bridge stores its controller’s sprite index in `sector.hitag`. The spawn code wrote that index before finding the pivot. If the pivot was absent, the game discarded the controller and could reuse its slot. `E_SpriteIsValid` then saw a live sprite. Activating the bridge toggled the unrelated actor’s `extra` field.

I [moved registration after the pivot lookup](https://github.com/ale-ehp/eduke32-metal/commit/5bcc48b5c54b2670b84e1c1517d6191d78668f93). On activation, `G_OperateSectors` checks that the sprite still belongs to this sector and has `STAT_EFFECTOR`, tile `SECTOREFFECTOR` and lotag `SE_0_ROTATING_SECTOR`. The [gameplay fix](https://github.com/ale-ehp/eduke32-metal/issues/33) shipped in 0.1.21. The [0.1.22 test](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.22-beta/scripts/test-rotating-bridge.py) covers activation. On `main` I extended the [same test](../scripts/test-rotating-bridge.py) to cover registration.

The test builds a sector in memory with tag 73, one pivot tagged 41 and two rotators tagged 42 and 41. I linked one original source file at a time against the same app objects so a failure in `A_Spawn` could not hide the activation bug. The test needs no Ion Fury map or [map-specific logging change](UPSTREAM-PROPOSAL.md#why-the-bridge-patch-differs-from-commit-6).

| Function | Input | r10673 | Corrected |
| --- | --- | --- | --- |
| `A_Spawn` in `game.cpp` | Rotator tagged 42 has no matching pivot | Overwrites 73 with the orphan’s index | Preserves 73 and reports the missing pivot |
| `A_Spawn` | Rotator tagged 41 matches the pivot | Registers the controller with the correct owner | Same registration |
| `G_OperateSectors` in `sector.cpp` | Sector 1 references a valid controller in slot 7 | `extra` toggles `1 → 3 → 1` | Same sequence |
| `G_OperateSectors` | Slot 7 now holds a `STAT_ACTOR` | Changes `extra` from 1 to 3 | Leaves `extra` at 1 |

I also check an invalid or freed slot, a different sector, a different tile and a pivot in place of a controller. I repeated the test with both files from the [standalone patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Bridge-controllers.patch). Registration and activation passed.

GitHub Actions runs the corrected code without game data. I ran the two optional controls locally using the [review clone](UPSTREAM-PROPOSAL.md#apply-the-patches). The script verifies each original file’s SHA-256 and checks for the specific failure in that file. Exit 20 identifies the orphaned registration. Exit 13 identifies the write to a recycled actor.

```sh
./build-metal.sh
python3 -B scripts/test-rotating-bridge.py

# Optional controls on main
original="$(mktemp -d)"
git -C ../eduke32-review show 0baaeaab4:source/duke3d/src/game.cpp > "$original/game.cpp"
git -C ../eduke32-review show 0baaeaab4:source/duke3d/src/sector.cpp > "$original/sector.cpp"
python3 -B scripts/test-rotating-bridge.py --reference-game "$original/game.cpp" --reference "$original/sector.cpp"
```

### Saves and demos from 0.1.20

I made two saves with the published 0.1.20 engine on the affected Ion Fury maps `maps/z3a4.map` and `maps/arrange/z3a4.map`. The old engine reported the unpaired effector in both maps. I loaded copies of both saves in 0.1.22 QA and completed five seconds of scripted motion in native Polymost and Polymer on each map. I also loaded an older Aftershock save in native Polymost.

I recorded a short Duke Atomic E1L1 demo in 0.1.20 using a local CON event to end the level. The 0.1.20 engine and 0.1.22 QA both read 123 game ticks and exited normally. This checks playback of that file. I did not compare every simulation state or exercise a bridge inside the demo.

## 0.1.21 Beta

### Manual playthroughs

During development, I played every game in my Mac test set from start to finish with **Polymost** and again with **Polymer**. I then used **noclip** in a separate pass to inspect the geometry.

The timed tours and fixed camera tests below are separate, repeatable checks. They do not measure campaign completion.

### Release checks

Apple M4 Pro, macOS 27.2.1. Game data and saves stay local. The [Mac review guide](UPSTREAM-PROPOSAL.md) includes a short test using a clean profile.

| Check | Coverage | Observed result |
| --- | --- | --- |
| Duke Nukem 3D Atomic 1.4 | 41 map entries in each hardware renderer, then 26 outdoor starts in each | Both routes completed in order. The outdoor test verified open sky, noclip and jetpack inventory at each entry. |
| Ion Fury with Aftershock | 28 campaign slots and 16 expansion slots per renderer, including Finito | All 44 slots passed in Polymost and Polymer. The menu paused the timer, the hub exit preserved movement, and fresh entries had valid wall coordinates. |
| [Polymer voxels](https://github.com/ale-ehp/eduke32-metal/issues/39) | Direct startup and on/off comparison of the same medkits with filters 0 and 5 | The test installation built 260 meshes. Switching models off changed the medkits. Re-enabling them and returning to the same camera restored identical 4K pixels. |
| [Audio startup](https://github.com/ale-ehp/eduke32-metal/issues/36) | Simulated device failure during a nine-second Ion Fury launch, with effects enabled | The device error remained visible. False reports of corrupt effects went from 817 to zero. A separate device-free test exercised two failures, a silent retry and shutdown. |
| App ZIP | Clean extraction, arm64, signatures, dependencies and offline repair | All nine signed binaries passed inspection. The eight files in the recovery archive matched their installed copies byte for byte. |

### Native Polymost and ANGLE

I ran the [0.1.21 app](RELEASES.md#mac-builds) on 30 December 2026 on the M4 Pro above. The two profiles share a single EDuke32 executable. Each table entry gives the median completed frames per second over six runs, with the full range in parentheses. The ratio divides the two medians. I did not control other applications or GPU clock speed. The 0.1.22 player build omits these benchmark controls.

| Scene | Native Metal | GL4ES and ANGLE | Ratio |
| --- | ---: | ---: | ---: |
| Duke Shareware E1L1 | 1,684.68 (1,682.97–1,686.62) | 1,033.76 (1,031.53–1,035.58) | 1.63× |
| Aftershock `10_town_1` spawn | 485.65 (482.66–491.30) | 225.76 (223.60–229.27) | 2.15× |
| Aftershock save A | 330.49 (304.93–332.57) | 90.19 (88.81–90.47) | 3.66× |

[All 36 runs in order](measurements/polymost-backends-0.1.21.csv) · [Reproduction commands](BUILD.md#compare-the-two-polymost-paths) · [Timing code](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L1616-L1658)

I alternated which profile ran first in six consecutive pairs for each scene. The test used a fresh profile, a hidden 3840 × 2160 target, default nearest filtering, no sound, `r_maxfps -2` and `r_vsync 0`. After a three-second warmup, I drained the GPU queue, applied five seconds of scripted motion and waited for the last submitted frame. Each rate is `frames × 10⁹ / elapsed_ns`. The CSV keeps frame counts, elapsed nanoseconds and both endpoints. Start coordinates agree within each scene. Endpoints vary because input and simulation advance with elapsed time.

The first two scenes require the game archives alone. The third uses a private save. I kept its slowest native run (304.93 FPS) in the sample. The Duke Shareware GRP CRC32 was `983ad923`, and the Aftershock GRP CRC32 was `e175fb41`. The executable SHA-256 was `7dcf4820783f17ca7ed8ba1d3c599f89152b96a7c2219af3bf2f99b884501405`.

Both profiles report renderer 3. Native Polymost reads [indexed ART](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/include/polymost.h#L148-L160) and batches compatible geometry into private Metal targets. The GL path expands ART and draws into a 4K EGL pbuffer through GL4ES and ANGLE. A driver string alone cannot distinguish them. I checked the [active target](RENDERING.md#identifying-the-active-renderer) for each run. These figures cover CPU simulation, submission and GPU completion on one Mac. Presentation, input latency and visual equivalence between the two renderers are outside this measurement.

### Native Metal draw counts

I recorded these numbers with the [0.1.21 renderer](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm) after that release. The [0.1.22 source](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.22-beta/scripts/qa-metal-returns.py) and [current script](../scripts/qa-metal-returns.py) both include `--batches`.

I made two comparisons on the same Mac. In 0.1.22 QA, drawing each polygon separately and batching adjacent draws produced the same 4K image in all 12 cases. I then compared the 0.1.22 log with the [0.1.21 CSV](measurements/polymost-0.1.21.csv). All 12 frame hashes and the counts for triangles, textures, palettes and draws matched across builds.

On my M4 Pro (12 CPU cores, 16 GPU cores, 24 GiB, macOS 27.2.1, Xcode 27.2), the probe reported unified memory, Tier 2 argument buffers and memoryless depth. I used Duke Nukem 3D Shareware 1.3D (`983ad923`) and Ion Fury with Aftershock (`e175fb41`). Both identifiers are GRP CRC32 values.

| Map and view | Triangles | Tile textures | Palette textures | Individual draws | Batched draws |
| --- | ---: | ---: | ---: | ---: | ---: |
| E1L1 A | 346 | 42 | 2 | 186 | 4 |
| E1L1 B | 232 | 42 | 2 | 124 | 4 |
| E1L1 C | 325 | 43 | 2 | 175 | 4 |
| `10_town_1.map` A | 302,075 | 210 | 32 | 2,301 | 510 |
| `10_town_1.map` B | 267,073 | 191 | 28 | 2,135 | 395 |
| `10_town_1.map` C | 209,564 | 180 | 29 | 1,822 | 420 |

The [measurement CSV](measurements/polymost-0.1.21.csv) contains the camera coordinates, BUILD angles, counts and full-frame SHA-256 values for both filters. Each digest is common to the individual and batched runs on this Mac. The script compares the two local runs on the test machine, so it does not depend on these reference hashes.

Each row had the same counts with `r_texfilter 0` and `5`. The counter increments at [`drawPrimitives`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L1054-L1055) for the scene, including sprites, overlays and text. The separate compositor triangle is excluded. Readback includes the compositor output. For timing, use the [motion benchmark](BUILD.md#measure-offscreen-throughput).

Use a current checkout. After `./build-metal.sh --qa` and `./scripts/fetch-angle.sh`, run either command with your own game files. The first requires only `duke/DUKE3D.GRP`. The second requires `fury/fury.grp` and `fury/fury.grpinfo` with Aftershock.

```sh
python3 -B scripts/qa-metal-returns.py /path/to/data --batches duke
python3 -B scripts/qa-metal-returns.py /path/to/data --batches aftershock
```

The probe freezes the simulation after 90 game ticks and samples every 12th frame in an A → B → C → A sequence. It first sets `EDUKE32_METAL_UNBATCHED=1`, then starts a fresh process with batching enabled. For each filter it checks that both runs submit the same number of records, triangles, tiles and palettes, report zero skipped draws and take the requested [submission path](RENDERING.md#batching-without-reordering).

Each run checks the first and last 3840 × 2160 BGRA8 buffers byte for byte. Across the two runs the script compares SHA-256 digests of the 33,177,600 bytes at each of the three views. A pixel change, silent fallback or lack of draw reduction fails the comparison. Counts can vary with game data.

### Polymer portal control

In *The Washington Institute* the eye crosses wall 6111 from sector 980 to 1240. At x = 83,181 the eye is on the wall. The two ceilings are at z = −294,272 and −707,968. The floors are at 9,204 and 32,137. The eye at −649 lies inside the [shared opening](RENDERING.md#projecting-a-sector-opening).

In a temporary build I made `polymer_eyeinportal` return false for the control run. This bypasses the same check in the projected visibility pass and in the sector walk. I counted sectors with nonempty projected bounds before drawing. The map contains 2,427 sectors. A candidate may still be occluded.

| Eye x at y = −82,375 | Normal | Eye test bypassed | 4K readback across runs |
| ---: | ---: | ---: | --- |
| 83,182 | 386 | 386 | Identical |
| 83,181 | 386 | 1 | Street missing in the control |
| 83,180 | 385 | 385 | Identical |

The ordinary A → B → C → A check alone would miss this failure. Both runs return to A exactly. To test B, the script samples one pixel in 127 and computes the mean absolute RGB channel difference `d`. It flags a discontinuity when `min(d(A,B), d(B,C)) > 5 + 2d(A,C)` on the 0–255 scale. The smaller neighbor difference was 0.26 with the fix and 46.35 with the eye test bypassed. The threshold was 6.14 in both runs. This threshold is specific to the three adjacent views.

After [building the QA engines](BUILD.md#build-the-qa-engines) and fetching ANGLE, use the same local `fury/` directory as the medkit test. The negative control is compiled only into the temporary probe.

```sh
python3 -B scripts/qa-metal-returns.py /path/to/data --portal-only
```

### Polymer voxel check

The [Ion Fury comparison](UPSTREAM-PROPOSAL.md#reproduce-the-comparison) starts directly in Polymer through GL4ES and ANGLE Metal, with a fresh profile for each filter. Only the local `fury/` directory is required. The probe samples RGB every fourth pixel along each axis in the medkit region of *The Washington Institute*, away from the HUD. The final comparison includes every pixel and the alpha channel.

| `r_texfilter` | Meshes built | RGB samples changed with replacements off | First and last frame, replacements on |
| --- | ---: | ---: | --- |
| 0 | 260 | 20,990 of 42,640 | All 33,177,600 bytes identical |
| 5 | 260 | 22,377 of 42,640 | All 33,177,600 bytes identical |

The [desktop OpenGL control](UPSTREAM-PROPOSAL.md#desktop-gl-control) changed 20,991 samples at filter 0, one more than the Metal run. Each comparison uses its own sprite image as the reference. I check for exact restoration within each path. The test rejects a missing mesh batch, any mesh load failure, camera drift, fewer than 500 changed samples or a single byte of drift in the return frame. Counts can vary with the installed game data.

### Controlled light on voxel models

The medkit comparison above measures the geometry change. In the fixed view no dynamic light reached the medkits. To measure lighting separately, the [point light probe](../scripts/qa-voxel-light.py) keeps the models on and adds a light at the medkit camera in sector 674. Its color is RGB (255, 128, 48) and its range is 4096 map units. Only the second view suppresses the light contribution to voxel geometry. Other surfaces remain lit.

From the root of a [QA checkout](BUILD.md#build-the-qa-engines), use the same local `fury/` directory as in the voxel comparison.

```sh
python3 -B scripts/qa-voxel-light.py /path/to/data
```

In the medkit area, 16,024 of 42,640 RGB samples changed with filter 0 and 16,030 with filter 5. Each full 4K frame matched its initial lit view byte for byte on return. The probe builds temporary objects and uses a hidden profile. The public app does not add a light to the game.

### Atomic map tour

Use a local copy of Duke Nukem 3D Atomic Edition. The normal route reads the GRP directory and requires all 41 maps. The outdoor coordinates are specific to Atomic 1.4, CRC32 `f514a6ac`.

```sh
engine="./eduke32-qa"
grp="/path/to/duke3d.grp"
python3 -B scripts/duke-atomic-tour.py --app "$engine" --grp "$grp" --check
python3 -B scripts/duke-atomic-tour.py --app "$engine" --grp "$grp" --outdoors --noclip --check
```

Use `--app "dist/EDuke32 Metal Beta.app"` and remove `--check` to play for 20 seconds per map in native Polymost and then Polymer. The tour uses separate profiles in `dist/atomic-tour/` and enables invincibility on entry. Start moving or press **G**. **Esc** pauses, **B** restarts the current map, **Page Up** and **Page Down** change maps, and **K** records a location in `markers.csv`. **U** displays the active renderer. The last Polymer map stays open. Use `--polymer-only` for a single Polymer pass.

With `--noclip` the tour also supplies a jetpack on every map. **J** toggles flight, **Space** climbs and **Left Ctrl** descends with the default bindings.

### Renderer checks

These checks use Duke Nukem 3D shareware E1L1 (GRP checksum `983ad923`). Start each case with a fresh profile. Coordinates below are Build camera positions. The local readback probe froze the simulation after 90 game ticks and sampled the 3840 × 2160 output every 12 frames on an Apple M4 Pro.

| Case | How to repeat | Expected result |
| --- | --- | --- |
| [Native Polymost filtering](https://github.com/ale-ehp/eduke32-metal/issues/22) | Compare `r_texfilter 0` and `r_texfilter 5` on the rooftop and in the bathroom. Face the mirror from (28032, 39744, −5500), sector 313, angle 1536, horizon 100. | Filtering smooths the tiles while retaining the dark walls and ceiling. The same check applies to the orange panels in Aftershock's *The All-Seeing Eye*. |
| [Polymer reflections](https://github.com/ale-ehp/eduke32-metal/issues/23) | At the same position, set horizon 55 and leave dynamic lighting enabled. Hold still and repeat across several launches. | The reflection shows red carpet below the enemy without intermittent grey bands. |
| [Polymer model startup](https://github.com/ale-ehp/eduke32-metal/issues/24) | Start directly in Polymer with the DEF below. Use (16700, 46300, −1536), sector 263, angle 0, horizon 55. | With `r_models 1` the checker tetrahedron replaces the bin by the security panel. With `r_models 0` the original bin returns. |

Generate the test assets with `python3 scripts/make-duke-fixtures.py <test-directory>`. Save the following line as `bin.def` next to the generated files and use `-h bin.def` with that directory on the game search path.

```text
model "beta-tetrahedron.md3" { scale 0.8 skin { pal 0 file "beta-checker.png" } frame { name "fixture" tile 1062 } }
```

In the bathroom wall sample (850 × 860 pixels from the top-left offset 200, 600), the mean RGB channel value was 31.31 with nearest sampling and 31.40 with bilinear filtering. The filtered 0.1.20 result was 89.50. Native Metal uses the filter's nearest or linear setting on the base ART level. It does not generate mipmaps. Use Polymost ANGLE for replacement textures, models and custom skies.

### Multi-game visual regression checks

The local readback probe captures three directions and returns to the original view. Compare the same camera coordinates, angle, horizon and sector across renderers. For scripted moves, replay recorded camera positions. Keep dynamic lighting on for the main Polymer checks. Use a fresh, hidden profile at 3840 × 2160 with `r_vsync 0` and `r_maxfps -2`. The two native Polymost profiles use `r_texfilter 0` and `5`. For Shadow Warrior use the two ANGLE profiles.

| Case | How to repeat | Expected result |
| --- | --- | --- |
| [Polymer geometry](https://github.com/ale-ehp/eduke32-metal/issues/26) | In Atomic E1L3 use (23808, 51002, 8480), angle 1540, horizon 140, sector 104. In E4L2 use (37440, 24764, −2048), angle 512, horizon 100, sector 200. Repeat across launches. | The right wall in Death Row and the ceiling above the Duke-Burger mirror stay intact. |
| Reflections and opaque surfaces | Alternate the two mirrors in E2L6 and E2L7. Face angle 0 at horizon 100 in E2L7, switching between (32188, 19200, 4096) in sector 73 and (39420, 44032, 15872) in sector 145. Turn back and forth at the E2L6, E3L4 and Arrange 13 starts. | The reflected ceiling and floor stay covered. No gaps expose the sky through a wall or ceiling. |
| [Ion Fury](https://github.com/ale-ehp/eduke32-metal/issues/27) | Start *Twist of Freight* in the campaign and Arrange Mode. Look above the rails. | The interior remains dark and the numbered grid stays hidden. |
| [Ion Fury portal crossing](https://github.com/ale-ehp/eduke32-metal/issues/35) | In *The Washington Institute*, face angle 1024 at horizon 100. At Y = −82375, Z = −649 move from X = 83182 through 83181 to 83180, using sectors 980, 980 and 1240. | In Polymer the road, cars and pool remain visible at all three positions. The middle view previously showed just the skyline, a blue band and the HUD. |
| [Aftershock](https://github.com/ale-ehp/eduke32-metal/issues/28) | Check the tower in *Not From These Parts*, the sky over *Costive Canal* and the volcano in *Finito*. | The sky is visible above the skyline. No repeated wall bands cross the background. |
| [Platoon](https://github.com/ale-ehp/eduke32-metal/issues/29) | Check E2L2, E2L4 and E2L5 in both ANGLE paths. Look through the E1L6 window in sector 371 and compare with Classic. | Clouds retain their detail. The orange sky and the row of palms are visible in E1L6. |
| [Shadow Warrior](https://github.com/ale-ehp/eduke32-metal/issues/30) | In *Master Leep’s Temple*, inspect the courtyard from the start and again after 40 simulation steps with the horizon raised by 48. | The mountains appear above the wall in both views. |

The earlier development sweep on [PR #25](https://github.com/ale-ehp/eduke32-metal/pull/25) included 133 EDuke32 levels and variants across Duke 3D Shareware, Atomic, Platoon, Retaliation, Ion Fury, Arrange Mode and Aftershock, plus all four VoidSW shareware levels. The 407 runs yield 1,628 readbacks. These are sampled views. A full playthrough can expose additional issues.

All 407 runs returned to the starting image byte for byte. The number of runs with an `ERROR|` entry fell from 24 on ea39d2b to zero. The game files were unchanged. Script warnings remain visible.

* [Ion Fury rotators](https://github.com/ale-ehp/eduke32-metal/issues/33) affect campaign levels 12 and 14, Arrange 4, 12 and 14, and Aftershock 9 and 11. Expect one informational message per launch. EDuke32 leaves the unpaired marker inactive and registers a rotating bridge only after finding a pivot. The exception checks the original map identity and marker. An unknown orphan still produces a mapping error.
* [Platoon E2L1](https://github.com/ale-ehp/eduke32-metal/issues/34) uses `NOMIDI.mid` for silence. With `PLATOON.GAM`, the engine stops the previous track if normal lookup finds neither the file nor a replacement. Other missing tracks still produce errors. The command-line flags `-ns` and `-nm` take effect after the last settings load.

### Exact return frames

Build the [QA engines](BUILD.md#build-the-qa-engines) first. Then run `python3 -B scripts/qa-metal-returns.py /path/to/data`. The 14 cases cover repeatable rendering, the [Shadow Warrior status-bar border](https://github.com/ale-ehp/eduke32-metal/issues/31) and [Polymer voxels](https://github.com/ale-ehp/eduke32-metal/issues/39). Use the following local data directories.

| Directory | Files | Profiles |
| --- | --- | --- |
| `sw/` | `SW.GRP` and `SW.RTS` from Shadow Warrior shareware | Polymost ANGLE and Polymer in levels 1–4 |
| `atomic/` | `duke3d.grp`, `PLATOON.GRP`, `PLATOON.GAM` | Polymer in Platoon E1L2 |
| `fury/` | `fury.grp` and `fury.grpinfo` with Aftershock | Native Polymost filters 0 and 5, plus Polymer in Not From These Parts and The Washington Institute |

The runner compiles camera and readback probes in a temporary directory, linking the existing renderer objects. Each case uses a fresh hidden profile and captures four 3840 × 2160 images offscreen. Each test requires three distinct images. The camera visits three positions except during the voxel toggle check. The fourth pose must match the first and all 33,177,600 bytes must agree, including alpha. The runner prints a digest for each successful return and removes its temporary files.

In The Washington Institute, the camera faces two medkits. The runner captures them with voxels enabled and disabled at the same position, switches voxels back on, looks at a fire hydrant and returns to the medkits. It checks mesh generation, a visible difference in the medkits and exact restoration with texture filters 0 and 5.

Shadow Warrior draws the tiled strips on both sides of the status bar before the 3D view. A full-screen clear can erase both strips and still produce identical return frames. At 4K the runner samples a row inside each 480-pixel strip and rejects a uniform color on either side. For a manual check, look for the tiles at both bottom corners with the default status bar.

The Aftershock script draws the background in `EVENT_DISPLAYROOMS`. Apply its fixed camera before the event and again before drawing the main world. Applying the camera only after the event lets the background use a different view. The camera override is confined to the test probe. Relative turns are applied once.

### Startup and Polymer lighting across launches

Add Duke 3D Shareware at `duke/DUKE3D.GRP` and use the Ion Fury installation with Arrange Mode and Aftershock. Run the extended checks with the same data directory.

```sh
python3 -B scripts/qa-metal-returns.py /path/to/data --engine-checks
```

In addition to the 14 return cases, the runner crosses the portal in The Washington Institute, checks the eight startup cases above, visits the Atomic E2L7 mirrors in both orders and launches each of the ten [lighting cases](https://github.com/ale-ehp/eduke32-metal/issues/32) four times. Compare all three views across launches. Offscreen renderer comparisons derive flicker from the sprite and simulation tick. Ordinary gameplay keeps its random flicker.

In a separate 80-launch check with lights on and off, 26 of 30 lit views varied across launches on ea39d2b. All 30 repeated exactly after the change. With lighting disabled, all 30 repeated in both builds. In E2L7, switching the mirror order previously changed 41 pixels. Polymer now checks whether a light reached the sector before applying it to a wall or floor sprite drawn later. The two visit orders agree with lighting enabled, including when using VBOs.

### Playable Ion Fury tour

Use the directory containing the installed Aftershock edition of `fury.grp` and its matching `fury.grpinfo`. The launcher gets a separate profile under `dist/ion-tour/`. The script adds a temporary CON module on the command line and leaves the game files unchanged. Each play session keeps its own saves.

```sh
python3 -B scripts/ion-fury-tour.py --engine "dist/EDuke32 Metal Beta.app" --data /path/to/data/fury
python3 -B scripts/ion-fury-tour.py --status
python3 -B scripts/ion-fury-tour.py --jump 11
```

The visible tour runs in a 1600 × 900 window with music disabled. It starts with native Polymost. Use `--renderer polymer --start 11` to investigate The Washington Institute. The default `--seconds 20` counts 600 simulation ticks in single player. Esc pauses the tour throughout the menu. Page Up and Page Down go back and forward. A direct jump waits until gameplay resumes. The 28 campaign maps precede the 16 Aftershock maps, including Finito at slot 44. After the last interval the game remains open.

The tour enables voxel replacements and shows the active renderer on each map. Press U during play to display it again. In the temporary tour profile this key no longer cycles video modes. Switching to a different renderer in the menu suspends the timer and jumps until you restore the selected mode.

Use `--start 9 --renderer polymost --god` to start at D.C. Meltdown with god mode. The tour enables it on each level entry and displays a confirmation when the game reports it active. Omit `--god` for normal damage.

If you walk back into an earlier sector, you can play there for the rest of the current interval. For example, taking the exit from slot 10 to slot 9 leaves you in D.C. Meltdown until the timer advances to slot 11. Entering the next scheduled map early starts its full interval immediately. A tour jump clears any unfinished transfer so the next map can accept movement.

Tour jumps clear the previous map's wall origins and sector flags. Ion Fury then initializes the new map or restores its saved state on a return visit. Start a fresh tour to use this fix. Older tour saves can already contain coordinates from another map.

Use `--engine ./eduke32-qa --check` with the same data directory for a hidden, silent test of the menu pause, an accelerated tour and a direct jump. On first entry to each of the 44 maps, the test compares every cached wall origin with the loaded wall coordinates before moving sectors activate. It also simulates the exit from Nukage Nightmare to D.C. Meltdown and checks that you can move there and in The Washington Institute. It also checks the renderer reported at every entry. The separate backend check requires a direct Metal frame for native Polymost or Polymer initialization for Polymer. On my M4 Pro, the local data generated 260 voxel meshes at startup. The count covers the session. I use the [medkit test](#polymer-voxel-check) to check visible replacements. Include `--renderer polymer` to test Polymer. With `--god` it checks the confirmation on all 44 maps. The test removes its own profiles and leaves the visible session alone.

## 0.1.20 Beta

### Native UHD and background audio

The native Polymost renderer can draw directly into the Metal drawable when both sizes are 3840 × 2160 and VSync or a frame limit is active. It keeps the existing compositor for scaling, letterboxing and uncapped play with VSync off. Save thumbnails still use a private render target. The [background checks](BUILD.md#run-checks-in-the-background) also exercise the new audio guard.

### Local comparison

Apple M4 Pro, macOS 27.2.1, hidden 3840 × 2160 windows, five seconds of movement after warmup. Each pair uses the same scene on the published 0.1.19 app and the signed candidate. The GPU column measures median command-buffer duration. P95 measures the gaps between GPU completions. All times are in milliseconds.

| Scene | Pacing | GPU duration, published → candidate | P95 gap, published → candidate |
| --- | --- | ---: | ---: |
| Duke shareware E1L1 | 120 FPS cap | 2.602 → 2.204 | 8.483 → 8.437 |
| Duke shareware E1L1 | VSync | 2.614 → 2.209 | 9.399 → 9.299 |
| Aftershock save | 120 FPS cap | 5.457 → 5.123 | 9.202 → 9.065 |
| Aftershock save | VSync | 5.524 → 5.138 | 9.256 → 9.155 |

Throughput remained near 120 GPU completions per second. Individual frames varied. For example, the Aftershock run with a 120 cap had a higher P95 command duration (6.156 → 6.531 ms) despite the lower median. Hidden windows returned no presentation timestamps. Visible frame pacing remains open in [#13](https://github.com/ale-ehp/eduke32-metal/issues/13).

An earlier experiment also bypassed the compositor with `r_maxfps 0` and VSync off. Two hidden Duke runs recorded 25.252 and 21.949 ms gaps with long waits for a drawable. The candidate keeps that mode on the original path. Moving drawable acquisition later during scaled rendering also gave mixed results and was left out.

### With the engine limiter disabled

The previous QA default wrote `r_maxfps 0`, which EDuke32 maps to 1,000 FPS. The new default writes `r_maxfps -2` to skip the limiter. Nine hidden runs of the signed candidate confirmed `r_maxfps -2`, `r_vsync 0` and Metal display synchronization off. All nine recorded 599 GPU completions in five seconds (119.8 per second). The table shows the range of per-run medians across three 3840 × 2160 runs per scene.

| Scene | GPU work (ms) | Wait for `nextDrawable` (ms) |
| --- | ---: | ---: |
| Duke shareware E1L1 | 2.611–2.617 | 7.960–7.964 |
| Aftershock save | 5.428–5.527 | 4.560–4.561 |

The other runs covered a second Aftershock save at 3840 × 2160, Duke at 960 × 540 and Aftershock at 1720 × 1440. All used a 4K internal target. Waiting for the next drawable took 89.9–98.3% of CPU encoding time. No presentation timestamps were available, so the display frame rate remains unknown.

### Offscreen 4K throughput

On the same Apple M4 Pro, one hidden drawable run and three [offscreen runs](BUILD.md#measure-offscreen-throughput) per scene used the same locally built executable. Each run used a three-second warmup and five seconds of scripted motion. Internal and output dimensions were both 3840 × 2160. All runs used `r_maxfps -2`, `r_vsync 0` and the UHD compositor.

| Scene | Hidden drawable, GPU frames/s | Offscreen median, GPU frames/s | Offscreen range, GPU frames/s |
| --- | ---: | ---: | ---: |
| Duke shareware E1L1 | 119.4 | 1,714.2 | 1,712.0–1,718.0 |
| Aftershock save A | 119.8 | 312.8 | 312.2–315.4 |
| Aftershock save B | 119.8 | 323.8 | 323.4–326.2 |

Offscreen runs recorded zero time in `nextDrawable`, consecutive completed frame IDs and no presentation callbacks. Completions can overlap work on other frames. These rates measure throughput with private output textures. They do not predict visible FPS. The hidden Duke control recorded a 21.644 ms gap with a 24.131 ms drawable wait on the associated frame. [Issue #13](https://github.com/ale-ehp/eduke32-metal/issues/13) remains open.

A separate diagnostic build compared the private output against the UHD source twice per scene during movement. All 8,294,400 RGB pixels matched in each sample. More than six million pixels changed between samples in every scene. The table excludes runs with diagnostic readbacks.

### Three renderers at 4K

The [renderer comparison](BUILD.md#compare-classic-polymost-and-polymer) used one local Apple M4 Pro build and 27 hidden runs at 3840 × 2160. Values are median offscreen frames per second over three runs per cell. The order of the three renderers rotated between runs. Each scene used the same starting position and timed input sequence. The exact final camera position varied slightly with frame timing.

| Scene | Classic 8-bit | Polymost, native Metal | Polymer, ANGLE Metal |
| --- | ---: | ---: | ---: |
| Duke shareware E1L1 | 170.8 | 1,715.2 | 992.4 |
| Aftershock save A | 53.8 | 292.8 | 94.5 |
| Aftershock save B | 53.6 | 302.4 | 97.9 |

These are whole-frame rates. The clock starts after warmup and a GPU wait, then stops once the GPU finishes the last frame of the five-second route. Classic includes CPU rasterization and palette conversion. Polymost includes the 4K compositor and Polymer includes the UHD blit. The display, VSync and the engine frame limiter were out of the timing path. The earlier Polymost-only table counted GPU callbacks inside a fixed interval during a separate set of runs.

A separate diagnostic build read the 4K output before and after the movement in each of the nine combinations. Over seven million RGB pixels changed in each pair. The readbacks ran outside the timed suite.

### Renderer optimizations after a4d2f71

The comparison above is the baseline. I repeated the 27 uncapped, offscreen runs on the same M4 Pro with the optimized engine. Each cell gives the median FPS before and after the change. Percentages use unrounded medians.

| Scene | Classic 8-bit | Polymost, native Metal | Polymer, ANGLE Metal |
| --- | ---: | ---: | ---: |
| Duke E1L1 | 170.8 → 172.5 (+1.0%) | 1,715.2 → 1,720.2 (+0.3%) | 992.4 → 1,010.0 (+1.8%) |
| Aftershock A | 53.8 → 57.9 (+7.6%) | 292.8 → 347.1 (+18.5%) | 94.5 → 102.4 (+8.3%) |
| Aftershock B | 53.6 → 57.8 (+7.9%) | 302.4 → 363.8 (+20.3%) | 97.9 → 105.4 (+7.7%) |

Classic now computes the texture height once per translucent column and reuses palette pointers. Native Polymost skips OpenGL texture and sampler setup for Metal fans, reuses shared vertices and assigns material IDs during geometry submission. Polymer on ANGLE Metal remembers which planes it has already checked for large lights. It clears this cache on light removal, slot reuse and map reset.

Separate diagnostic builds advanced the simulation by 90 ticks and compared 4K color output at two camera angles in each scene. All 18 pairs matched byte for byte within their respective renderer. These checks cover fixed views. The throughput tests exclude display waits, so they cannot predict visible frame pacing.

### Correctness checks

- A temporary diagnostic build drew the same captured commands twice, with the old and new paths, before advancing simulation. All 21 pairs of color, UHD source and depth files matched byte for byte across seven scenes and sizes. Comparing separate launches can include animation differences.
- The runner selected the software mixer clock on the signed 0.1.19 app. The updated engine also selected it when launched hidden without the runner’s audio environment variable. The tests observed no CoreAudio output opening and did not exercise audible playback.
- Seventeen offline tests covered renderer selection and measurements, offscreen capture validation, frame limit and VSync settings, process options, complete 4K readbacks, audio checks, older CSVs, absent callbacks, invalid timestamps and gaps in the callback sequence.

## 0.1.19 Beta

Tested locally on an Apple M4 Pro. The [build guide](BUILD.md#run-checks-in-the-background) includes the commands for silent checks with fresh profiles.

### Settings and rendering

- **VoidSW** — Five temporary profiles covered default, custom, zero and out-of-range settings with Polymost and Polymer. A local probe redrew each mouse and volume slider five times, moved the mouse slider by one step, saved and restarted. A gain of 25 stayed at 25 during redraw. With only effects volume 77 set, music stayed at 128 and reverse stereo stayed off. Audio playback and physical mouse movement were outside this test.
- **Video modes** — A local probe called the same apply function as the in-game video menu. Each sequence used native Polymost, Polymer, Classic and Polymost ANGLE at 1024×768 with 4K enabled. It returned to native Polymost at 960×540, disabled 4K at 1024×768 and switched to Polymer, Polymost ANGLE and Classic. It then enabled 4K at 960×540, switched through Polymer and both Polymost paths at 1104×900 and returned to 1024×768. The 1104×621 image leaves an odd number of rows for the letterbox bars.
- **Checks** — The probe checked renderer selection, internal resolution and the mapped top-left, centre and bottom-right positions. The final sequence ran three times each in Duke shareware E1L1 and a local Aftershock save with ANGLE validation enabled. All 84 mode changes and 60 viewport checks completed with the window hidden. This covers simulated coordinates. Visual parity and physical clicks need separate checks.
- **Packaged app** — The mirror and replacement fixtures produced complete 1024×768 and 960×540 captures. Duke and Aftershock each completed a five-second motion test. The app signature and all eight runtime files passed verification again after ZIP extraction.

### Aftershock loading and presentation

These earlier fullscreen comparisons used the same save on a 120 Hz display, native Polymost, a 3840×2160 target and a 1720×1440 drawable. Each run used a fresh profile and five seconds of motion after warmup. The development build measurements predate the final GL4ES and background QA changes. The cache column measures the engine's texture loading phase only.

| Pacing | Cache time in ms, 0.1.18 → development build | Completed GPU frames/s, 0.1.18 → development build | Metal presentation P95 in ms, 0.1.18 → development build |
| --- | ---: | ---: | ---: |
| VSync off, uncapped | 168 → 142 | 118.4 → 116.8 | 10.192 → 10.083 |
| VSync off, cap 120 | 154 → 131 | 113.6 → 113.2 | 10.367 → 10.258 |
| VSync on, uncapped, run 1 | 18,302 → 260 | 59.8 → 59.8 | 16.669 → 16.669 |
| VSync on, uncapped, run 2 | 18,296 → 96 | 59.8 → 59.8 | 16.669 → 16.669 |

The large change was in synchronized loading. Limiting progress redraws gives the loader time to process tiles between presentations. These short runs show no sustained gameplay FPS gain. Median time in `nextDrawable` was 4.631 ms uncapped, 3.332 ms at the 120 cap and 11.117–11.413 ms with VSync. The CSV separates that wait from frame-slot reuse and GPU work. Metal presentation timestamps describe drawable presentation. Physical panel scanout was not measured.

See the [QA tracker](https://github.com/ale-ehp/eduke32-metal/issues/1) and the [open frame pacing investigation](https://github.com/ale-ehp/eduke32-metal/issues/13).

## Earlier releases

The engine and bundled port checks used **0.1.15**, based on EDuke32 r10673-0baaeaab4. The tested build is available as a [GitHub prerelease](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.15-beta). Earlier checks used 0.1.12. The Polymer rendering evaluation used local development builds based on 0.1.15.

Each of the 12 entries in the gameplay and DOSBox tables had one completed movement pass of roughly 63–88 seconds after level entry. The recorded passes include walking, turns, and a return to the menu where available. Measurements were visual and windowed. Some isolated runs used invulnerability or no enemies to avoid respawns. The coverage is limited to the routes shown.

### 0.1.18 Shadow Warrior Polymer

Repeated in-game switches between Polymost, Polymer, and Classic in *Seppuku Station*. Enabled Polymer from the Screen Menu in *Zilla Construction* and started *Master Leep's Temple* using a profile with Polymer enabled. Checked mouse look and firing from a new profile with the mouse sensitivity setting omitted. These tests used Shadow Warrior Shareware 1.2 on an M4 Pro.

### 0.1.17 Aftershock wall sprites

The layered billboard in *Five Finger Discount* was checked from two camera positions in native Metal Polymost and Polymer (ANGLE Metal). Both renderers kept the artwork visible over its backing without flicker. The indexed voxel freight-lift switch in *Cultural Divide* was also rechecked in native Metal Polymost.

### 0.1.16 Ion Fury and Aftershock

| Campaign | Levels | Coverage |
| --- | --- | --- |
| Ion Fury | Cultural Divide, Reformation Plaza, Abandonment Issues | Completed a route through each level and confirmed all three transitions. Checks included the canyon, freight lift, arena, and an intersecting sector contour. |
| Aftershock | Wasted Potential, Urban Removal, Five Finger Discount | Completed a route through each level and confirmed all three transitions. Checks included emissive signs, a translucent street scene, and stacked exit sectors. |

The route tests ran on an M4 Pro at 1280 × 720, with a 120 FPS cap, god mode, and noclip for some passages. Each level had comparisons in Classic, native Metal Polymost, and Polymer. The full arena waves in Reformation Plaza and the complete key sequence in Abandonment Issues remain open.

Targeted regression checks also covered the outdoor scripted sky and repeated renderer changes in D.C. Meltdown, intersecting floor edges and the buffer-storage fallback in Fan Service, and translucent fog and an indexed voxel switch in Cultural Divide. The 0.1.16 package includes the [Aftershock wall, fence, and ANGLE geometry fix](https://github.com/ale-ehp/eduke32-metal/issues/8). Per-texel palette effects on true-color KV6 voxels still differ from OpenGL. Ion Fury uses indexed voxels.

### 0.1.15 engine and bundled port

| Content | Path | Active play | Route / result |
| --- | --- | ---: | --- |
| Duke Nukem 3D Shareware | EDuke32, Polymost MSL | 72.6 s | Hollywood Holocaust, four rooftop sectors, grating and skyline. Street route remains untested in this pass. |
| Platoon | EDuke32, Polymost ANGLE Metal | 67.6 s | Alpha Bravo, two sectors in the first building. The vehicle and ground were visible from the saved window view in a separate check. |
| Retaliation | EDuke32, Polymost ANGLE Metal | 67.8 s | User map, entrance, alley, vehicle and connecting passages. Enemies disabled for the final pass. |
| Shadow Warrior Shareware 1.2 | VoidSW, Polymost ANGLE Metal | 73.1 s | Seppuku Station, dojo, street and facades. Invulnerability used in the test profile. |

No obvious render corruption in the sampled sections and menus of these four runs. Retaliation and Platoon are custom Duke content. Shadow Warrior uses the separate VoidSW executable bundled with 0.1.15.

### Separate DOSBox Staging checks

| Content | Active play | Route / result |
| --- | ---: | --- |
| Ken-Build | 87.0 s | NUKELAND demo map, initial room and blue area. |
| Witchaven demo | 62.9 s | First-level passages and menu. Dark areas limit visual coverage. |
| Redneck Rampage demo | 78.3 s | Road and fences. Enemies disabled in the test profile. |
| TekWar demo | 83.8 s | City, lit platforms and corridors, then menu. A different route briefly showed black world rendering with the HUD still visible. |
| Rise of the Triad shareware | 83.2 s | The HUNT Begins area 1, doors and structures. Temporary invulnerability at the start. |
| Blood 1.11 shareware | 88.1 s | Cradle to Grave, starting pit and nearby stone passage. Enemies and attract demos disabled. |
| PowerSlave demo | 70.1 s | Starting corridor, stone passages and open courtyard. |
| Exhumed demo | 70.2 s | Starting corridor and courtyard, then back toward the structure. |

DOSBox results cover the original DOS executables. They do not establish EDuke32 Metal compatibility. Previous loader checks also verified that Blood and Cryptic Passage data and the ROTT map/WAD formats require their own ports.

### Earlier verification

The public 0.1.12 work covered Duke shareware, Ion Fury: Aftershock gameplay, renderer selection, and windowed and fullscreen presentation, including the 16:9 4K rendering mode. Aftershock did not run as part of this 0.1.15 timed suite.

### Polymer rendering on Metal

The public beta uses **Polymer (ANGLE Metal)** for dynamic lighting. GL4ES and ANGLE translate Polymer’s OpenGL draw calls into Metal work. I also built a direct Metal Polymer prototype that submits level geometry, indexed ART textures, and point-light passes to Metal. GPU captures confirmed direct draws for the tested scene, and the timed direct runs recorded zero ANGLE draw calls. Polymost has its own native Metal renderer in the public beta.

The same development build ran both renderers in Duke Nukem 3D Shareware E1L1 on an Apple silicon Mac, with a 3840×2160 render target, fullscreen output, and VSync disabled. Each timed run followed the same scripted movement route and used the same point light. I instrumented presentation separately to measure the cadence reported by macOS.

| Metric | GL4ES / ANGLE Metal | Direct Metal Polymer prototype |
| --- | ---: | ---: |
| Engine frame submissions per second in the 5-second run | 397.6 | 225.2–228.4 across two runs |
| Nonzero Metal presentation timestamps in a separate 5-second run | 1,108 | 1,144 |
| 95th-percentile time between those presentation timestamps | 6.23 ms | 6.29 ms |

ANGLE’s fences confirmed that the submitted GPU work reached completion. The monitor was configured at 120 Hz. The timestamp counts describe presentation events reported by Metal. Panel scanout and input-to-display latency would require separate measurements. [Apple’s presentation timestamp reference](https://developer.apple.com/documentation/metal/mtldrawable/presentedtime?changes=_7_1)

On the direct path, acquiring a drawable took about 3.5 ms at the median. Acquiring it later, committing the 4K scene earlier, and moving presentation to a separate thread produced similar frame rates. In a separate diagnostic, Metal completed about 217 frames per second even when GPU work consisted of clearing and compositing. Median GPU time was 0.87 ms and the drawable wait persisted. Under this presentation configuration, reducing scene shading alone failed to increase throughput. [Apple’s drawable acquisition reference](https://developer.apple.com/documentation/quartzcore/cametallayer/nextdrawable%28%29?changes=_2_2&language=objc)

I also tested an optimization that removes redundant depth writes from additive light passes. Rendering identical input with the two versions gave byte-identical 4K RGB output and hardware depth in two fixed scenes. In the heavier scene it reduced the 95th-percentile GPU time from 4.63 ms to 3.61 ms, while completed frames per second fell from 227.4 to 223.0.

The prototype stayed below the 240-frame/s target in this workload and remains experimental.

## Limitations and follow-up

- Native Polymost uses original ART and voxel data. Use Polymost ANGLE for replacement textures and MD2/MD3 models. Indexed ART on the compatibility path still needs additional palette and transparency checks.
- Fullscreen uses the desktop’s logical resolution. The optional 3840 × 2160 target scales to the drawable. Offscreen throughput cannot establish visible frame pacing.
- The [M3 checks](#macbook-air-m3) cover Ion Fury. [Issue #7](https://github.com/ale-ehp/eduke32-metal/issues/7) tracks the remaining Finder, Duke Nukem 3D, audio and input checks on a second Mac. [Report an issue](https://github.com/ale-ehp/eduke32-metal/issues/new?template=bug.yml)
- The separate DOSBox results do not establish native support for those titles.

### Related issues

- [#2](https://github.com/ale-ehp/eduke32-metal/issues/2) — Indexed ART on ANGLE and remaining palette and transparency verification
- [#3](https://github.com/ale-ehp/eduke32-metal/issues/3) — Native Metal sky clipping, fix verified in 0.1.15
- [#4](https://github.com/ale-ehp/eduke32-metal/issues/4) — Historical Save Game overlay regression, local checks passed
- [#5](https://github.com/ale-ehp/eduke32-metal/issues/5) — Separate TekWar DOSBox observation
- [#6](https://github.com/ale-ehp/eduke32-metal/issues/6) — Native renderer compatibility coverage for advanced mod content
- [#7](https://github.com/ale-ehp/eduke32-metal/issues/7) — Clean Mac acceptance checks
