#import <QuartzCore/CAMetalLayer.h>
#import <Cocoa/Cocoa.h>
#import <Metal/Metal.h>
#include "metal_backend.h"
#include "build.h"
#include "polymost.h"
#include "palette.h"
#include "polymost_metal.h"
#include "SDL_metal.h"
#include "SDL_syswm.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
#include <dlfcn.h>

MetalBackendMode g_metalBackend = MetalBackendMode::Off;
bool g_metalUhd = false;
bool g_metalProfile = false;
int32_t g_metalProfileRenderer = REND_POLYMOST;
int32_t g_metalProfileUhd = 1;

namespace {
using EGLHandle = void *;
using EGLInt = int;
using EGLBoolean = unsigned;
struct EGL {
    void *(*proc)(const char *);
    EGLBoolean (*initialize)(EGLHandle, EGLInt *, EGLInt *);
    EGLBoolean (*bindAPI)(unsigned);
    EGLBoolean (*chooseConfig)(EGLHandle, const EGLInt *, EGLHandle *, EGLInt, EGLInt *);
    EGLHandle (*createContext)(EGLHandle, EGLHandle, EGLHandle, const EGLInt *);
    EGLHandle (*createWindowSurface)(EGLHandle, EGLHandle, void *, const EGLInt *);
    EGLHandle (*createPbufferSurface)(EGLHandle, EGLHandle, const EGLInt *);
    EGLBoolean (*makeCurrent)(EGLHandle, EGLHandle, EGLHandle, EGLHandle);
    EGLBoolean (*swap)(EGLHandle, EGLHandle);
    EGLBoolean (*interval)(EGLHandle, EGLInt);
    EGLBoolean (*destroySurface)(EGLHandle, EGLHandle);
    EGLBoolean (*destroyContext)(EGLHandle, EGLHandle);
    EGLBoolean (*terminate)(EGLHandle);
    EGLInt (*error)();
} egl;
void *eglLib, *glesLib, *compatLib;
void *(*compatProc)(const char *);
SDL_Window *window;
SDL_MetalView view;
bool directSurfaceCurrent;
EGLHandle display, context, surface, pbufferSurface;
int swapInterval;
bool depthClamp;
#ifdef EDUKE32_METAL_QA
bool collectEvidence;
uint64_t frame, drawCalls, clearCalls, blitCalls;
uint64_t colorDraws, shadowDraws, presentDraws;
unsigned drawTarget;
std::unordered_map<unsigned, unsigned> attachments;
#endif
id<MTLDevice> actualDevice;
#ifdef EDUKE32_METAL_QA
void (*realBindFramebuffer)(unsigned,unsigned);
void (*realFramebufferTexture)(unsigned,unsigned,unsigned,unsigned,int);
void (*realFramebufferRenderbuffer)(unsigned,unsigned,unsigned,unsigned);
void countDraw() {
    if (!collectEvidence) return;
    ++drawCalls;
    const auto flags = attachments.find(drawTarget);
    if (!drawTarget) ++presentDraws;
    else if (flags != attachments.end() && flags->second == 2) ++shadowDraws;
    else ++colorDraws;
}
void bindFramebuffer(unsigned target,unsigned id) {
    if (target == 0x8d40 || target == 0x8ca9) drawTarget = id;
    realBindFramebuffer(target,id);
}
void noteAttachment(unsigned target,unsigned attachment,unsigned object) {
    if (!collectEvidence || (target != 0x8d40 && target != 0x8ca9) || !drawTarget) return;
    unsigned flag = attachment == 0x8ce0 ? 1 : attachment == 0x8d00 || attachment == 0x821a ? 2 : 0;
    if (object) attachments[drawTarget] |= flag;
    else attachments[drawTarget] &= ~flag;
}
void framebufferTexture(unsigned target,unsigned attachment,unsigned textureTarget,unsigned texture,int level) {
    noteAttachment(target,attachment,texture);
    realFramebufferTexture(target,attachment,textureTarget,texture,level);
}
void framebufferRenderbuffer(unsigned target,unsigned attachment,unsigned rbTarget,unsigned rb) {
    noteAttachment(target,attachment,rb);
    realFramebufferRenderbuffer(target,attachment,rbTarget,rb);
}
void (*realDrawArrays)(unsigned, int, int);
void (*realDrawElements)(unsigned, int, unsigned, const void *);
void (*realClear)(unsigned);
void (*realBlit)(int,int,int,int,int,int,int,int,unsigned,unsigned);
void drawArrays(unsigned mode,int first,int count) { countDraw(); realDrawArrays(mode,first,count); }
void drawElements(unsigned mode,int count,unsigned type,const void *indices) { countDraw(); realDrawElements(mode,count,type,indices); }
void clear(unsigned mask) { ++clearCalls; realClear(mask); }
void blit(int x,int y,int x1,int y1,int u,int v,int u1,int v1,unsigned mask,unsigned filter) {
    ++blitCalls; realBlit(x,y,x1,y1,u,v,u1,v1,mask,filter);
}
#endif
void *driver(const char *name) {
    void *raw = dlsym(glesLib, name);
    if (!raw) raw = egl.proc(name);
    if (!raw) return nullptr;
#ifdef EDUKE32_METAL_QA
    if (!strcmp(name,"glBindFramebuffer")) { realBindFramebuffer = reinterpret_cast<decltype(realBindFramebuffer)>(raw); return reinterpret_cast<void *>(bindFramebuffer); }
    if (!strcmp(name,"glFramebufferTexture2D")) { realFramebufferTexture = reinterpret_cast<decltype(realFramebufferTexture)>(raw); return reinterpret_cast<void *>(framebufferTexture); }
    if (!strcmp(name,"glFramebufferRenderbuffer")) { realFramebufferRenderbuffer = reinterpret_cast<decltype(realFramebufferRenderbuffer)>(raw); return reinterpret_cast<void *>(framebufferRenderbuffer); }
    if (!strcmp(name,"glDrawArrays")) { realDrawArrays = reinterpret_cast<decltype(realDrawArrays)>(raw); return reinterpret_cast<void *>(drawArrays); }
    if (!strcmp(name,"glDrawElements")) { realDrawElements = reinterpret_cast<decltype(realDrawElements)>(raw); return reinterpret_cast<void *>(drawElements); }
    if (!strcmp(name,"glClear")) { realClear = reinterpret_cast<decltype(realClear)>(raw); return reinterpret_cast<void *>(clear); }
    if (!strcmp(name,"glBlitFramebufferANGLE") || !strcmp(name,"glBlitFramebuffer")) {
        realBlit = reinterpret_cast<decltype(realBlit)>(raw); return reinterpret_cast<void *>(blit);
    }
#endif
    return raw;
}
void drawable(int *w,int *h) { SDL_Metal_GetDrawableSize(window,w,h); }
template<class T> T lookup(void *library,const char *name) { return reinterpret_cast<T>(dlsym(library,name)); }
[[noreturn]] void fail(const char *stage) {
    fprintf(stderr,"EDuke32 Metal backend failed at %s (SDL: %s, EGL: 0x%x)\n",stage,SDL_GetError(),egl.error?egl.error():0);
    fflush(stderr); _Exit(2);
}
void setupLibraries() {
    if (eglLib) return;
    const char *override = getenv("EDUKE32_METAL_DEPS");
    char *base = override ? nullptr : SDL_GetBasePath();
    if (!override && !base) fail("SDL_GetBasePath");
    const std::string path = override ? override : std::string(base) + "metal-deps";
    SDL_free(base);
    auto load = [&](const char *name) {
        char file[4096];
        int const length = snprintf(file, sizeof(file), "%s/%s", path.c_str(), name);
        if (length < 0 || static_cast<size_t>(length) >= sizeof(file))
            fail(name);
        void *lib = dlopen(file, RTLD_LOCAL|RTLD_NOW|RTLD_FIRST);
        if (!lib) { fprintf(stderr,"EDuke32 Metal dlopen %s: %s\n",file,dlerror()); fail(name); }
        return lib;
    };
    eglLib = load("angle/libEGL.dylib");
    glesLib = load("angle/libGLESv2.dylib");
    compatLib = load("gl4es/lib/libGL.dylib");
#define GET(member, key) egl.member = lookup<decltype(egl.member)>(eglLib, key); if (!egl.member) fail(key)
    GET(proc, "eglGetProcAddress"); GET(initialize,"eglInitialize"); GET(bindAPI,"eglBindAPI");
    GET(chooseConfig,"eglChooseConfig"); GET(createContext,"eglCreateContext"); GET(createWindowSurface,"eglCreateWindowSurface");
    GET(createPbufferSurface,"eglCreatePbufferSurface");
    GET(makeCurrent,"eglMakeCurrent"); GET(swap,"eglSwapBuffers"); GET(interval,"eglSwapInterval");
    GET(destroySurface,"eglDestroySurface"); GET(destroyContext,"eglDestroyContext"); GET(terminate,"eglTerminate"); GET(error,"eglGetError");
#undef GET
}
int loadGL(const char *) { setupLibraries(); return 0; }
void unloadGL() {}
SDL_Window *makeWindow(const char *title,int x,int y,int w,int h,Uint32 flags) {
    if (flags & SDL_WINDOW_OPENGL)
        flags = (flags & ~SDL_WINDOW_OPENGL) | SDL_WINDOW_METAL;
    return SDL_CreateWindow(title,x,y,w,h,flags);
}
int setAttribute(SDL_GLattr,int) { return 0; }
#ifdef EDUKE32_METAL_QA
void diagnosticMessage(unsigned, unsigned type, unsigned, unsigned, int, const char *message, const void *) {
    static unsigned count;
    if (type == 0x824c && count++ < 36)
        fprintf(stderr, "ANGLE GLES validation: %s\n", message);
}
#endif
SDL_GLContext makeContext(SDL_Window *target) {
    setupLibraries();
    window = target;
#ifdef EDUKE32_METAL_QA
    collectEvidence = getenv("EDUKE32_METAL_LOG") || getenv("EDUKE32_METAL_OUTPUT");
#endif
    const bool direct = g_metalBackend == MetalBackendMode::Direct;
    view = SDL_Metal_CreateView(window);
    if (!view) fail("SDL_Metal_CreateView");
    auto platform = reinterpret_cast<EGLHandle (*)(unsigned,void *,const EGLInt *)>(egl.proc("eglGetPlatformDisplayEXT"));
    static constexpr EGLInt end = 0x3038;
    const EGLInt attributes[] = {0x3203,0x3489,end}; // EGL_PLATFORM_ANGLE_TYPE_ANGLE = METAL
    display = platform ? platform(0x3202,nullptr,attributes) : nullptr;
    if (!display || !egl.initialize(display,nullptr,nullptr) || !egl.bindAPI(0x30a0))
        fail("EGL initialize forced ANGLE Metal");
    const EGLInt config[] = {0x3033,1 | 4,0x3040,0x40,0x3024,8,0x3023,8,0x3022,8,0x3021,8,
                             0x3025,24,0x3026,8,end};
    EGLHandle chosen = nullptr;
    EGLInt count = 0;
    if (!egl.chooseConfig(display,config,&chosen,1,&count) || !count) fail("eglChooseConfig");
    const EGLInt contextAttributes[] = {0x3098,3,end};
    context = egl.createContext(display,chosen,nullptr,contextAttributes);
    const EGLInt pbuffer[] = {0x3057,1,0x3056,1,end};
    pbufferSurface = egl.createPbufferSurface(display,chosen,pbuffer);
#ifdef EDUKE32_METAL_QA
    const bool benchmarkSurface = metalRendererBenchmark() && !direct;
    if (benchmarkSurface)
    {
        int width, height;
        drawable(&width, &height);
        const EGLInt output[] = {0x3057,width,0x3056,height,end};
        surface = egl.createPbufferSurface(display,chosen,output);
        fprintf(stderr, "EDuke32 QA EGL pbuffer %dx%d\n", width, height);
    }
    else
#endif
        surface = egl.createWindowSurface(display,chosen,SDL_Metal_GetLayer(view),nullptr);
    if (!context || !surface || !pbufferSurface || !egl.makeCurrent(display, surface, surface, context))
        fail("eglMakeCurrent (window)");
    directSurfaceCurrent = false;

    auto rawString = reinterpret_cast<const char *(*)(unsigned)>(driver("glGetString"));
    const char *renderer = rawString(0x1f01);
    const char *driverExtensions = rawString(0x1f03);
    depthClamp = driverExtensions && strstr(driverExtensions, "GL_EXT_depth_clamp");
    fprintf(stderr,"EDuke32 Metal GLES depth clamp extension=%d\n", depthClamp);
#ifdef EDUKE32_METAL_QA
    if (getenv("ION_FULL_METAL_GL_DEBUG") && driverExtensions && strstr(driverExtensions, "GL_KHR_debug")) {
        using Callback = decltype(&diagnosticMessage);
        auto setCallback = reinterpret_cast<void (*)(Callback,const void *)>(driver("glDebugMessageCallbackKHR"));
        auto rawEnable = reinterpret_cast<void (*)(unsigned)>(driver("glEnable"));
        if (setCallback && rawEnable) {
            setCallback(diagnosticMessage,nullptr);
            rawEnable(0x92e0); // GL_DEBUG_OUTPUT
            rawEnable(0x8242); // GL_DEBUG_OUTPUT_SYNCHRONOUS
        }
    }
#endif
    if (!renderer || !strstr(renderer,"Metal")) fail("ANGLE context is not Metal");
    auto queryDisplay = reinterpret_cast<EGLBoolean (*)(EGLHandle,EGLInt,intptr_t *)>(egl.proc("eglQueryDisplayAttribEXT"));
    auto queryDevice = reinterpret_cast<EGLBoolean (*)(EGLHandle,EGLInt,intptr_t *)>(egl.proc("eglQueryDeviceAttribEXT"));
    intptr_t deviceHandle = 0, metalDevice = 0;
    if (queryDisplay && queryDevice && queryDisplay(display,0x322c,&deviceHandle) &&
        queryDevice(reinterpret_cast<EGLHandle>(deviceHandle),0x34a6,&metalDevice))
        actualDevice = (__bridge id<MTLDevice>)(reinterpret_cast<void *>(metalDevice));
    fprintf(stderr,"EDuke32 Metal device via EGL: %s\n",actualDevice ? actualDevice.name.UTF8String : "not exposed");
    fprintf(stderr,"EDuke32 Metal compatibility surface: %s, GLES driver %s / %s\n",
#ifdef EDUKE32_METAL_QA
            direct || benchmarkSurface ? "offscreen pbuffer" : "CAMetalLayer",
#else
            direct ? "offscreen pbuffer" : "CAMetalLayer",
#endif
            renderer,rawString(0x1f02));

    auto initialize = lookup<void (*)()>(compatLib,"initialize_gl4es");
    auto setDriver = lookup<void (*)(void *(*)(const char *))>(compatLib,"set_getprocaddress");
    auto setSize = lookup<void (*)(void (*)(int *,int *))>(compatLib,"set_getmainfbsize");
    compatProc = lookup<decltype(compatProc)>(compatLib,"gl4es_GetProcAddress");
    if (!initialize || !setDriver || !setSize || !compatProc) fail("GL4ES symbols");
    setDriver(driver);
    setSize(drawable);
    initialize();
    return context;
}
void deleteContext(SDL_GLContext) {
    if (!context) return;
    egl.makeCurrent(display,nullptr,nullptr,nullptr);
    egl.destroySurface(display,surface);
    egl.destroySurface(display,pbufferSurface);
    egl.destroyContext(display,context);
    egl.terminate(display);
    context = surface = pbufferSurface = display = nullptr;
    if (view) SDL_Metal_DestroyView(view);
    view = nullptr;
    window = nullptr;
}
const char *getString(unsigned name) {
    auto getter = reinterpret_cast<const char *(*)(unsigned)>(compatProc("glGetString"));
    const char *value = getter(name);
    if (name != 0x1f03 || !value) return value;
    static std::string extensions;
    if (extensions.empty()) {
        extensions = std::string(value) + " GL_ARB_sync";
        if (depthClamp) extensions += " GL_ARB_depth_clamp";
    }
    return extensions.c_str();
}
void *getProc(const char *name) {
    if (!compatProc) return nullptr;
    if (!strcmp(name, "glGetString")) return reinterpret_cast<void *>(getString);
    if (!strcmp(name, "glIsSync") || !strcmp(name, "glFenceSync") ||
        !strcmp(name, "glDeleteSync") || !strcmp(name, "glClientWaitSync") ||
        !strcmp(name, "glWaitSync") || !strcmp(name, "glGetSynciv"))
        return driver(name);
    return compatProc(name);
}
void size(SDL_Window *target,int *w,int *h) { SDL_Metal_GetDrawableSize(target,w,h); }
int setInterval(int value) {
    if (!context || !egl.interval(display,value)) return -1;
    swapInterval=value; return 0;
}
int getInterval() { return swapInterval; }
void swap([[maybe_unused]] SDL_Window *target) {
#ifdef EDUKE32_METAL_QA
    if (metalRendererBenchmark())
    {
        // The GL paths have already converted the palette or blitted the UHD target.
        glFlush();
        metalRendererFrame();
        return;
    }
    auto before = lookup<void (*)(SDL_Window *)>(RTLD_DEFAULT,"ion_full_metal_before_present");
    auto after = lookup<const char *(*)(SDL_Window *,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t)>(
        RTLD_DEFAULT,"ion_full_metal_after_present");
    if (before) before(target);
    const auto start = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW);
#endif
    if (!egl.swap(display,surface)) fail("eglSwapBuffers");
#ifdef EDUKE32_METAL_QA
    const auto finish = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW);
    static bool tracing = false;
    MTLCaptureManager *manager = [MTLCaptureManager sharedCaptureManager];
    if (tracing) { [manager stopCapture]; tracing = false; }
    const char *trace = after ? after(target,start,finish,colorDraws,shadowDraws,presentDraws,drawCalls) : nullptr;
    char nativeTrace[4096];
    const char *output = getenv("EDUKE32_METAL_OUTPUT");
    if (!trace && output && getenv("EDUKE32_METAL_CAPTURE") && frame == 119 &&
        snprintf(nativeTrace, sizeof(nativeTrace), "%s/eduke32-angle-frame.gputrace", output) < (int)sizeof(nativeTrace))
        trace = nativeTrace;
    if (trace && actualDevice && [manager supportsDestination:MTLCaptureDestinationGPUTraceDocument]) {
        auto capture = [MTLCaptureDescriptor new];
        capture.captureObject = actualDevice;
        capture.destination = MTLCaptureDestinationGPUTraceDocument;
        capture.outputURL = [NSURL fileURLWithPath:@(trace)];
        NSError *error = nil;
        tracing = [manager startCaptureWithDescriptor:capture error:&error];
        fprintf(stderr,"EDuke32 Metal GPU capture start=%d %s\n", tracing, error ? error.localizedDescription.UTF8String : "");
    }
    ++frame;
    if (collectEvidence && (frame == 1 || frame % 120 == 0)) {
        auto getCGL = lookup<void *(*)()>(RTLD_DEFAULT,"CGLGetCurrentContext");
        fprintf(stderr,"EDuke32 Metal frame %llu: ANGLE GLES draws=%llu color=%llu depthOnly=%llu drawable=%llu clears=%llu blits=%llu system CGL current=%d\n",
                frame,drawCalls,colorDraws,shadowDraws,presentDraws,clearCalls,blitCalls,getCGL && getCGL()!=nullptr);
    }
    drawCalls=clearCalls=blitCalls=colorDraws=shadowDraws=presentDraws=0;
