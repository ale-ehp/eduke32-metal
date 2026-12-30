#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#include "sdl_inc.h"
#ifdef SDL_USEFOLDER
# include <SDL2/SDL_metal.h>
#else
# include "SDL_metal.h"
#endif
#include <simd/simd.h>

#include "compat.h"
#include "baselayer.h"
#include "build.h"
#include "palette.h"
#include "polymost.h"
#include "polymost_metal.h"
#include "metal_backend.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <vector>
#include <array>
#include <unordered_map>
#include <atomic>
#include <mutex>
#include <time.h>

namespace
{
struct Vertex
{
    simd_float4 position;
    simd_float4 uvDistance;
};

struct Material
{
    simd_float4 shading;
    simd_float4 address;
    simd_float4 color;
};

struct BlendFactors
{
    unsigned source, destination;

    bool operator==(const BlendFactors &other) const
    {
        return source == other.source && destination == other.destination;
    }
};
constexpr BlendFactors standardBlend{BLENDFACTOR_SRC_ALPHA, BLENDFACTOR_ONE_MINUS_SRC_ALPHA};
BlendFactors currentBlend = standardBlend;

struct Draw
{
    size_t first, count;
    int tile, palette;
    Material material;
    MTLViewport viewport;
    PolymostMetalPass pass;
    bool depthTest, depthWrite, blend, colorWrite;
    BlendFactors blendFactors;
    PolymostMetalMirror mirror = PolymostMetalMirror::None;
    bool depthAlways = false;
    bool depthClamp = false;
    PolymostMetalCull cull = PolymostMetalCull::None;
};

struct Tile
{
    int width, height;
    std::vector<unsigned char> indices;
};

struct Palette
{
    int rows;
    std::vector<unsigned char> rgba;
};

constexpr unsigned MaxBatchTextures = 512;
constexpr unsigned MaxBatchPalettes = 64;

struct BatchMaterial
{
    Material material;
    uint32_t tile, palette, unused[2];
};

struct ResidentTile
{
    int width = 0, height = 0;
    uint64_t checked = 0;
    unsigned slot = 0;
    std::vector<unsigned char> indices;
    id<MTLTexture> texture = nil;
};

struct ResidentPalette
{
    int rows = 0;
    uint64_t checked = 0;
    unsigned slot = 0;
    std::array<unsigned char, 256 * 3> base{};
    std::vector<unsigned char> shades;
    id<MTLTexture> texture = nil;
};

struct FrameSlot
{
    id<MTLCommandBuffer> command = nil;
#ifdef EDUKE32_METAL_QA
    id<MTLTexture> benchmarkOutput = nil;
#endif
    id<MTLBuffer> vertices = nil;
    id<MTLBuffer> arguments = nil;
    id<MTLBuffer> materials = nil;
};
struct Capture
{
    int width = 0, height = 0;
#ifdef EDUKE32_METAL_QA
    uint64_t start = 0;
#endif
    bool active = false, hasMirrorMask = false;
    std::vector<Vertex> vertices;
    std::vector<Draw> draws;
    std::vector<id<MTLTexture>> tiles;
    std::vector<id<MTLTexture>> palettes;
    unsigned skipped = 0;
    PolymostMetalPass phase = PolymostMetalPass::Overlay;
    PolymostMetalMirror mirror = PolymostMetalMirror::None;
};

Capture capture;
SDL_Window *metalWindow;
CAMetalLayer *metalLayer;
id<MTLDevice> device;
id<MTLCommandQueue> queue;
#ifdef EDUKE32_METAL_QA
constexpr unsigned outputVariants = 2;
#else
constexpr unsigned outputVariants = 1;
#endif
id<MTLRenderPipelineState> pipelines[outputVariants][3], batchPipelines[outputVariants][3], presentPipeline;
id<MTLRenderPipelineState> customBlendPipelines[2][outputVariants][NUMBLENDFACTORS][NUMBLENDFACTORS];
id<MTLLibrary> roomLibrary;
id<MTLRenderPipelineState> saveThumbnailPipeline;
id<MTLArgumentEncoder> batchArguments;
bool batchingAvailable;
id<MTLDepthStencilState> depthState, depthReadState, depthWriteAlways, overlayState;
#ifdef EDUKE32_METAL_QA
id<MTLTexture> visibleDepth;
#endif
id<MTLTexture> depth, uhdColor, mirrorStencil;
id<MTLDepthStencilState> stencilMask, stencilReflection[4];
struct RoomVariants
{
    id<MTLRenderPipelineState> states[2][outputVariants][3][NUMBLENDFACTORS][NUMBLENDFACTORS];
};
RoomVariants mirrorPipelines[2], filteredPipelines;
bool presented;
#ifdef EDUKE32_METAL_QA
bool evidenceWritten;
unsigned rooms, frames;
#endif
uint64_t resourceFrame = 0;
std::unordered_map<int, ResidentTile> residentTiles;
std::unordered_map<int, ResidentPalette> residentPalettes;
std::array<FrameSlot, 3> inFlight;
unsigned nextSlot = 0;

int directSwapInterval;

#ifdef EDUKE32_METAL_QA
uint64_t rawTime() { return clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW); }

struct BenchPose { int x, y, z, angle, horizon, sector; };
struct BenchRow {
    uint64_t frame, completion, cpuScene, cpuEncode, submitted;
    double gpuStart, gpuEnd;
    BenchPose pose;
    uint64_t acquire, reuse;
};
struct BenchPresentation { uint64_t frame, callback; double presentation; };
std::atomic<uint64_t> loadedAt{0}, motionStart{0};
constexpr uint64_t MotionDuration = 5000000000ull;
std::mutex benchmarkLock;
std::vector<BenchRow> benchmarkRows;
std::vector<BenchPresentation> benchmarkPresentations;
BenchPose benchmarkPose;
bool benchmarkFinished = false;

const char *benchmarkPath()
{
    static const char *path = std::getenv("EDUKE32_METAL_BENCH");
    return path;
}

bool offscreenBenchmark()
{
    static const bool enabled = benchmarkPath() && std::getenv("EDUKE32_METAL_QA_HIDDEN") &&
        std::getenv("EDUKE32_METAL_QA_OFFSCREEN") && !std::getenv("EDUKE32_METAL_OUTPUT");
    return enabled;
}

void benchmarkComplete(BenchRow row)
{
    const uint64_t loaded = loadedAt.load();
    if (!loaded || row.completion < loaded + 3000000000ull)
        return;

    std::lock_guard<std::mutex> guard(benchmarkLock);
    if (benchmarkFinished)
        return;
    if (!motionStart.load())
    {
        benchmarkRows.reserve(4096);
        motionStart.store(row.completion);
    }
    benchmarkRows.push_back(row);
    if (row.completion < motionStart.load() + MotionDuration)
        return;

    FILE *file = std::fopen(benchmarkPath(), "w");
    if (!file) return;
    std::fprintf(file, "# motion-start,%llu\n# motion-end,%llu\n",
                 motionStart.load(), motionStart.load() + MotionDuration);
    if (offscreenBenchmark())
        std::fprintf(file, "# offscreen,1\n");
    std::fprintf(file, "frame,completion_ns,gpu_start_s,gpu_end_s,cpu_scene_ns,cpu_encode_ns,submit_ns,x,y,z,angle,horizon,sector,acquire_ns,reuse_ns\n");
    for (const auto &value : benchmarkRows)
        std::fprintf(file, "%llu,%llu,%.9f,%.9f,%llu,%llu,%llu,%d,%d,%d,%d,%d,%d,%llu,%llu\n",
            value.frame, value.completion, value.gpuStart, value.gpuEnd, value.cpuScene, value.cpuEncode,
            value.submitted, value.pose.x, value.pose.y, value.pose.z, value.pose.angle, value.pose.horizon, value.pose.sector,
            value.acquire, value.reuse);
    for (const auto &shown : benchmarkPresentations)
        std::fprintf(file, "# presented,%llu,%llu,%.9f\n", shown.frame, shown.callback, shown.presentation);
    std::fprintf(file, "# complete\n");
    std::fclose(file);
    benchmarkFinished = true;
}

void injectMotion(SDL_Window *window)
{
    if (!benchmarkPath()) return;
    const auto start = motionStart.load();
    if (!start) return;
    const auto elapsed = rawTime() - start;
    struct Step { unsigned ms; SDL_Scancode key; bool down; };
    static const Step steps[] = {
        {0, SDL_SCANCODE_LSHIFT, 1}, {0, SDL_SCANCODE_A, 1},
        {1600, SDL_SCANCODE_A, 0}, {1650, SDL_SCANCODE_W, 1},
        {2800, SDL_SCANCODE_W, 0}, {2850, SDL_SCANCODE_LEFT, 1},
        {2980, SDL_SCANCODE_LEFT, 0}, {3070, SDL_SCANCODE_W, 1},
        {4300, SDL_SCANCODE_W, 0}, {4350, SDL_SCANCODE_D, 1},
        {5000, SDL_SCANCODE_D, 0}, {5000, SDL_SCANCODE_LSHIFT, 0},
    };
    static size_t step = 0;
    while (step < sizeof(steps) / sizeof(*steps) && elapsed >= steps[step].ms * 1000000ull)
    {
        const auto &current = steps[step++];
        SDL_Event event = {};
        event.type = current.down ? SDL_KEYDOWN : SDL_KEYUP;
        event.key.state = current.down ? SDL_PRESSED : SDL_RELEASED;
        event.key.windowID = SDL_GetWindowID(window);
        event.key.keysym.scancode = current.key;
        event.key.keysym.sym = SDL_GetKeyFromScancode(current.key);
        SDL_PushEvent(&event);
    }
}

