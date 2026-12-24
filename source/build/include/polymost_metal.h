#pragma once

// Render states required by the indexed ART path.
enum class PolymostMetalPass { Rooms, Sprites, Overlay, Text, Fade };
enum class PolymostMetalMirror { None, Mask, Reflection };
void polymostMetalSetMirror(PolymostMetalMirror stage);
struct PolymostMetalRect
{
    float x, y, width, height;
    float r, g, b, a;
};
// Values match the texture modes in shadeRoom. Mode 1 bypasses texture sampling.
enum class PolymostMetalTexture { Art = 0, IndexedVoxel = 2, TrueColorVoxel = 3 };
enum class PolymostMetalCull { None, Clockwise, CounterClockwise };

struct PolymostMetalSurface
{
    const unsigned char *indices;
    const unsigned char *basePalette;
    const unsigned char *shadeTable;
    int width, height, tile, palette, shadeCount;
    float shade, visibility, interpolate, clampU, clampV;
    float r, g, b, a, alphaCut;
    bool depthTest, depthWrite, blend, colorWrite;
    bool depthClamp = false;
    bool depthAlways = false;
    PolymostMetalTexture texture = PolymostMetalTexture::Art;
};

struct SDL_Window;

int polymostMetalAspect();
bool polymostMetalEnabled();
bool polymostMetalReference();
bool polymostMetalWantsEvidence();
void polymostMetalSetWindow(SDL_Window *window);
void polymostMetalSurfaceSize(int &width, int &height);
bool polymostMetalHasPresented();
void polymostMetalBeginRoom(int width, int height);
bool polymostMetalCapturing();
void polymostMetalSubmitFan(const float *xyzuv, int count, const float *modelView,
                            const float *projection, const float *rotation,
                            const int *viewport, const PolymostMetalSurface &surface);
void polymostMetalSubmitVoxel(const float *xyzuv, const unsigned *indices, int count,
                              const float *modelView, const float *projection, const int *viewport,
                              const PolymostMetalSurface &surface, PolymostMetalCull cull);
void polymostMetalSetPass(PolymostMetalPass pass);
void polymostMetalSetBlendFactors(unsigned source, unsigned destination);
void polymostMetalSubmitRects(const PolymostMetalRect *rects, unsigned count, PolymostMetalPass pass);
void polymostMetalEndRoom(bool present = true);
struct PolymostMetalSaveCheckpoint
{
    unsigned draws, vertices, skipped;
    PolymostMetalPass pass;
    PolymostMetalMirror mirror;
    bool hasMirrorMask;
};
PolymostMetalSaveCheckpoint polymostMetalSaveStart();
bool polymostMetalReadSaveThumbnail(PolymostMetalSaveCheckpoint checkpoint, unsigned char *bgra);
void polymostMetalNoteUnsupported();
void polymostMetalWriteReference(const unsigned char *rgb, const float *depth, int width, int height);

void polymostMetalBenchmarkLoaded();
bool metalRendererBenchmark();
void metalRendererFrame();
void polymostMetalBenchmarkPose(int x, int y, int z, int angle, int horizon, int sector);
void polymostMetalSetSwapInterval(int interval);
void polymostMetalFinishWork();