#endif
}
}
int metalSDLLoadLibrary(const char *path) {
    return g_metalBackend == MetalBackendMode::Off ? SDL_GL_LoadLibrary(path) : loadGL(path);
}
void metalSDLUnloadLibrary() {
    if (g_metalBackend == MetalBackendMode::Off) SDL_GL_UnloadLibrary();
}
SDL_Window *metalSDLCreateWindow(const char *title, int x, int y, int w, int h, Uint32 flags) {
    return g_metalBackend == MetalBackendMode::Off ? SDL_CreateWindow(title, x, y, w, h, flags)
                                                   : makeWindow(title, x, y, w, h, flags);
}
int metalSDLSetAttribute(SDL_GLattr attr, int value) {
    return g_metalBackend == MetalBackendMode::Off ? SDL_GL_SetAttribute(attr, value) : setAttribute(attr, value);
}
SDL_GLContext metalSDLCreateContext(SDL_Window *target) {
    return g_metalBackend == MetalBackendMode::Off ? SDL_GL_CreateContext(target) : makeContext(target);
}
void metalSDLDeleteContext(SDL_GLContext ctx) {
    if (g_metalBackend == MetalBackendMode::Off) SDL_GL_DeleteContext(ctx);
    else deleteContext(ctx);
}
void *metalSDLGetProcAddress(const char *name) {
    return g_metalBackend == MetalBackendMode::Off ? SDL_GL_GetProcAddress(name) : getProc(name);
}
void metalSDLGetDrawableSize(SDL_Window *target, int *w, int *h) {
    if (g_metalBackend == MetalBackendMode::Off) SDL_GL_GetDrawableSize(target, w, h);
    else size(target, w, h);
}
int metalSDLSetSwapInterval(int value) {
    if (g_metalBackend == MetalBackendMode::Direct) {
        swapInterval = value;
        polymostMetalSetSwapInterval(value);
        return 0;
    }
    return g_metalBackend == MetalBackendMode::Off ? SDL_GL_SetSwapInterval(value) : setInterval(value);
}
int metalSDLGetSwapInterval() {
    return g_metalBackend == MetalBackendMode::Off ? SDL_GL_GetSwapInterval() : getInterval();
}
void metalSDLSwapWindow(SDL_Window *target) {
    if (g_metalBackend == MetalBackendMode::Off) SDL_GL_SwapWindow(target);
    else if (g_metalBackend == MetalBackendMode::Full) swap(target);
}

