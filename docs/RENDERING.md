# Rendering on Apple silicon

By the time Polymost submits a polygon, EDuke32 has already clipped and ordered the walls. I replaced the draw call there and kept the visibility code. Polymer builds shader programs from material and light flags at runtime. I kept its GL state and shader code together and used GL4ES and ANGLE to reach Metal.

The original walkthrough links to [0.1.21](https://github.com/ale-ehp/eduke32-metal/tree/v0.1.21-beta), the build I used to [time both Polymost paths](TESTING.md#native-polymost-and-angle). For 0.1.22 I repeated the [fixed camera comparisons](TESTING.md#native-metal-draw-counts) with the [QA engines](BUILD.md#build-the-qa-engines). The [wall](#vertical-wall-junctions), [map buffer](#polymer-map-updates) and [voxel resource](#reusing-a-voxel-in-another-renderer) changes link to 0.1.24.

[Classic columns](#classic-translucent-columns) · [Polymost visibility](#polymost-visibility) · [Draw batching](#batching-without-reordering) · [ART filtering](#indexed-art-and-texture-filtering) · [GPU memory](#apple-gpu-memory-and-synchronization) · [GL4ES and ANGLE](#polymer-on-the-compatibility-path) · [Renderer diagnostics](#identifying-the-active-renderer) · [Portals](#projecting-a-sector-opening) · [Voxels](#ion-fury-voxel-meshes-and-light-passes)

## Where the frame starts

In `G_DrawRooms` the game [passes the camera pose](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/duke3d/src/game.cpp#L1205-L1216) to [`renderDrawRoomsQ16`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/engine.cpp#L9479-L9486). This includes the eye position, sector number, Q16 angle and horizon. A full turn is 2,048 BUILD angle units. The engine [selects the renderer](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/engine.cpp#L9619-L9667). The game animates visible sprites before `renderDrawMasks`. [`G_DisplayRest` and `videoNextPage`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/duke3d/src/game.cpp#L6618-L6637) follow the world draw.

| Mode | Work on the arm64 CPU | Path to the screen |
| --- | --- | --- |
| Classic | Rasterize walls, planes and sprites into an 8-bit indexed framebuffer | [`glsurface_blitBuffer`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/sdlayer.cpp#L2297-L2335) presents the software image through the compatibility context |
| Native Polymost | Determine visibility, clip polygons, transform and expand vertices, group draw records | Metal command queue, MSL vertex and fragment functions, `CAMetalLayer` |
| Polymost ANGLE | Use Polymost’s OpenGL submission path, including model and texture replacements | GL4ES → OpenGL ES → ANGLE Metal |
| Polymer | Traverse sectors, prepare surfaces and select lights for material passes | GL4ES → OpenGL ES → ANGLE Metal |

VoidSW uses the compatibility path for both hardware renderers. Native Polymost is available in EDuke32.

## Classic translucent columns

On arm64, [`tvlineasm1` and `tvlineasm2`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/a-c.cpp#L460-L548) are C++ routines. Each step down the screen advances an unsigned 32-bit texture coordinate `v`. For a texture of height `H`, [`ourmulscale32`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/a-c.cpp#L123-L126) takes the upper half of the 64-bit product.

```text
row = floor(v × H / 2³²)
```

For `H = 2ᵏ` this gives the same row as shifting right by `32 − k` bits. I [moved the height calculation outside the pixel loop](https://github.com/ale-ehp/eduke32-metal/commit/58d7b4fb280de0200cb6b9ae80d286e6c0b11876) so a single sampling rule covers arbitrary heights. At `v = 0xC0000000` the sampler reads row 96 of a 128-pixel column or row 75 of a 100-pixel column.

In my arm64 build, Clang emitted `umull` followed by `lsr #32` in `tvlineasm1`. A texel of 255 leaves the destination unchanged. Otherwise the shaded source index and destination index form the two bytes of a lookup into the translucency table. Reverse translucency swaps the two byte positions.

## Polymost visibility

A BUILD sector has a floor, a ceiling and loops of directed walls. `wall[i].point2` gives the next endpoint. A nonnegative `nextsector` connects the edge to a neighboring sector. Whether the camera can see through the opening also depends on the floors, ceilings and the part of the screen still visible.

1. [`polymost_scansector`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost.cpp#L6739-L6893) visits sectors, collects sprites and projects front-facing wall segments. It marks visited sectors in `gotsector`. Consecutive scans form a *bunch* until their wall endpoints stop connecting or their projected x intervals overlap.
2. [`polymost_bunchfront`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost.cpp#L6714-L6737) compares bunches where their x intervals overlap. [The selection loop](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost.cpp#L7278-L7342) rechecks candidates when the frontmost one changes. Sorting by the distance to each wall’s midpoint would lose that ordering for long, oblique walls.
3. [`polymost_domost`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost.cpp#L4073-L4170) maintains the upper and lower boundaries of the remaining visible strips. At the end of `polymost_drawalls`, [a visible opening can trigger another sector scan](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost.cpp#L6706-L6712).

That work belongs to EDuke32. I intercept the resulting [polygon fan](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost.cpp#L3595-L3637) together with its matrices, viewport, tile and render state. Polymost depends on submission order. Opaque room geometry writes depth using `Always`. Masked walls and sprites can then test against it with `LessEqual`.

## Vertex data and draw submission

[`submitGeometry`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L1395-L1462) uses [four-lane Arm SIMD instructions](BUILD.md#inspect-the-simd-transform) on the CPU. With the optional rotation `R` set to the identity when absent, the transform is

```text
clip = projection × (modelView × R) × (x, y, z, 1)
clip.z = (clip.z + clip.w) / 2
viewportY = captureHeight - glY - viewportHeight
```

The depth conversion maps the OpenGL interval `[−w, w]` to Metal’s `[0, w]` before perspective division. The original source z travels separately for the visibility calculation in the fragment shader. The MSL vertex function reads the clip position directly, so it has no model or projection matrices to multiply.

Each vertex occupies **32 bytes**. The first `float4` holds clip coordinates. The second holds `u`, `v`, source z and a material index for batched geometry. A fan of `n` inputs needs `n` transforms and emits `3(n − 2)` vertices. The indexed voxel path recognizes two triangles sharing a diagonal and transforms four corners for six output vertices.

### Batching without reordering

[The batch vertex function](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L367-L396) passes a flat material index to the fragment shader. Each [64-byte entry](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L83-L94) contains three `float4` values, two texture indices and padding. A Tier 2 argument buffer holds up to 512 tile textures and 64 palette textures. [`useResource`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L901-L919) declares the indirect texture reads to Metal, following Apple’s [argument buffer residency rules](https://developer.apple.com/documentation/metal/tracking-the-resource-residency-of-argument-buffers).

I [scan the draw list once](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L968-L1056). The next vertex range must be contiguous. Its viewport, depth test, depth writes, depth clamp, comparison mode, culling, mirror phase, color writes, blending and active blend factors must agree. Changing any of those starts a new draw. A tile change alone only changes the material index. This costs `O(D)` for grouping `D` records and preserves the order of translucent surfaces.

[The fallback](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L803-L837) binds individual textures and material values if the tables exceed their limits or the argument and material buffers are unavailable. To force individual draws for comparison, I set `EDUKE32_METAL_UNBATCHED=1` before [pipeline initialization](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L566-L583). In 0.1.22 [only the QA build reads this variable](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.22-beta/source/build/src/polymost_metal.mm#L616-L620).

In the [Aftershock A view](TESTING.md#native-metal-draw-counts), 2,301 records became 510 scene draws. Both paths still submitted 302,075 triangles. That is `302,075 × 3 × 32 = 28,999,200` bytes of vertex data per frame. Batching added `2,301 × 64 = 147,264` bytes of material records. The savings are in draw calls and state binding. The renderer still copies the expanded vertices and shades the same scene.

## Indexed ART and texture filtering

BUILD stores an 8-bit ART tile by columns. I [upload it](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L658-L711) as an `R8Uint` texture of size `height × width` and swap u and v in the shader. Voxel atlases keep their packed rows in `RGBA8Uint`. The first use of a resource in a frame checks its cached bytes. Changed data gets a new texture so a previous frame can finish sampling the old one.

[`makePalette`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L424-L436) expands a shade table to a 256-column `RGBA8Unorm` texture. For palette index `i` and row `r`, the RGB entry is `basePalette[shadeTable[256r + i]]`, treating the base palette as triplets.

[`shadeRoom`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L316-L353) has two independent interpolations. The first varies the palette shade with distance. Write `N` for the row count, `t` for the shade interpolation flag and `z` for the interpolated source depth.

```text
s = clamp(shade + clamp(visibility × z − 0.5 × t, 0, N), 0, N − 1)
r = floor(s)
C(i) = mix(palette[r, i], palette[min(r + 1, N − 1), i], fract(s) × t)
```

The second interpolation is spatial. A palette index has no linear relationship to RGB. [`filteredArt`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L284-L314) computes four weights around `uv × size − 0.5`, resolves each valid index to `C(i)`, then averages colors. Wrap and clamp apply independently to each axis.

For example, at fractional coordinates `(¼, ¼)` the weights are `(9, 3, 3, 1) / 16`. If the third texel is transparent (index 255), the surviving weights are `(9, 3, 0, 1) / 13`. If the **nearest** texel is transparent, the shader discards the fragment before filtering. The mask keeps its original silhouette. The native ART shader selects this four-tap path from the [magnification filter](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L899-L902) and reads mip level zero.

## Apple GPU memory and synchronization

On my M4 Pro with 24 GiB of memory the probe reported `unified=1 tier2=1 memorylessDepth=1`. Apple documents the distinction between [shared, private and memoryless storage](https://developer.apple.com/documentation/metal/choosing-a-resource-storage-mode-for-apple-gpus).

| Resource | Storage and lifetime |
| --- | --- |
| Vertices, materials and argument buffer | CPU-writable `Shared` buffers in a [three-slot ring](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L775-L837). The CPU still copies the expanded vertices into the current slot. |
| UHD color, when compositing | `Private` BGRA8Unorm. The scene writes it and the compositor samples it. |
| Depth and optional mirror stencil | [`Memoryless` with a `Private` fallback](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L456-L468). Each encoder clears them at entry and sets the store action to `DontCare`. |

Unified memory lets both processors address the shared buffers. It still matters **when** each processor accesses them. Each slot retains its last command buffer. Before overwriting a slot, the CPU waits if that command buffer has yet to complete. The [slot count](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L114-L160) governs buffer reuse independently of the layer’s drawable pool. See Apple’s [CPU/GPU synchronization example](https://developer.apple.com/documentation/metal/synchronizing-cpu-and-gpu-work).

Apple GPUs [render in tiles](https://developer.apple.com/documentation/metal/tailor-your-apps-for-apple-gpus-and-tile-based-deferred-rendering). A pass-local depth attachment can stay in tile memory. At 3840 × 2160, one full `Depth32Float` image represents 33,177,600 bytes (31.64 MiB). That is the logical image size. Measuring external memory traffic would require GPU counters.

### Mirrors and presentation

A [stencil mask](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L625-L654) writes reference 1 with color writes off. Reflected geometry passes where stencil equals 1. For the main camera I [start a new encoder](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L936-L955), reload the color attachment, clear depth to 1 and detach stencil. Keeping the reflected depth would occlude parts of the main room.

At [one-to-one UHD with pacing](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L735-L773), the scene can draw straight into the drawable. With a different drawable size or uncapped, unsynchronized UHD output, a [fullscreen triangle](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L1128-L1145) samples the private color texture. The centered viewport is `16k × 9k`, with `k = min(floor(width/16), floor(height/9))`.

[`nextDrawable`](https://developer.apple.com/documentation/quartzcore/cametallayer/nextdrawable%28%29) can block. The [timing code](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymost_metal.mm#L1185-L1221) records that wait and the slot wait inside CPU encoding time. Command buffer start and end timestamps describe GPU execution. The drawable’s presentation callback measures a different event. The offscreen probe replaces the drawable with a texture and cannot measure display pacing.

## Polymer on the compatibility path

ANGLE accepts OpenGL ES commands. Polymer still uses a desktop GL matrix stack, client arrays and GLSL sources assembled at runtime. GL4ES supplies those entry points and adapts the shader source. Keeping that interface let me test the voxel draw [on desktop OpenGL](UPSTREAM-PROPOSAL.md#desktop-gl-control) independently of both translation layers.

In [`makeContext`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/metal_backend.mm#L159-L229) I set `EGL_PLATFORM_ANGLE_TYPE_ANGLE` to `EGL_PLATFORM_ANGLE_TYPE_METAL_ANGLE` in the call to `eglGetPlatformDisplayEXT`, request an OpenGL ES 3 context and check that `GL_RENDERER` contains `Metal`. I then give GL4ES a function that resolves OpenGL ES entry points in ANGLE. [The loader](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/metal_backend.mm#L119-L145) opens `libEGL.dylib` and `libGLESv2.dylib` from ANGLE and `libGL.dylib` from GL4ES.

### From a voxel draw to Metal

1. **EDuke32** sets the [model-view matrix and vertex arrays](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L5243-L5288) for the voxel mesh. Each material pass calls `glDrawElements` with six indices per quad. [`polymer_bindmaterial`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L5970-L6060) builds a bit mask from the material and current light. [`polymer_getprogram`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L2829-L2833) looks up that mask in a cache. On a miss, [`polymer_compileprogram`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L6507-L6567) concatenates the selected GLSL fragments and links a program.
2. **GL4ES** tracks the [matrix stack](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/metal-deps/gl4es-src/src/gl/matrix.c#L177-L215) and [vertex and normal array state](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/metal-deps/gl4es-src/src/gl/gl4es.c#L74-L115) that Polymer sets through the desktop GL API. Its [`glShaderSource` wrapper](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/metal-deps/gl4es-src/src/gl/shader.c#L147-L184) calls `ConvertShader` when the input needs conversion to GLSL ES.
3. **ANGLE** selects [MSL output](https://github.com/google/angle/blob/c5bf49e78850a5335a8fa2a7bfb53b559fbfc927/src/libANGLE/renderer/metal/CompilerMtl.mm#L20-L26) for the Metal shader translator. Its [program implementation](https://github.com/google/angle/blob/c5bf49e78850a5335a8fa2a7bfb53b559fbfc927/src/libANGLE/renderer/metal/ProgramMtl.mm#L289-L333) builds Metal shader libraries. Its [command encoder](https://github.com/google/angle/blob/c5bf49e78850a5335a8fa2a7bfb53b559fbfc927/src/libANGLE/renderer/metal/mtl_command_buffer.mm#L315-L332) issues the indexed draw. These links point to the [base revision used by Electron](BUILD.md#dependency-revisions).

### Identifying the active renderer

All three hardware modes initialize ANGLE. In a window, [switching to native Polymost](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/metal_backend.mm#L375-L405) drains outstanding Metal work and binds the compatibility context to a 1 × 1 EGL pbuffer. The native renderer takes over the `CAMetalLayer`. Switching back binds EGL to the window again. The initial compatibility draw is never presented.

For the offscreen test, I ran Duke Nukem 3D Shareware E1L1 on an M4 Pro with 0.1.21 Beta. All three logs identified the same ANGLE Metal device. Both Polymost paths also reported renderer 3. I use the [render target markers](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.22-beta/scripts/qa-metal.py#L310-L322) to tell the paths apart. The runner rejects a Polymost log that contains both markers.

| `--compare-renderer` | `renderer` in `renderer.csv` | Marker in `boot.log` |
| --- | ---: | --- |
| `polymost` | 3 | `Metal room offscreen` |
| `polymost-angle` | 3 | `EDuke32 QA EGL pbuffer 3840x2160` |
| `polymer` | 4 | `EDuke32 QA EGL pbuffer 3840x2160` and `Initializing Polymer subsystem` |

Use the [QA engines](BUILD.md#build-the-qa-engines) for the following commands. [Timing both Polymost paths](TESTING.md#native-polymost-and-angle) uses the same target checks.

The 3840 × 2160 pbuffer replaces the window for these offscreen GL tests. It is separate from the 1 × 1 pbuffer used while native Metal draws the scene.

```sh
engine="./eduke32-qa"
grp="/path/to/DUKE3D.GRP"
run=$(mktemp -d)
for mode in polymost polymost-angle polymer
do
    python3 -B scripts/qa-metal.py "$engine" "$grp" "$run/$mode" \
        --background --offscreen --compare-renderer "$mode" || break
    head -n 2 "$run/$mode/renderer.csv"
    grep -E 'Metal room offscreen|EDuke32 QA EGL pbuffer|Initializing Polymer subsystem' "$run/$mode/boot.log"
done
```

### Projecting a sector opening

Polymer keeps its own sector traversal. I added a [visibility prepass](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L2265-L2292) for the Metal path. It starts with the camera sector covering normalized screen coordinates `[−1, 1]²`. [`polymer_projectportal`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L2050-L2086) clips edges at `w = 10⁻⁵` before dividing by w, then pads the projected bounds by 0.002 on each side.

[`polymer_visibleportals`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L2108-L2206) propagates rectangles through a work queue. For a wall from sector `a` to sector `b`, the update is

```text
through = intersect(visible[a], project(opening))
if through is empty, skip this edge
expanded = boundingRectangle(visible[b], through)
if expanded differs from visible[b]
    visible[b] = expanded
    enqueue(b)
```

Two doorways can expose disjoint parts of the same room. Their bounding rectangle can include extra pixels between them, which costs some overdraw. Marking the room finished on its first visit could instead drop the second view. If the queue head passes `8 × numwalls`, the prepass gives up and Polymer uses its ordinary traversal.

In *The Washington Institute*, a road disappeared for one camera position. When the eye lies on an open wall segment, the projected opening can collapse to a line. I [test that case in BUILD coordinates](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L2087-L2106) before the wall-facing test. The eye must lie within the segment endpoints, satisfy the 2D cross-product test for collinearity and be strictly between the two sloped ceilings and floors. BUILD z increases downward, so the height test is

```text
max(ceilingA, ceilingB) < eyeZ < min(floorA, floorB)
```

If it passes, the neighbor inherits the current bounds. The [sector walk](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L2338-L2345) applies the same exception. The [regression test](TESTING.md#polymer-portal-control) moves the eye through x = 83,182 → 83,181 → 83,180 at y = −82,375 and z = −649. At the middle position the test retained 386 candidate sectors. Bypassing the check left one. The frames on either side matched across runs.

### Vertical wall junctions

Two wall panels can share a vertical line but end at different heights. The rasterizer sees one long edge against two shorter ones. If the projected endpoints round differently, a pixel can miss both triangles. In [Ion Fury, wall 2720](TESTING.md#first-frame-after-a-turn) exposed the background for exactly that reason.

I [walk the walls connected at the corner](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.24-beta/source/build/src/polymer.cpp#L2897-L2953) through reciprocal `nextwall` links. Matching coordinates alone would join rooms stacked at the same XY position. I evaluate each sector’s floor and ceiling at that point with `getzsofslope` at draw time, so moving sectors and sloped planes contribute their current heights.

I discard endpoints and duplicates, sort the remaining heights along the edge and [split the two original triangles](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.24-beta/source/build/src/polymer.cpp#L2955-L2989). At height `y` the new texture coordinates are `UV₀ + (UV₁ − UV₀) × (y − y₀) / (y₁ − y₀)`. Keeping the original diagonal preserves the interpolation on each side. The [geometry test](../scripts/test-polymer-walls.py) checks winding, area and UVs.

### Polymer map updates

A material change can send Polymer back through its vertex update code even when a wall has stayed still. On Apple OpenGL I [keep a CPU copy of the map buffer](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.24-beta/source/build/src/polymer.cpp#L113-L148). For a range within that copy, I compare the bytes at the requested offset. Equal bytes end the update. A difference updates the copy and sends the range to `glBufferSubData`. Replacing the board releases the copy.

This costs one extra map buffer in CPU memory. On ANGLE Metal, Polymer stages the map once and normally draws these planes from client arrays. I release the staging copy after the initial upload. The [timing probe](TESTING.md#map-buffer-writes) counts only updates to this shared map buffer.

### Ion Fury voxel meshes and light passes

The voxel assets belong to the game. EDuke32’s [`vox2poly`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/voxmodel.cpp#L428-L675) checks six face directions. A face is exposed when the cell is solid and its neighbor along that axis is empty. Matching runs across scanlines become coplanar rectangles. The first pass counts rectangles for atlas packing. The second emits textured quads. A solid 2 × 2 × 2 block has 24 exposed unit faces, which merge to six rectangular faces under this rule.

I [enabled mesh preparation at Polymer startup](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/engine.cpp#L12171-L12184) and added [sprite selection](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L1688-L1717) and [`polymer_drawvoxel`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L5174-L5255). The draw uses the sprite’s pivot, repeat values, offsets and flips. Indexed models can use the ART lookup tables. Other cases use a diffuse texture. If the replacement lacks valid buffers or a texture, the caller can still draw the sprite.

For dynamic lights, [`polymer_modellights`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L5111-L5142) transforms the model center `C` into Polymer world space. A BUILD light at `(x, y, z)` becomes `L = (y, −z/16, −x)`. The squared distance test is

```text
dot(L − C, L − C) ≤ (lightRange + modelRadius)²
```

The radius is half the scaled box diagonal. The test selects candidates in priority order, up to `PR_MAXPLANELIGHTS`. The material shader determines the contribution at each fragment.

When the first candidate reaches a mesh, [`polymer_bindvoxelnormals`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L5144-L5173) computes `normalize((p₃ − p₀) × (p₁ − p₀))` for each clockwise quad. All four vertices receive that normal. I keep those values in a separate buffer so Polymost’s XYZUV layout stays intact.

| Buffer | Bytes per quad |
| --- | ---: |
| 4 vertices × 5 floats × 4 bytes | 80 |
| 6 indices × 4 bytes | 24 |
| Optional 4 normals × 3 floats × 4 bytes | 48 |

The mesh therefore needs 104 bytes per quad before lighting and 152 with cached normals, excluding the atlas, CPU copies and driver allocation overhead. [The draw loop](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/polymer.cpp#L5256-L5288) submits six indices per quad per pass. It runs once with zero lights and limits additional passes with `pr_maxlightpasses`. [`voxvbofree`](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.21-beta/source/build/src/voxmodel.cpp#L398-L426) releases the normal buffer with the mesh.

I tested [sprite replacement](TESTING.md#polymer-voxel-check) and [dynamic lighting](TESTING.md#controlled-light-on-voxel-models) separately. The original medkit camera had no dynamic light affecting the models. The second test keeps the meshes on, adds one point light in a temporary build and suppresses only the voxel light contribution for the control frame.

### Model identity and draw palette

An EDuke32 tile can map to different model formats by palette. A temporary sprite can also take a new palette for a night-vision tint or a shadow. These lookups answer different questions.

In 0.1.25 I use the [world sprite’s palette](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.25-beta/source/build/include/build.h#L1643-L1649) to choose the geometry. A HUD sprite has no world owner and keeps its own palette. The [mapping](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.25-beta/source/build/include/mdsprite.h#L237-L247) fixes the model ID, animation frame and skin number. Polymer [passes it to the draw routine](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.25-beta/source/build/src/polymer.cpp#L1758-L1778) and still uses [the draw palette](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.25-beta/source/build/src/polymer.cpp#L5733-L5739) when selecting a tinted skin.

The choice has to agree with the game before drawing. Duke sets the shadow height to zero when it expects a model. If the owner’s KVX has no vertex buffer, drawing the original artwork with that height would leave no visible shadow. I check the owner variant before changing the height. [Mixed MD3 and KVX controls](TESTING.md#model-palettes-and-shadows)

### Reusing a voxel in another renderer

Polymost swaps the texture coordinates in its indexed shader. Polymer expects the original axes. I [record the orientation of the uploaded texture](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.24-beta/source/build/src/voxmodel.cpp#L1049-L1068) and upload the indices again when the next renderer needs a different layout. There is a second case when the engine invalidates a texture. A driver can immediately return the deleted texture’s numeric name. I clear the old binding from every tracked texture unit so the next bind reaches the driver. Buffer names need the same treatment.

An ordinary sprite still has artwork when its KVX mesh is unavailable. A voxel slab stores a model number in `picnum`. Drawing that number as a tile would select unrelated artwork, so I [handle the two cases separately](https://github.com/ale-ehp/eduke32-metal/blob/v0.1.24-beta/source/build/src/polymer.cpp#L1758-L1784). [Regression test](TESTING.md#voxel-resources)