const char *evidenceDirectory()
{
    return std::getenv("EDUKE32_METAL_OUTPUT");
}
#endif

constexpr const char *shaderSource = R"MSL(
#include <metal_stdlib>
using namespace metal;

struct Vertex { float4 position; float4 uvDistance; };
struct Varying { float4 position [[position]]; float4 uvDistance; };
struct Material { float4 shading; float4 address; float4 color; };

vertex Varying room_vertex(uint n [[vertex_id]], const device Vertex *vertices [[buffer(0)]])
{
    return {vertices[n].position, vertices[n].uvDistance};
}

struct Fragment { float4 color [[color(0)]]; float depth [[color(1)]]; };
constant bool linearArt [[function_constant(0)]];

static float4 shadeIndex(texture2d<float, access::read> palette, uint index, uint2 rows, float blend)
{
    return mix(palette.read(uint2(index, rows.x)), palette.read(uint2(index, rows.y)), blend);
}

// Coordinates have already been wrapped or clamped. Only the two neighbours
// at a texture edge can be outside the tile, including on non-power-of-two ART.
static float4 filteredArt(texture2d<uint, access::read> art, texture2d<float, access::read> palette,
                          float2 uv, uint2 size, float2 clampAxes, uint2 rows, float blend)
{
    float2 pos = uv * float2(size) - 0.5;
    float2 weight = fract(pos);
    int2 base = int2(floor(pos));
    uint2 lo = select(uint2(base), select(size - 1, uint2(0), clampAxes > 0.0), base < 0);
    uint2 hi = select(uint2(base + 1), select(uint2(0), size - 1, clampAxes > 0.0), base + 1 >= int2(size));
    // Keep nearest coverage for masked sprites and walls. Exclude transparent
    // neighbours from the colour average so they cannot bleed into the edges.
    float4 sum = 0.0;
    float total = 0.0;
    for (uint i = 0; i < 4; ++i)
    {
        uint2 coord = uint2((i & 1) ? hi.x : lo.x, (i & 2) ? hi.y : lo.y);
        uint index = art.read(coord).r;
        float w = ((i & 1) ? weight.x : 1.0 - weight.x) * ((i & 2) ? weight.y : 1.0 - weight.y);
        if (index != 255)
        {
            sum += w * shadeIndex(palette, index, rows, blend);
            total += w;
        }
    }
    return sum / max(total, 1e-6f);
}

static Fragment shadeRoom(Varying in, Material m, float4 correction,
    texture2d<uint, access::read> art, texture2d<float, access::read> palette)
{
    if (m.address.w == 1.0)
        return {in.uvDistance, in.position.z};
    float2 uv = mix(fract(in.uvDistance.xy), clamp(in.uvDistance.xy, 0.0, 1.0), m.address.xy);
    uint2 size(art.get_width(), art.get_height());
    const bool voxel = m.address.w >= 2.0;
    uint2 texel = min(uint2((voxel ? uv : uv.yx) * float2(size)), size - 1);
    uint4 sample = art.read(texel);
    uint index = voxel ? sample.a : sample.r;
    if ((!voxel && index == 255) || m.color.a <= m.address.z)
        discard_fragment();

    float4 color;
    if (m.address.w == 3.0)
        color = float4(float3(sample.bgr) / 255.0, 1.0);
    else
    {
        float rows = m.shading.w;
        float shade = clamp(m.shading.x + clamp(m.shading.y * in.uvDistance.z
                           - 0.5 * m.shading.z, 0.0, rows), 0.0, rows - 1.0);
        uint row = uint(shade);
        uint2 ramp(row, min(row + 1, uint(rows) - 1));
        float blend = fract(shade) * m.shading.z;
        if (linearArt && !voxel)
            color = filteredArt(art, palette, uv.yx, size, m.address.yx, ramp, blend);
        else
            color = shadeIndex(palette, index, ramp, blend);
    }
    color *= m.color;
    if (any(correction.xyz != 1.0))
    {
        const float luma = dot(color.rgb, float3(0.2126, 0.7152, 0.0722));
        const float bias = (correction.x - 1.0) + 0.5 * (1.0 - correction.y);
        color.rgb = mix(float3(luma), color.rgb, correction.z) * correction.y + bias * color.a;
    }
    return {color, in.position.z};
}
)MSL"
#ifdef EDUKE32_METAL_QA
R"MSL(
fragment Fragment room_evidence(Varying in [[stage_in]], constant Material &m [[buffer(0)]],
    texture2d<uint, access::read> art [[texture(0)]],
    texture2d<float, access::read> palette [[texture(1)]], constant float4 &correction [[buffer(2)]])
{
    return shadeRoom(in, m, correction, art, palette);
}
)MSL"
#endif
R"MSL(
fragment float4 room_fragment(Varying in [[stage_in]], constant Material &m [[buffer(0)]],
    texture2d<uint, access::read> art [[texture(0)]],
    texture2d<float, access::read> palette [[texture(1)]], constant float4 &correction [[buffer(2)]])
{
    return shadeRoom(in, m, correction, art, palette).color;
}
struct BatchMaterial { Material material; uint tile; uint palette; uint2 unused; };
struct BatchResources {
    array<texture2d<uint, access::read>, 512> tiles [[id(0)]];
    array<texture2d<float, access::read>, 64> palettes [[id(512)]];
};
struct BatchVarying { float4 position [[position]]; float3 values; uint material [[flat]]; };

vertex BatchVarying room_batch_vertex(uint id [[vertex_id]], const device Vertex *vertices [[buffer(0)]])
{
    const auto v = vertices[id];
    return {v.position, v.uvDistance.xyz, uint(v.uvDistance.w)};
}
static Fragment shadeBatch(BatchVarying in, const device BatchMaterial *materials,
                           const device BatchResources &resources, float4 correction)
{
    const auto item = materials[in.material];
    return shadeRoom({in.position, float4(in.values, item.material.color.a)}, item.material, correction,
                     resources.tiles[item.tile], resources.palettes[item.palette]);
}
)MSL"
#ifdef EDUKE32_METAL_QA
R"MSL(
fragment Fragment room_batch_evidence(BatchVarying in [[stage_in]], const device BatchMaterial *materials [[buffer(0)]],
                                      const device BatchResources &resources [[buffer(1)]],
                                      constant float4 &correction [[buffer(2)]])
{
    return shadeBatch(in, materials, resources, correction);
}
)MSL"
#endif
R"MSL(
fragment float4 room_batch_fragment(BatchVarying in [[stage_in]], const device BatchMaterial *materials [[buffer(0)]],
                                    const device BatchResources &resources [[buffer(1)]],
                                    constant float4 &correction [[buffer(2)]])
{
    return shadeBatch(in, materials, resources, correction).color;
}
struct PresentVarying { float4 position [[position]]; float2 uv; };
vertex PresentVarying uhd_vertex(uint n [[vertex_id]])
{
    float2 uv = float2((n << 1) & 2, n & 2);
    return { float4(uv.x * 2 - 1, 1 - uv.y * 2, 0, 1), uv };
}
fragment float4 uhd_fragment(PresentVarying in [[stage_in]], texture2d<float> color [[texture(0)]])
{
    constexpr sampler filtering(coord::normalized, address::clamp_to_edge, filter::linear);
    return color.sample(filtering, in.uv);
}
fragment float4 save_thumbnail_fragment(PresentVarying in [[stage_in]], texture2d<float> color [[texture(0)]],
                                        constant float2 &crop [[buffer(0)]])
{
    constexpr sampler filtering(coord::normalized, address::clamp_to_edge, filter::linear);
    return color.sample(filtering, float2(crop.x + in.uv.x * crop.y, in.uv.y));
}
)MSL";

simd_float4x4 matrix(const float *values)
{
    simd_float4x4 result;
    std::memcpy(&result, values, sizeof(result));
    return result;
}

Palette makePalette(const PolymostMetalSurface &surface)
{
    Palette result{surface.shadeCount, {}};
    result.rgba.resize(size_t(result.rows) * 256 * 4);
    for (size_t i = 0; i < size_t(result.rows) * 256; ++i)
    {
        const auto color = surface.shadeTable[i];
        auto out = result.rgba.data() + i * 4;
        std::memcpy(out, surface.basePalette + color * 3, 3);
        out[3] = 255;
    }
    return result;
}

#ifdef EDUKE32_METAL_QA
bool writeImage(NSString *path, const std::vector<unsigned char> &rgb, int width, int height)
{
    FILE *file = std::fopen(path.fileSystemRepresentation, "wb");
    if (file == nullptr)
        return false;
    const bool header = std::fprintf(file, "P6\n%d %d\n255\n", width, height) > 0;
    const bool data = std::fwrite(rgb.data(), 1, rgb.size(), file) == rgb.size();
    return std::fclose(file) == 0 && header && data;
}
#endif

id<MTLTexture> texture(id<MTLDevice> device, MTLPixelFormat format, int width, int height,
                       MTLTextureUsage usage, MTLStorageMode storage)
{
    auto descriptor = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
                          width:width height:height mipmapped:NO];
    descriptor.usage = usage;
    descriptor.storageMode = storage;
    return [device newTextureWithDescriptor:descriptor];
}

