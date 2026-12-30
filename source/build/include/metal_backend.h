#pragma once
#include <stdint.h>

// Requested graphics backend and optional 4K supersampling mode.
enum class MetalBackendMode { Off, Full, Direct };
extern MetalBackendMode g_metalBackend;
extern bool g_metalUhd;
extern bool g_metalProfile;
constexpr int MetalProfilePolymostAngle = 5;
extern int32_t g_metalProfileRenderer;
extern int32_t g_metalProfileUhd;

#ifdef EDUKE32_METAL_BACKEND
#include "SDL.h"

int metalSDLLoadLibrary(const char *);
void metalSDLUnloadLibrary();
SDL_Window *metalSDLCreateWindow(const char *, int, int, int, int, Uint32);
int metalSDLSetAttribute(SDL_GLattr, int);
SDL_GLContext metalSDLCreateContext(SDL_Window *);
void metalSDLDeleteContext(SDL_GLContext);
void *metalSDLGetProcAddress(const char *);
void metalSDLGetDrawableSize(SDL_Window *, int *, int *);
int metalSDLSetSwapInterval(int);
int metalSDLGetSwapInterval();
void metalSDLSwapWindow(SDL_Window *);
void *metalSDLNativeLayer();
void metalDrawableSize(int *width, int *height);
void metalBlitUhd(uint32_t source, int sw, int sh, int x, int y, int w, int h);
bool metalSelectRendererSurface(bool direct);
void metalMakeDirectCurrent();
void metalActivateWindow(SDL_Window *window);
#endif

inline bool metalBackendActive()
{
#ifdef EDUKE32_METAL_BACKEND
    return g_metalBackend != MetalBackendMode::Off;
#else
    return false;
#endif
}