void metalBlitUhd(uint32_t source, int sw, int sh, int x, int y, int w, int h)
{
    using BindFramebuffer = void (*)(unsigned, unsigned);
    using BlitFramebuffer = void (*)(int, int, int, int, int, int, int, int, unsigned, unsigned);
    static const auto bind = reinterpret_cast<BindFramebuffer>(driver("glBindFramebuffer"));
    static const auto blit = reinterpret_cast<BlitFramebuffer>(driver("glBlitFramebuffer"));
    bind(GL_READ_FRAMEBUFFER, source);
    blit(0, 0, sw, sh, x, y, x + w, y + h, GL_COLOR_BUFFER_BIT, GL_LINEAR);
    bind(GL_READ_FRAMEBUFFER, 0);
}

void metalDrawableSize(int *width, int *height)
{
    size(window, width, height);
}

void *metalSDLNativeLayer()
{
    return view ? SDL_Metal_GetLayer(view) : nullptr;
}

bool metalSelectRendererSurface(bool direct)
{
    if (!context || !surface || !pbufferSurface)
        return false;
    polymostMetalFinishWork();
    const auto target = direct ? pbufferSurface : surface;
    if (!egl.makeCurrent(display, target, target, context))
    {
        fprintf(stderr, "EDuke32 Metal surface switch failed: EGL 0x%x\n", egl.error());
        return false;
    }
    directSurfaceCurrent = direct;
    g_metalBackend = direct ? MetalBackendMode::Direct : MetalBackendMode::Full;
    metalSDLSetSwapInterval(swapInterval);
    return true;
}

void metalMakeDirectCurrent()
{
    if (directSurfaceCurrent)
        return;

    // Initialize ANGLE's draw state on the window before leaving it for the
    // pbuffer. Binding the window alone does not initialize its render pass.
    // This compatibility draw is never swapped or used by the direct renderer.
    polymost_resetProgram();
    fullscreen_tint_compat(0, 0, 0, 1);
    glFinish();
    if (!metalSelectRendererSurface(true))
        fail("eglMakeCurrent (pbuffer)");
}

void metalActivateWindow(SDL_Window *target)
{
    if (!metalBackendActive() || !target)
        return;
#ifdef EDUKE32_METAL_QA
    if (std::getenv("EDUKE32_QA_BACKGROUND"))
        return;
#endif
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    [NSApp activate];
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
    if (SDL_GetWindowWMInfo(target, &info) && info.subsystem == SDL_SYSWM_COCOA)
        [info.info.cocoa.window makeKeyAndOrderFront:nil];
}