// Depth and stencil are cleared at the start of each encoder and never stored.
// On Apple GPUs their contents can stay in tile memory for the entire pass.
id<MTLTexture> transientAttachment(MTLPixelFormat format, int width, int height)
{
    if ([device supportsFamily:MTLGPUFamilyApple1])
    {
        auto result = texture(device, format, width, height, MTLTextureUsageRenderTarget, MTLStorageModeMemoryless);
        if (result) return result;
    }
    return texture(device, format, width, height, MTLTextureUsageRenderTarget, MTLStorageModePrivate);
}

MTLRenderPipelineDescriptor *roomPipelineDescriptor(bool batch, [[maybe_unused]] bool evidence,
                                                   bool mirror = false, bool linear = false)
{
    auto descriptor = [MTLRenderPipelineDescriptor new];
    descriptor.vertexFunction = [roomLibrary newFunctionWithName:batch ? @"room_batch_vertex" : @"room_vertex"];
    NSString *fragment = batch ? @"room_batch_fragment" : @"room_fragment";
#ifdef EDUKE32_METAL_QA
    if (evidence)
        fragment = batch ? @"room_batch_evidence" : @"room_evidence";
#endif
    // Specialize the filter so nearest sampling keeps the smaller shader.
    auto constants = [MTLFunctionConstantValues new];
    [constants setConstantValue:&linear type:MTLDataTypeBool atIndex:0];
    NSError *error = nil;
    descriptor.fragmentFunction = [roomLibrary newFunctionWithName:fragment constantValues:constants error:&error];
    if (!descriptor.fragmentFunction)
    {
        std::fprintf(stderr, "Metal room fragment: %s\n", error.localizedDescription.UTF8String);
        return nil;
    }
    descriptor.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
#ifdef EDUKE32_METAL_QA
    if (evidence)
        descriptor.colorAttachments[1].pixelFormat = MTLPixelFormatR32Float;
#endif
    descriptor.depthAttachmentPixelFormat = MTLPixelFormatDepth32Float;
    if (mirror)
        descriptor.stencilAttachmentPixelFormat = MTLPixelFormatStencil8;
    return descriptor;
}

void configureBlend(MTLRenderPipelineColorAttachmentDescriptor *color, BlendFactors blend)
{
    static constexpr MTLBlendFactor rgb[] = {
        MTLBlendFactorZero, MTLBlendFactorOne, MTLBlendFactorSourceColor, MTLBlendFactorOneMinusSourceColor,
        MTLBlendFactorSourceAlpha, MTLBlendFactorOneMinusSourceAlpha, MTLBlendFactorDestinationAlpha,
        MTLBlendFactorOneMinusDestinationAlpha, MTLBlendFactorDestinationColor, MTLBlendFactorOneMinusDestinationColor,
    };
    static_assert(sizeof(rgb) / sizeof(*rgb) == NUMBLENDFACTORS, "Blend factors must match palette definitions");
    static constexpr MTLBlendFactor alpha[] = {
        MTLBlendFactorZero, MTLBlendFactorOne, MTLBlendFactorSourceAlpha, MTLBlendFactorOneMinusSourceAlpha,
        MTLBlendFactorSourceAlpha, MTLBlendFactorOneMinusSourceAlpha, MTLBlendFactorDestinationAlpha,
        MTLBlendFactorOneMinusDestinationAlpha, MTLBlendFactorDestinationAlpha, MTLBlendFactorOneMinusDestinationAlpha,
    };

    color.blendingEnabled = YES;
    color.sourceRGBBlendFactor = rgb[blend.source];
    color.destinationRGBBlendFactor = rgb[blend.destination];
    color.sourceAlphaBlendFactor = alpha[blend.source];
    color.destinationAlphaBlendFactor = alpha[blend.destination];
}

id<MTLRenderPipelineState> roomPipeline(const Draw &draw, bool evidence, bool batch, bool mirror, bool linear)
{
    if (mirror || linear)
    {
        const auto factors = draw.blend ? draw.blendFactors : standardBlend;
        const int mode = !draw.colorWrite ? 2 : draw.blend ? 1 : 0;
        auto &variants = mirror ? mirrorPipelines[linear] : filteredPipelines;
        auto &pipeline = variants.states[batch][evidence][mode][factors.source][factors.destination];
        if (!pipeline)
        {
            auto descriptor = roomPipelineDescriptor(batch, evidence, mirror, linear);
            if (!descriptor)
                return nil;
            auto color = descriptor.colorAttachments[0];
            color.writeMask = draw.colorWrite ? MTLColorWriteMaskAll : MTLColorWriteMaskNone;
            configureBlend(color, factors);
            color.blendingEnabled = mode == 1;
            NSError *error = nil;
            pipeline = [device newRenderPipelineStateWithDescriptor:descriptor error:&error];
            if (!pipeline)
                std::fprintf(stderr, "EDuke32 Metal room variant: %s\n", error.localizedDescription.UTF8String);
        }
        return pipeline;
    }
    auto &standard = batch ? batchPipelines[evidence] : pipelines[evidence];
    if (!draw.colorWrite || !draw.blend || draw.blendFactors == standardBlend)
        return standard[!draw.colorWrite ? 2 : draw.blend ? 1 : 0];

    const auto factors = draw.blendFactors;
    auto &pipeline = customBlendPipelines[batch][evidence][factors.source][factors.destination];
    if (!pipeline)
    {
        auto descriptor = roomPipelineDescriptor(batch, evidence);
        if (!descriptor)
            return standard[1];
        configureBlend(descriptor.colorAttachments[0], factors);
        NSError *error = nil;
        pipeline = [device newRenderPipelineStateWithDescriptor:descriptor error:&error];
        if (!pipeline)
        {
            std::fprintf(stderr, "EDuke32 Metal blend pipeline: %s\n", error.localizedDescription.UTF8String);
            return standard[1];
        }
        if (std::getenv("EDUKE32_METAL_LOG"))
            std::fprintf(stderr, "EDuke32 Metal custom blend pipeline: source=%u destination=%u batch=%d.\n",
                         factors.source, factors.destination, batch);
    }
    return pipeline;
}

bool initializePipeline()
{
    if (queue)
        return true;
    NSError *error = nil;
    roomLibrary = [device newLibraryWithSource:@(shaderSource) options:nil error:&error];
    if (!roomLibrary)
    {
        std::fprintf(stderr, "Metal room shader: %s\n", error.localizedDescription.UTF8String);
        return false;
    }

    batchingAvailable = device.argumentBuffersSupport == MTLArgumentBuffersTier2;
#ifdef EDUKE32_METAL_QA
    if (std::getenv("EDUKE32_METAL_UNBATCHED"))
        batchingAvailable = false;
#endif
    for (unsigned batch = 0; batch <= unsigned(batchingAvailable); ++batch)
    {
        for (unsigned evidence = 0; evidence < outputVariants; ++evidence)
        {
            auto descriptor = roomPipelineDescriptor(batch, evidence);
            if (!descriptor)
                return false;
            if (batch && !batchArguments)
                batchArguments = [descriptor.fragmentFunction newArgumentEncoderWithBufferIndex:1];
            auto &standard = batch ? batchPipelines[evidence] : pipelines[evidence];
            auto color = descriptor.colorAttachments[0];
            configureBlend(color, standardBlend);
            for (unsigned configuration = 0; configuration != 3; ++configuration)
            {
                color.writeMask = configuration == 2 ? MTLColorWriteMaskNone : MTLColorWriteMaskAll;
                color.blendingEnabled = configuration == 1;
                standard[configuration] = [device newRenderPipelineStateWithDescriptor:descriptor error:&error];
                if (!standard[configuration])
                {
                    std::fprintf(stderr, "EDuke32 Metal %s pipeline: %s\n",
                                 batch ? "batch" : "room", error.localizedDescription.UTF8String);
                    if (!batch)
                        return false;
                    batchingAvailable = false;
                    break;
                }
            }
            if (batch && !batchingAvailable)
                break;
        }
    }
    batchingAvailable &= batchArguments != nil;
    if (batchingAvailable)
        std::fprintf(stderr, "EDuke32 Metal ordered material batches active.\n");

    auto compositor = [MTLRenderPipelineDescriptor new];
    compositor.vertexFunction = [roomLibrary newFunctionWithName:@"uhd_vertex"];
    compositor.fragmentFunction = [roomLibrary newFunctionWithName:@"uhd_fragment"];
    compositor.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
    presentPipeline = [device newRenderPipelineStateWithDescriptor:compositor error:&error];
    if (!presentPipeline)
    {
        std::fprintf(stderr, "EDuke32 Metal UHD compositor: %s\n", error.localizedDescription.UTF8String);
        return false;
    }

    auto depthDescriptor = [MTLDepthStencilDescriptor new];
    depthDescriptor.depthCompareFunction = MTLCompareFunctionLessEqual;
    depthDescriptor.depthWriteEnabled = YES;
    depthState = [device newDepthStencilStateWithDescriptor:depthDescriptor];
    depthDescriptor.depthCompareFunction = MTLCompareFunctionAlways;
    depthWriteAlways = [device newDepthStencilStateWithDescriptor:depthDescriptor];
    depthDescriptor.depthCompareFunction = MTLCompareFunctionLessEqual;
    depthDescriptor.depthWriteEnabled = NO;
    depthReadState = [device newDepthStencilStateWithDescriptor:depthDescriptor];
    depthDescriptor.depthCompareFunction = MTLCompareFunctionAlways;
    overlayState = [device newDepthStencilStateWithDescriptor:depthDescriptor];
    auto stencil = [MTLStencilDescriptor new];
    stencil.stencilCompareFunction = MTLCompareFunctionAlways;
    stencil.depthStencilPassOperation = MTLStencilOperationReplace;
    depthDescriptor.frontFaceStencil = stencil;
    depthDescriptor.backFaceStencil = stencil;
    stencilMask = [device newDepthStencilStateWithDescriptor:depthDescriptor];
    stencil.stencilCompareFunction = MTLCompareFunctionEqual;
    stencil.depthStencilPassOperation = MTLStencilOperationKeep;
    depthDescriptor.frontFaceStencil = stencil;
    depthDescriptor.backFaceStencil = stencil;
    stencilReflection[0] = [device newDepthStencilStateWithDescriptor:depthDescriptor];
    depthDescriptor.depthCompareFunction = MTLCompareFunctionLessEqual;
    stencilReflection[1] = [device newDepthStencilStateWithDescriptor:depthDescriptor];
    depthDescriptor.depthWriteEnabled = YES;
    stencilReflection[2] = [device newDepthStencilStateWithDescriptor:depthDescriptor];
    depthDescriptor.depthCompareFunction = MTLCompareFunctionAlways;
    stencilReflection[3] = [device newDepthStencilStateWithDescriptor:depthDescriptor];
    queue = [device newCommandQueue];
    return depthState && depthReadState && depthWriteAlways && overlayState && queue;
}

bool prepareTextures(const PolymostMetalSurface &surface)
{
    auto &tile = residentTiles[surface.tile];
    if (tile.checked != resourceFrame)
    {
        // ART is column-major. The voxel atlas keeps its original packed rows.
        const bool voxel = surface.texture != PolymostMetalTexture::Art;
        const int width = voxel ? surface.width : surface.height;
        const int height = voxel ? surface.height : surface.width;
        const int stride = width * (voxel ? 4 : 1);
        const auto count = size_t(stride) * height;
        if (!tile.texture || tile.width != surface.width || tile.height != surface.height ||
            std::memcmp(tile.indices.data(), surface.indices, count) != 0)
        {
            auto created = texture(device, voxel ? MTLPixelFormatRGBA8Uint : MTLPixelFormatR8Uint, width, height,
                                   MTLTextureUsageShaderRead, MTLStorageModeShared);
            if (!created) return false;
            tile.indices.assign(surface.indices, surface.indices + count);
            [created replaceRegion:MTLRegionMake2D(0, 0, width, height)
                        mipmapLevel:0 withBytes:tile.indices.data() bytesPerRow:stride];
            // Replace, rather than edit, a texture that a submitted frame may still sample.
            tile.texture = created;
            tile.width = surface.width;
            tile.height = surface.height;
        }
        tile.checked = resourceFrame;
        tile.slot = unsigned(capture.tiles.size());
        capture.tiles.push_back(tile.texture);
    }

    auto &palette = residentPalettes[surface.palette];
    if (palette.checked != resourceFrame)
    {
        const auto count = size_t(surface.shadeCount) * 256;
        if (!palette.texture || palette.rows != surface.shadeCount ||
            std::memcmp(palette.base.data(), surface.basePalette, palette.base.size()) != 0 ||
            std::memcmp(palette.shades.data(), surface.shadeTable, count) != 0)
        {
            const auto colors = makePalette(surface);
            auto created = texture(device, MTLPixelFormatRGBA8Unorm, 256, colors.rows,
                                   MTLTextureUsageShaderRead, MTLStorageModeShared);
            if (!created) return false;
            [created replaceRegion:MTLRegionMake2D(0, 0, 256, colors.rows)
                        mipmapLevel:0 withBytes:colors.rgba.data() bytesPerRow:1024];
            std::memcpy(palette.base.data(), surface.basePalette, palette.base.size());
            palette.shades.assign(surface.shadeTable, surface.shadeTable + count);
            palette.texture = created;
            palette.rows = colors.rows;
        }
        palette.checked = resourceFrame;
        palette.slot = unsigned(capture.palettes.size());
        capture.palettes.push_back(palette.texture);
    }
    return true;
}

#ifdef EDUKE32_METAL_QA
bool writeDepth(NSString *path, const std::vector<float> &values)
{
    FILE *file = std::fopen(path.fileSystemRepresentation, "wb");
    if (!file)
        return false;
    const bool written = std::fwrite(values.data(), sizeof(float), values.size(), file) == values.size();
    return std::fclose(file) == 0 && written;
}
#endif

bool render(unsigned char *thumbnail = nullptr, unsigned firstDraw = 0)
{
    if (!initializePipeline())
        return false;

#ifdef EDUKE32_METAL_QA
    if (!thumbnail && !metalRendererBenchmark())
        injectMotion(metalWindow);
    const auto encodeStart = rawTime();
#endif
    int w, h;
    SDL_Metal_GetDrawableSize(metalWindow, &w, &h);
    if (w <= 0 || h <= 0)
        return false;
#ifdef EDUKE32_METAL_QA
    const bool measure = !thumbnail && benchmarkPath();
    const bool offscreen = measure && offscreenBenchmark();
    uint64_t acquire = 0;
#else
    constexpr bool offscreen = false;
#endif
    id<CAMetalDrawable> drawable = nil;
    if (!thumbnail && !offscreen)
    {
        const auto size = CGSizeMake(w, h);
        if (!CGSizeEqualToSize(metalLayer.drawableSize, size))
            metalLayer.drawableSize = size;
#ifdef EDUKE32_METAL_QA
        const auto started = measure ? rawTime() : 0;
#endif
        drawable = [metalLayer nextDrawable];
#ifdef EDUKE32_METAL_QA
        if (measure) acquire = rawTime() - started;
#endif
        if (!drawable)
            return false;
        w = int(drawable.texture.width);
        h = int(drawable.texture.height);
    }
    const bool uhd = g_metalUhd;
    const int renderWidth = thumbnail ? capture.width : uhd ? 3840 : w;
    const int renderHeight = thumbnail ? capture.height : uhd ? 2160 : h;
    if (!depth || depth.width != NSUInteger(renderWidth) || depth.height != NSUInteger(renderHeight))
    {
        depth = transientAttachment(MTLPixelFormatDepth32Float, renderWidth, renderHeight);
    }
    // The drawable can replace the UHD target at 1:1. Keep uncapped,
    // unsynchronized rendering on the original path: the direct path
    // showed long drawable waits in that mode during pacing tests.
    const bool paced = directSwapInterval != 0 || r_maxfps == -1 || r_maxfps > 0;
    const bool composite = !thumbnail && uhd && (!paced || w != renderWidth || h != renderHeight);
    if (!thumbnail && !composite)
        uhdColor = nil;
    if (composite && !uhdColor)
        uhdColor = texture(device, MTLPixelFormatBGRA8Unorm, 3840, 2160,
                           MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead, MTLStorageModePrivate);
#ifdef EDUKE32_METAL_QA
    const bool evidence = !thumbnail && polymostMetalWantsEvidence();
    if (evidence && (!visibleDepth || visibleDepth.width != NSUInteger(renderWidth) ||
                    visibleDepth.height != NSUInteger(renderHeight)))
        visibleDepth = texture(device, MTLPixelFormatR32Float, renderWidth, renderHeight,
                               MTLTextureUsageRenderTarget, MTLStorageModeShared);
    if (evidence && !visibleDepth)
        return false;
#else
    constexpr bool evidence = false;
#endif

#ifdef EDUKE32_METAL_QA
    const auto reuseStart = measure ? rawTime() : 0;
#endif
    auto &slot = inFlight[nextSlot];
    nextSlot = (nextSlot + 1) % inFlight.size();
    if (slot.command && slot.command.status < MTLCommandBufferStatusCompleted)
        [slot.command waitUntilCompleted];
#ifdef EDUKE32_METAL_QA
    const auto reuse = measure ? rawTime() - reuseStart : 0;
    // Keep the normal scene and compositor passes. Only replace the display surface.
    if (offscreen && (!slot.benchmarkOutput || slot.benchmarkOutput.width != NSUInteger(w) ||
                      slot.benchmarkOutput.height != NSUInteger(h)))
        slot.benchmarkOutput = texture(device, MTLPixelFormatBGRA8Unorm, w, h,
                                       MTLTextureUsageRenderTarget, MTLStorageModePrivate);
    const auto outputTexture = offscreen ? slot.benchmarkOutput : drawable.texture;
#else
    const auto outputTexture = drawable.texture;
#endif
    if (!thumbnail && !outputTexture)
        return false;
    const auto sceneTexture = thumbnail ? texture(device, MTLPixelFormatBGRA8Unorm, renderWidth, renderHeight,
                                                  MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead, MTLStorageModePrivate)
                                        : composite ? uhdColor : outputTexture;
    const auto bytes = capture.vertices.size() * sizeof(Vertex);
    if (slot.vertices.length < bytes)
    {
        const auto capacity = std::max(bytes, size_t(slot.vertices.length) * 2);
        slot.vertices = [device newBufferWithLength:capacity options:MTLResourceStorageModeShared];
    }
    const auto vertices = slot.vertices;
    if (!depth || !vertices || !sceneTexture)
        return false;
    std::memcpy(vertices.contents, capture.vertices.data(), bytes);

    bool batch = batchingAvailable && !capture.tiles.empty() && !capture.palettes.empty() &&
                 capture.tiles.size() <= MaxBatchTextures && capture.palettes.size() <= MaxBatchPalettes;
    if (batch)
    {
        if (!slot.arguments)
            slot.arguments = [device newBufferWithLength:batchArguments.encodedLength options:MTLResourceStorageModeShared];
        const auto materialBytes = capture.draws.size() * sizeof(BatchMaterial);
        if (slot.materials.length < materialBytes)
            slot.materials = [device newBufferWithLength:std::max(materialBytes, slot.materials.length * 2)
                                                 options:MTLResourceStorageModeShared];
        batch = slot.arguments && slot.materials;
        if (batch)
        {
            auto *gpu = static_cast<BatchMaterial *>(slot.materials.contents);
            auto *positions = static_cast<Vertex *>(vertices.contents);
            for (size_t n = 0; n < capture.draws.size(); ++n)
            {
                const auto &draw = capture.draws[n];
                gpu[n].material = draw.material;
                gpu[n].tile = draw.tile >= 0 ? residentTiles.find(draw.tile)->second.slot : 0;
                gpu[n].palette = draw.tile >= 0 ? residentPalettes.find(draw.palette)->second.slot : 0;
                // Only solid rectangles need their alpha preserved until batching
                // is confirmed. Geometry already carries a material ID.
                if (draw.tile < 0 && draw.colorWrite)
                    for (size_t vertex = draw.first; vertex < draw.first + draw.count; ++vertex)
                        positions[vertex].uvDistance.w = float(n);
            }
            [batchArguments setArgumentBuffer:slot.arguments offset:0];
            for (size_t n = 0; n < capture.tiles.size(); ++n)
                [batchArguments setTexture:capture.tiles[n] atIndex:n];
            for (size_t n = 0; n < capture.palettes.size(); ++n)
                [batchArguments setTexture:capture.palettes[n] atIndex:MaxBatchTextures + n];
        }
    }

#ifdef EDUKE32_METAL_QA
    NSString *directory = evidence ? @(evidenceDirectory()) : nil;
    MTLCaptureManager *manager = evidence ? [MTLCaptureManager sharedCaptureManager] : nil;
    bool tracing = false;
    if (evidence && std::getenv("EDUKE32_METAL_CAPTURE") &&
        [manager supportsDestination:MTLCaptureDestinationGPUTraceDocument])
    {
        auto descriptor = [MTLCaptureDescriptor new];
        descriptor.captureObject = queue;
        descriptor.destination = MTLCaptureDestinationGPUTraceDocument;
        descriptor.outputURL = [NSURL fileURLWithPath:
            [directory stringByAppendingPathComponent:@"metal-room.gputrace"]];
        NSError *error = nil;
        tracing = [manager startCaptureWithDescriptor:descriptor error:&error];
        if (!tracing)
            std::fprintf(stderr, "Metal room trace: %s\n", error.localizedDescription.UTF8String);
    }
#else
    constexpr bool tracing = false;
#endif

    bool usesMirror = capture.hasMirrorMask &&
        std::any_of(capture.draws.begin() + firstDraw, capture.draws.end(), [](const Draw &draw) {
            return draw.mirror == PolymostMetalMirror::Mask;
        });
    if (usesMirror && (!mirrorStencil || mirrorStencil.width != NSUInteger(renderWidth) ||
        mirrorStencil.height != NSUInteger(renderHeight)))
        mirrorStencil = transientAttachment(MTLPixelFormatStencil8, renderWidth, renderHeight);

    if (usesMirror && (!mirrorStencil || !stencilMask || !stencilReflection[0] ||
                       !stencilReflection[1] || !stencilReflection[2] || !stencilReflection[3]))
    {
        static bool logged = false;
        if (!logged)
        {
            std::fprintf(stderr, "EDuke32 Metal mirror stencil unavailable; drawing the main view.\n");
            logged = true;
        }
        usesMirror = false;
    }

    auto pass = [MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture = sceneTexture;
    pass.colorAttachments[0].loadAction = MTLLoadActionClear;
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    pass.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1);
#ifdef EDUKE32_METAL_QA
    if (evidence)
    {
        pass.colorAttachments[1].texture = visibleDepth;
        pass.colorAttachments[1].loadAction = MTLLoadActionClear;
        pass.colorAttachments[1].storeAction = MTLStoreActionStore;
        pass.colorAttachments[1].clearColor = MTLClearColorMake(1, 0, 0, 0);
    }
#endif
    pass.depthAttachment.texture = depth;
    pass.depthAttachment.loadAction = MTLLoadActionClear;
    pass.depthAttachment.storeAction = MTLStoreActionDontCare;
    pass.depthAttachment.clearDepth = 1;
    if (usesMirror)
    {
        pass.stencilAttachment.texture = mirrorStencil;
        pass.stencilAttachment.loadAction = MTLLoadActionClear;
        pass.stencilAttachment.storeAction = MTLStoreActionDontCare;
        pass.stencilAttachment.clearStencil = 0;
    }

    const auto command = [queue commandBuffer];
    command.label = @"EDuke32 direct Metal frame and fullscreen presentation";
    const bool linear = glfiltermodes[gltexfiltermode].mag == GL_LINEAR;
    auto openEncoder = [&] {
        const auto encoder = [command renderCommandEncoderWithDescriptor:pass];
        encoder.label = @"EDuke32 direct MSL | rooms, sprites, overlays and text";
        [encoder setVertexBuffer:vertices offset:0 atIndex:0];
        const simd_float4 correction{g_videoGamma, g_videoContrast, g_videoSaturation, 0.f};
        [encoder setFragmentBytes:&correction length:sizeof(correction) atIndex:2];
        if (batch)
        {
            [encoder setFragmentBuffer:slot.materials offset:0 atIndex:0];
            [encoder setFragmentBuffer:slot.arguments offset:0 atIndex:1];
            for (const auto &tile : capture.tiles)
                [encoder useResource:tile usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
            for (const auto &palette : capture.palettes)
                [encoder useResource:palette usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
        }
        if (pass.stencilAttachment.texture)
            [encoder setStencilReferenceValue:1];
        return encoder;
    };
    auto encoder = openEncoder();
    bool inMirrorEncoder = usesMirror;
    bool sawMirror = false;
    id<MTLRenderPipelineState> boundPipeline = nil;
    id<MTLDepthStencilState> boundDepth = nil;
    bool boundDepthClamp = false;
    auto boundCull = PolymostMetalCull::None;
    id<MTLTexture> boundTile = nil, boundPalette = nil;
    MTLViewport boundViewport{};

    // Match engine pixel coordinates to the compositor drawable.
    const double scaleX = double(renderWidth) / capture.width, scaleY = double(renderHeight) / capture.height;
#ifdef EDUKE32_METAL_QA
    unsigned drawCounts[5] = {}, masked = 0, translucent = 0, depthOnly = 0;
    unsigned encodedDraws = 0;
#endif
    for (size_t i = firstDraw; i < capture.draws.size();)
    {
        const auto &draw = capture.draws[i];
        // Polymost clears Z before drawing the normal camera. Keep the
        // reflected color while starting the main room with untouched depth.
        if (inMirrorEncoder && sawMirror && draw.mirror == PolymostMetalMirror::None)
        {
            [encoder endEncoding];
            pass.colorAttachments[0].loadAction = MTLLoadActionLoad;
#ifdef EDUKE32_METAL_QA
            if (evidence)
                pass.colorAttachments[1].loadAction = MTLLoadActionLoad;
#endif
            pass.stencilAttachment.texture = nil;
            encoder = openEncoder();
            boundPipeline = nil;
            boundDepth = nil;
            boundDepthClamp = false;
            boundCull = PolymostMetalCull::None;
            boundTile = boundPalette = nil;
            boundViewport = {};
            inMirrorEncoder = false;
        }
        if (!inMirrorEncoder && draw.mirror != PolymostMetalMirror::None)
        {
            ++i;
            continue;
        }
        sawMirror |= draw.mirror != PolymostMetalMirror::None;
        const auto requiredPipeline = roomPipeline(draw, evidence, batch, inMirrorEncoder, linear);
        if (!requiredPipeline)
        {
            ++i;
            continue;
        }
        // Polymost draws the room in visibility order with GL_ALWAYS and then
        // depth-tests masked walls and sprites against the recorded room depth.
        const bool compareDepth = draw.depthTest && !draw.depthAlways;
        const bool writeDepth = draw.depthTest && draw.depthWrite;
        auto requiredDepth = compareDepth ? (writeDepth ? depthState : depthReadState) :
                                            (writeDepth ? depthWriteAlways : overlayState);
        if (inMirrorEncoder && draw.mirror == PolymostMetalMirror::Mask)
            requiredDepth = stencilMask;
        else if (inMirrorEncoder && draw.mirror == PolymostMetalMirror::Reflection)
            requiredDepth = stencilReflection[compareDepth ? (writeDepth ? 2 : 1) : (writeDepth ? 3 : 0)];
        size_t end = i + 1;
        size_t verticesInGroup = draw.count;
        if (batch)
            while (end < capture.draws.size())
            {
                const auto &next = capture.draws[end];
                if (next.first != draw.first + verticesInGroup || draw.colorWrite != next.colorWrite ||
                    draw.mirror != next.mirror ||
                    draw.blend != next.blend || (draw.blend && !(draw.blendFactors == next.blendFactors)) ||
                    draw.depthTest != next.depthTest || draw.depthWrite != next.depthWrite ||
                    draw.depthAlways != next.depthAlways || draw.depthClamp != next.depthClamp || draw.cull != next.cull ||
                    std::memcmp(&next.viewport, &draw.viewport, sizeof(draw.viewport)) != 0)
                    break;
                verticesInGroup += next.count;
                ++end;
            }

#ifdef EDUKE32_METAL_QA
        for (size_t n = i; n < end; ++n)
        {
            const auto &item = capture.draws[n];
            ++drawCounts[static_cast<unsigned>(item.pass)];
            masked += item.tile >= 0 && item.material.address.z >= 0.f;
            translucent += item.tile >= 0 && item.blend && item.material.color.a < 1.f;
            depthOnly += !item.colorWrite;
        }
#endif
        i = end;
        if (boundPipeline != requiredPipeline)
        {
            [encoder setRenderPipelineState:requiredPipeline];
            boundPipeline = requiredPipeline;
        }
        if (boundDepth != requiredDepth)
        {
            [encoder setDepthStencilState:requiredDepth];
            boundDepth = requiredDepth;
        }
        if (boundDepthClamp != draw.depthClamp)
        {
            [encoder setDepthClipMode:draw.depthClamp ? MTLDepthClipModeClamp : MTLDepthClipModeClip];
            boundDepthClamp = draw.depthClamp;
        }
        if (boundCull != draw.cull)
        {
            [encoder setCullMode:draw.cull == PolymostMetalCull::None ? MTLCullModeNone : MTLCullModeBack];
            [encoder setFrontFacingWinding:draw.cull == PolymostMetalCull::Clockwise
                ? MTLWindingClockwise : MTLWindingCounterClockwise];
            boundCull = draw.cull;
        }
        const auto &source = draw.viewport;
        const MTLViewport viewport{source.originX * scaleX, source.originY * scaleY,
                                   source.width * scaleX, source.height * scaleY, 0, 1};
        if (std::memcmp(&boundViewport, &viewport, sizeof(viewport)) != 0)
        {
            [encoder setViewport:viewport];
            boundViewport = viewport;
        }
        if (!batch && draw.tile >= 0)
        {
            const auto tile = residentTiles.find(draw.tile)->second.texture;
            const auto palette = residentPalettes.find(draw.palette)->second.texture;
            if (boundTile != tile)
            {
                [encoder setFragmentTexture:tile atIndex:0];
                boundTile = tile;
            }
            if (boundPalette != palette)
            {
                [encoder setFragmentTexture:palette atIndex:1];
                boundPalette = palette;
            }
        }
        if (!batch)
            [encoder setFragmentBytes:&draw.material length:sizeof(Material) atIndex:0];
#ifdef EDUKE32_METAL_QA
        if (evidence)
            [encoder pushDebugGroup:[NSString stringWithFormat:@"EDuke32 direct pass %u tile %d, vertices %zu..%zu",
                                      static_cast<unsigned>(draw.pass), draw.tile, draw.first, draw.first + verticesInGroup - 1]];
#endif
        [encoder drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:draw.first vertexCount:verticesInGroup];
#ifdef EDUKE32_METAL_QA
        ++encodedDraws;
        if (evidence)
            [encoder popDebugGroup];
#endif
    }
    [encoder endEncoding];

    if (thumbnail)
    {
        if (!saveThumbnailPipeline)
        {
            auto descriptor = [MTLRenderPipelineDescriptor new];
            descriptor.vertexFunction = [roomLibrary newFunctionWithName:@"uhd_vertex"];
            descriptor.fragmentFunction = [roomLibrary newFunctionWithName:@"save_thumbnail_fragment"];
            descriptor.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
            NSError *error = nil;
            saveThumbnailPipeline = [device newRenderPipelineStateWithDescriptor:descriptor error:&error];
            if (!saveThumbnailPipeline)
            {
                std::fprintf(stderr, "EDuke32 Metal save thumbnail pipeline: %s\n", error.localizedDescription.UTF8String);
                return false;
            }
        }

        constexpr int width = 320, height = 200, stride = width * 4;
        const auto image = texture(device, MTLPixelFormatBGRA8Unorm, width, height,
                                   MTLTextureUsageRenderTarget, MTLStorageModePrivate);
        const auto pixels = [device newBufferWithLength:stride * height options:MTLResourceStorageModeShared];
        if (!image || !pixels)
            return false;

        const auto target = [MTLRenderPassDescriptor renderPassDescriptor];
        target.colorAttachments[0].texture = image;
        target.colorAttachments[0].loadAction = MTLLoadActionDontCare;
        target.colorAttachments[0].storeAction = MTLStoreActionStore;
        const auto downsample = [command renderCommandEncoderWithDescriptor:target];
        downsample.label = @"EDuke32 save preview from the Metal scene";
        [downsample setRenderPipelineState:saveThumbnailPipeline];
        [downsample setFragmentTexture:sceneTexture atIndex:0];
        const float span = std::min(1.f, float(renderHeight) * 4.f / (float(renderWidth) * 3.f));
        const simd_float2 crop = {(1.f - span) * .5f, span};
        [downsample setFragmentBytes:&crop length:sizeof(crop) atIndex:0];
        [downsample drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [downsample endEncoding];

        const auto blit = [command blitCommandEncoder];
        [blit copyFromTexture:image sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0)
                   sourceSize:MTLSizeMake(width, height, 1) toBuffer:pixels destinationOffset:0
               destinationBytesPerRow:stride destinationBytesPerImage:stride * height];
        [blit endEncoding];
        [command commit];
        [command waitUntilCompleted];
        if (command.status != MTLCommandBufferStatusCompleted)
        {
            std::fprintf(stderr, "EDuke32 Metal save thumbnail command: %s\n", command.error.localizedDescription.UTF8String);
            return false;
        }
        std::memcpy(thumbnail, pixels.contents, stride * height);
        return true;
    }

#ifdef EDUKE32_METAL_QA
    ++frames;
    static bool reportedRooms = false;
    const bool firstRooms = drawCounts[0] && !reportedRooms;
    reportedRooms |= firstRooms;
    static bool reportedDepthOnly = false;
    const bool logEvidence = std::getenv("EDUKE32_METAL_LOG") != nullptr;
    const bool firstDepthOnly = depthOnly && !reportedDepthOnly;
    reportedDepthOnly |= firstDepthOnly;
    if (frames == 1 || firstRooms || evidence || (logEvidence && (firstDepthOnly || frames % 120 == 0)))
        std::fprintf(stderr, "EDuke32 direct Metal frame %u: room=%u sprites=%u overlay=%u text=%u fade=%u masked=%u translucent=%u depthOnly=%u skipped=%u encoded=%u batch=%d\n",
                     frames, drawCounts[0], drawCounts[1], drawCounts[2], drawCounts[3], drawCounts[4], masked,
                     translucent, depthOnly, capture.skipped, encodedDraws, batch);
#endif

    const int presentScale = uhd ? std::min(w / 16, h / 9) : 0;
    const int presentWidth = uhd ? presentScale * 16 : w, presentHeight = uhd ? presentScale * 9 : h;
    if (composite)
    {
        const auto output = [MTLRenderPassDescriptor renderPassDescriptor];
        output.colorAttachments[0].texture = outputTexture;
        output.colorAttachments[0].loadAction = MTLLoadActionClear;
        output.colorAttachments[0].storeAction = MTLStoreActionStore;
        output.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1);
        const auto compositor = [command renderCommandEncoderWithDescriptor:output];
        compositor.label = offscreen ? @"EDuke32 UHD 16:9 offscreen" : @"EDuke32 UHD 16:9 to CAMetalLayer";
        [compositor setRenderPipelineState:presentPipeline];
        [compositor setViewport:MTLViewport{double((w - presentWidth)/2), double((h - presentHeight)/2),
                                            double(presentWidth), double(presentHeight), 0, 1}];
        [compositor setFragmentTexture:sceneTexture atIndex:0];
        [compositor drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [compositor endEncoding];
    }

#ifdef EDUKE32_METAL_QA
    const size_t rowBytes = (size_t(w) * 4 + 255) & ~size_t(255);
    id<MTLBuffer> pixels = nil, uhdPixels = nil;
    const size_t uhdRowBytes = size_t(renderWidth) * 4;
    if (evidence)
    {
        pixels = [device newBufferWithLength:rowBytes * h options:MTLResourceStorageModeShared];
        if (composite)
            uhdPixels = [device newBufferWithLength:uhdRowBytes * renderHeight options:MTLResourceStorageModeShared];
        if (!pixels || (composite && !uhdPixels))
        {
            if (tracing)
                [manager stopCapture];
            return false;
        }
        const auto blit = [command blitCommandEncoder];
        blit.label = @"Read back the same drawable submitted for presentation";
        [blit copyFromTexture:drawable.texture sourceSlice:0 sourceLevel:0
               sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:MTLSizeMake(w, h, 1)
               toBuffer:pixels destinationOffset:0 destinationBytesPerRow:rowBytes
               destinationBytesPerImage:rowBytes * h];
        if (uhdPixels)
        {
            [blit copyFromTexture:sceneTexture sourceSlice:0 sourceLevel:0
                   sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:MTLSizeMake(renderWidth, renderHeight, 1)
                   toBuffer:uhdPixels destinationOffset:0 destinationBytesPerRow:uhdRowBytes
                   destinationBytesPerImage:uhdRowBytes * renderHeight];
        }
        [blit endEncoding];
    }
    if (evidence)
    {
        [drawable addPresentedHandler:^(id<MTLDrawable> shown)
        {
            std::printf("CAMetalLayer presentation drawable=%lu display_time=%.6f\n",
                        (unsigned long)shown.drawableID, shown.presentedTime);
            std::fflush(stdout);
        }];
    }
    if (benchmarkPath() && !metalRendererBenchmark())
    {
        const uint64_t submission = rawTime();
        const BenchRow row{frames, 0, encodeStart - capture.start, submission - encodeStart, submission,
                           0., 0., benchmarkPose, acquire, reuse};
        [command addCompletedHandler:^(id<MTLCommandBuffer> finished)
        {
            if (finished.status != MTLCommandBufferStatusCompleted)
                return;
            auto sample = row;
            sample.completion = rawTime();
            sample.gpuStart = finished.GPUStartTime;
            sample.gpuEnd = finished.GPUEndTime;
            benchmarkComplete(sample);
        }];
        if (drawable)
            [drawable addPresentedHandler:^(id<MTLDrawable> shown)
            {
                const uint64_t callback = rawTime();
                const auto start = motionStart.load();
                if (start && callback >= start && callback < start + MotionDuration)
                {
                    std::lock_guard<std::mutex> guard(benchmarkLock);
                    benchmarkPresentations.push_back({row.frame, callback, shown.presentedTime});
                }
            }];
    }
#endif
    if (drawable)
        [command presentDrawable:drawable];
    [command addCompletedHandler:^(id<MTLCommandBuffer> finished) {
        if (finished.status != MTLCommandBufferStatusCompleted)
            std::fprintf(stderr, "Metal room command: %s\n", finished.error.localizedDescription.UTF8String);
    }];
    slot.command = command;
    [command commit];
#ifdef EDUKE32_METAL_QA
    if (offscreen && metalRendererBenchmark())
        metalRendererFrame();
    if (evidence)
        [command waitUntilCompleted];
    if (tracing)
        [manager stopCapture];
    if (evidence && command.status != MTLCommandBufferStatusCompleted)
        return false;
#endif

#ifdef EDUKE32_METAL_QA
    if ((offscreen ? frames == 1 : !presented) || evidence)
#else
    if (!presented)
#endif
    {
        const auto &view = capture.draws.front().viewport;
        std::printf("Metal room %s GPU=\"%s\" %s=%dx%d engine=%dx%d viewport=[%.0f,%.0f,%.0f,%.0f] "
                    "triangles=%zu draws=%zu indexed_tiles=%zu shade_tables=%zu trace=%d fullscreen=%d\n",
                    offscreen ? "offscreen" : "presented", device.name.UTF8String, offscreen ? "texture" : "drawable",
                    w, h, capture.width, capture.height, view.originX * scaleX,
                    view.originY * scaleY, view.width * scaleX, view.height * scaleY, capture.vertices.size() / 3,
                    capture.draws.size(), capture.tiles.size(), capture.palettes.size(), tracing,
                    bool(SDL_GetWindowFlags(metalWindow) & SDL_WINDOW_FULLSCREEN));
        std::printf("EDuke32 Metal target %dx%d, screen %dx%d, fit %dx%d, displaySyncEnabled=%d, composite=%d\n",
                    renderWidth, renderHeight, w, h, presentWidth, presentHeight, bool(metalLayer.displaySyncEnabled), composite);
        std::fflush(stdout);
    }
    presented = !offscreen;

#ifdef EDUKE32_METAL_QA
    if (!pixels)
        return true;
    const auto *bgra = static_cast<const unsigned char *>(pixels.contents);
    std::vector<unsigned char> rgb(size_t(w) * h * 3);
    std::vector<float> z(size_t(renderWidth) * renderHeight);
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x)
        {
            const auto source = bgra + rowBytes * y + x * 4;
            const auto target = rgb.data() + (size_t(y) * w + x) * 3;
            target[0] = source[2];
            target[1] = source[1];
            target[2] = source[0];
        }
    [visibleDepth getBytes:z.data() bytesPerRow:renderWidth * sizeof(float)
               fromRegion:MTLRegionMake2D(0, 0, renderWidth, renderHeight) mipmapLevel:0];
    std::vector<unsigned char> image;
    if (uhdPixels)
    {
        image.resize(size_t(renderWidth) * renderHeight * 3);
        const auto *pixels = static_cast<const unsigned char *>(uhdPixels.contents);
        for (size_t n = 0; n < image.size() / 3; ++n)
        {
            image[n * 3] = pixels[n * 4 + 2];
            image[n * 3 + 1] = pixels[n * 4 + 1];
            image[n * 3 + 2] = pixels[n * 4];
        }
    }
    // At 1:1 the drawable readback is also the UHD source. Write the room
    // image last so a completed PPM never precedes its depth or UHD file.
    evidenceWritten = (!uhd || writeImage([directory stringByAppendingPathComponent:@"metal-uhd.ppm"],
                                          composite ? image : rgb, renderWidth, renderHeight)) &&
                      writeDepth([directory stringByAppendingPathComponent:@"metal-depth.f32"], z) &&
                      writeImage([directory stringByAppendingPathComponent:@"metal-room.ppm"], rgb, w, h);
    if (!evidenceWritten)
        std::fprintf(stderr, "Metal room: unable to write evidence.\n");
#endif
    return true;
}
} // namespace

bool polymostMetalEnabled()
{
    return g_metalBackend == MetalBackendMode::Direct;
}

#ifdef EDUKE32_METAL_QA
bool polymostMetalWantsEvidence()
{
    if (!evidenceDirectory() || evidenceWritten || rooms < 12)
        return false;
    if (std::getenv("ION_COMPARE_INITIAL_FRAME"))
    {
        const auto loaded = loadedAt.load();
        return loaded && rawTime() >= loaded + 1500000000ull;
    }
    return true;
}
#endif

void polymostMetalSetWindow(SDL_Window *window)
{
    polymostMetalEndRoom(false);
    polymostMetalFinishWork();
    metalWindow = window;
    metalLayer = nil;
    presented = false;
#ifdef EDUKE32_METAL_QA
    rooms = 0;
#endif
    if (!window)
        return;
    @autoreleasepool
    {
        metalLayer = (__bridge CAMetalLayer *)metalSDLNativeLayer();
        if (!metalLayer)
        {
            std::fprintf(stderr, "EDuke32: Metal view unavailable.\n");
            return;
        }
        device = metalLayer.device ?: MTLCreateSystemDefaultDevice();
        metalLayer.device = device;
        metalLayer.pixelFormat = MTLPixelFormatBGRA8Unorm;
        metalLayer.framebufferOnly = polymostMetalEnabled();
#ifdef EDUKE32_METAL_QA
        if (evidenceDirectory())
            metalLayer.framebufferOnly = NO;
#endif
        metalLayer.opaque = YES;
        if (polymostMetalEnabled())
            metalLayer.displaySyncEnabled = directSwapInterval != 0;
    }
}

void polymostMetalFinishWork()
{
    for (auto &slot : inFlight)
        if (slot.command && slot.command.status < MTLCommandBufferStatusCompleted)
            [slot.command waitUntilCompleted];
}

void polymostMetalSurfaceSize(int &width, int &height)
{
    if (!metalWindow)
        return;
    int w, h;
    SDL_Metal_GetDrawableSize(metalWindow, &w, &h);
    if (w > 0 && h > 0)
    {
        width = w;
        height = h;
    }
}

void polymostMetalBeginRoom(int width, int height)
{
    if (capture.active)
        return;
#ifdef EDUKE32_METAL_QA
    ++rooms;
#endif
    if (!metalLayer || width <= 0 || height <= 0)
        return;
    capture.width = width;
    capture.height = height;
    ++resourceFrame;
#ifdef EDUKE32_METAL_QA
    capture.start = rawTime();
#endif
    capture.active = true;
}

bool polymostMetalCapturing()
{
    return capture.active;
}

static void submitGeometry(const float *xyzuv, const unsigned *indices, int count, const float *modelView,
                           const float *projection, const float *rotation, const int *viewport,
                           const PolymostMetalSurface &surface, PolymostMetalCull cull)
{
    const bool colorWrite = surface.colorWrite && capture.mirror != PolymostMetalMirror::Mask;
    if (count < 3 || (colorWrite && (surface.width <= 0 || surface.height <= 0 ||
        surface.shadeCount <= 0 || !surface.indices || !surface.basePalette || !surface.shadeTable)))
        return;

    if (colorWrite && !prepareTextures(surface))
    {
        ++capture.skipped;
        return;
    }
    const auto model = rotation ? simd_mul(matrix(modelView), matrix(rotation)) : matrix(modelView);
    const auto transform = simd_mul(matrix(projection), model);
    const size_t first = capture.vertices.size();
    const float materialIndex = float(capture.draws.size());
    const auto vertex = [&](unsigned index) -> Vertex
    {
        const float *v = xyzuv + 5 * index;
        auto position = simd_mul(transform, simd_make_float4(v[0], v[1], v[2], 1.f));
        // OpenGL clip depth is [-w,w], Metal uses [0,w].
        position.z = 0.5f * (position.z + position.w);
        return {position, simd_make_float4(v[3], v[4], v[2], materialIndex)};
    };
    if (indices)
    {
        // Voxel quads share the first and third vertices across two triangles.
        int i = 0;
        for (; i + 5 < count && indices[i] == indices[i+3] && indices[i+2] == indices[i+4]; i += 6)
        {
            const auto a = vertex(indices[i]), c = vertex(indices[i+2]);
            capture.vertices.insert(capture.vertices.end(), {a, vertex(indices[i+1]), c, a, c, vertex(indices[i+5])});
        }
        for (; i < count; ++i)
            capture.vertices.push_back(vertex(indices[i]));
    }
    else
    {
        const auto center = vertex(0);
        auto previous = vertex(1);
        for (int i = 2; i < count; ++i)
        {
            const auto current = vertex(i);
            capture.vertices.insert(capture.vertices.end(), {center, previous, current});
            previous = current;
        }
    }

    capture.hasMirrorMask |= capture.mirror == PolymostMetalMirror::Mask;
    const float textureMode = colorWrite ? static_cast<float>(surface.texture) : 1.f;
    const auto material = Material{
        simd_make_float4(surface.shade, surface.visibility, surface.interpolate, float(surface.shadeCount)),
        simd_make_float4(surface.clampU, surface.clampV, surface.alphaCut, textureMode),
        simd_make_float4(surface.r, surface.g, surface.b, surface.a),
    };
    const MTLViewport metalViewport{
        double(viewport[0]), double(capture.height - viewport[1] - viewport[3]),
        double(viewport[2]), double(viewport[3]), 0, 1,
    };
    capture.draws.push_back({first, capture.vertices.size() - first, colorWrite ? surface.tile : -1, surface.palette,
                             material, metalViewport,
                             capture.phase == PolymostMetalPass::Sprites && !surface.depthTest ?
                                 PolymostMetalPass::Overlay : capture.phase,
                             surface.depthTest, surface.depthWrite, surface.blend, colorWrite, currentBlend, capture.mirror,
                             surface.depthAlways, surface.depthClamp, cull});
}

void polymostMetalSubmitFan(const float *xyzuv, int count, const float *modelView,
                            const float *projection, const float *rotation,
                            const int *viewport, const PolymostMetalSurface &surface)
{
    submitGeometry(xyzuv, nullptr, count, modelView, projection, rotation, viewport, surface,
                   PolymostMetalCull::None);
}

void polymostMetalSubmitVoxel(const float *xyzuv, const unsigned *indices, int count,
                             const float *modelView, const float *projection, const int *viewport,
                             const PolymostMetalSurface &surface, PolymostMetalCull cull)
{
    submitGeometry(xyzuv, indices, count, modelView, projection, nullptr, viewport, surface, cull);
}

void polymostMetalSetBlendFactors(unsigned source, unsigned destination)
{
    currentBlend = {source, destination};
}

void polymostMetalSetMirror(PolymostMetalMirror stage)
{
    capture.mirror = stage;
}

void polymostMetalSetPass(PolymostMetalPass pass)
{
    capture.phase = pass;
}

void polymostMetalNoteUnsupported()
{
    ++capture.skipped;
}

void polymostMetalSubmitRects(const PolymostMetalRect *rects, unsigned count, PolymostMetalPass pass)
{
    if (!capture.active || !count)
        return;
    const auto first = capture.vertices.size();
    for (unsigned i = 0; i < count; ++i)
    {
        const auto &r = rects[i];
        const float left = 2.f * r.x / capture.width - 1.f;
        const float right = 2.f * (r.x + r.width) / capture.width - 1.f;
        const float top = 1.f - 2.f * r.y / capture.height;
        const float bottom = 1.f - 2.f * (r.y + r.height) / capture.height;
        const auto color = simd_make_float4(r.r, r.g, r.b, r.a);
        capture.vertices.insert(capture.vertices.end(), {
            {simd_make_float4(left, top, 0.f, 1.f), color},
            {simd_make_float4(right, top, 0.f, 1.f), color},
            {simd_make_float4(right, bottom, 0.f, 1.f), color},
            {simd_make_float4(left, top, 0.f, 1.f), color},
            {simd_make_float4(right, bottom, 0.f, 1.f), color},
            {simd_make_float4(left, bottom, 0.f, 1.f), color},
        });
    }
    const Material solid{{0.f, 0.f, 0.f, 0.f}, {0.f, 0.f, 0.f, 1.f}, {1.f, 1.f, 1.f, rects[0].a}};
    capture.draws.push_back({first, capture.vertices.size() - first, -1, -1, solid,
                             MTLViewport{0, 0, double(capture.width), double(capture.height), 0, 1},
                             pass, false, false, pass == PolymostMetalPass::Fade, true, standardBlend, capture.mirror});
}

PolymostMetalSaveCheckpoint polymostMetalSaveStart()
{
    return {unsigned(capture.draws.size()), unsigned(capture.vertices.size()), capture.skipped, capture.phase,
            capture.mirror, capture.hasMirrorMask};
}

bool polymostMetalReadSaveThumbnail(PolymostMetalSaveCheckpoint checkpoint, unsigned char *bgra)
{
    bool ok = false;
    @autoreleasepool
    {
        if (capture.active && checkpoint.draws < capture.draws.size())
            ok = render(bgra, checkpoint.draws);
    }
    // Leave the active frame's prefix and texture slots intact. The saved view
    // must not be encoded again over the main frame when the menu is presented.
    if (checkpoint.draws <= capture.draws.size() && checkpoint.vertices <= capture.vertices.size())
    {
        capture.draws.resize(checkpoint.draws);
        capture.vertices.resize(checkpoint.vertices);
        capture.skipped = checkpoint.skipped;
        capture.phase = checkpoint.pass;
        capture.mirror = checkpoint.mirror;
        capture.hasMirrorMask = checkpoint.hasMirrorMask;
    }
    return ok;
}

void polymostMetalEndRoom(bool present)
{
    if (!capture.active)
        return;
    capture.active = false;
    @autoreleasepool
    {
        if (present && !capture.draws.empty())
            render();
    }
    capture.vertices.clear();
    capture.draws.clear();
    capture.tiles.clear();
    capture.palettes.clear();
    capture.skipped = 0;
    capture.phase = PolymostMetalPass::Overlay;
    capture.mirror = PolymostMetalMirror::None;
    capture.hasMirrorMask = false;
    if (resourceFrame % 300 == 0)
    {
        for (auto it = residentTiles.begin(); it != residentTiles.end();)
            it = resourceFrame - it->second.checked > 300 ? residentTiles.erase(it) : std::next(it);
        for (auto it = residentPalettes.begin(); it != residentPalettes.end();)
            it = resourceFrame - it->second.checked > 300 ? residentPalettes.erase(it) : std::next(it);
    }
}

#ifdef EDUKE32_METAL_QA
void polymostMetalBenchmarkLoaded()
{
    if (benchmarkPath() || std::getenv("ION_COMPARE_INITIAL_FRAME"))
        loadedAt.store(rawTime());
}

bool metalRendererBenchmark()
{
    static const bool enabled = offscreenBenchmark() && std::getenv("EDUKE32_METAL_QA_COMPARE");
    return enabled;
}

// Use one wall clock for CPU rasterization, ANGLE and native Metal. Drain the
// queue at both boundaries without serializing every frame in the timed run.
void metalRendererFrame()
{
    const uint64_t loaded = loadedAt.load();
    if (!loaded || benchmarkFinished || rawTime() < loaded + 3000000000ull)
        return;

    static uint64_t count = 0;
    static BenchPose first;
    const uint64_t start = motionStart.load();
    if (start)
    {
        ++count;
        injectMotion(metalWindow);
        if (rawTime() < start + MotionDuration)
            return;
    }

    if (polymostMetalEnabled())
        polymostMetalFinishWork();
    else
        glFinish();

    const uint64_t now = rawTime();
    if (!start)
    {
        first = benchmarkPose;
        motionStart.store(now);
        injectMotion(metalWindow);
        return;
    }

    benchmarkFinished = true;
    FILE *file = std::fopen(benchmarkPath(), "w");
    if (!file) return;
    std::fprintf(file, "renderer,bpp,width,height,frames,elapsed_ns,x0,y0,x1,y1,maxfps,vsync\n");
    std::fprintf(file, "%d,%d,%d,%d,%llu,%llu,%d,%d,%d,%d,%d,%d\n# complete\n",
                 videoGetRenderMode(), bpp, xdim, ydim, count, now - start, first.x, first.y,
                 benchmarkPose.x, benchmarkPose.y, r_maxfps, vsync);
    std::fclose(file);
}

void polymostMetalBenchmarkPose(int x, int y, int z, int angle, int horizon, int sector)
{
    if (benchmarkPath())
        benchmarkPose = {x, y, z, angle, horizon, sector};
}
#endif

void polymostMetalSetSwapInterval(int interval)
{
    directSwapInterval = interval;
    if (metalLayer)
        metalLayer.displaySyncEnabled = interval != 0;
}
