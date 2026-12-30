// Modified for the EDuke32 Metal beta on 2026-12-08, 2026-12-24, 2026-12-30.

/*
 Copyright (C) 2009 Jonathon Fowler <jf@jonof.id.au>
 Copyright (C) EDuke32 developers and contributors

 This program is free software; you can redistribute it and/or
 modify it under the terms of the GNU General Public License
 as published by the Free Software Foundation; either version 2
 of the License, or (at your option) any later version.

 This program is distributed in the hope that it will be useful,
 but WITHOUT ANY WARRANTY; without even the implied warranty of
 MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.

 See the GNU General Public License for more details.

 You should have received a copy of the GNU General Public License
 along with this program; if not, write to the Free Software
 Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

 */

/**
 * libSDL output driver for MultiVoc
 */

#include "driver_sdl.h"

#include "compat.h"
#include "multivoc.h"
#include "mutex.h"
#include "sdl_inc.h"
#include "vfs.h"

#if defined(__APPLE__) && defined(EDUKE32_METAL_BACKEND)
#define EDUKE32_COREAUDIO_PLAYBACK
#include "coreaudio_outputs.h"
#include <AudioToolbox/AudioToolbox.h>
#include <CoreFoundation/CoreFoundation.h>
#include <atomic>
#include <mutex>
#endif

#ifdef __ANDROID__
#include "duke3d.h"
#include "android.h"
#endif

enum
{
    SDLErr_Error   = -1,
    SDLErr_Ok      = 0,
    SDLErr_Uninitialised,
    SDLErr_InitSubSystem,
    SDLErr_OpenAudio
};

static int ErrorCode = SDLErr_Ok;
static int Initialised;
static int Playing;
#ifndef EDUKE32_COREAUDIO_PLAYBACK
static uint32_t StartedSDL;
#endif

static char *MixBuffer;
static int MixBufferSize;
static int MixBufferCount;
static int MixBufferCurrent;
static int MixBufferUsed;
static void (*MixCallBack)(void);

#if (SDL_MAJOR_VERSION >= 2) && !defined(EDUKE32_COREAUDIO_PLAYBACK)
static SDL_AudioDeviceID audio_dev;
#endif

#if SDL_MAJOR_VERSION >= 2
char SDLAudioDriverName[16];
char *SDLAudioDriverNameEnv;
#endif

static void fillData(void * userdata, Uint8 * ptr, int remaining)
{
    UNREFERENCED_PARAMETER(userdata);

    if (!MixBuffer || !MixCallBack)
      return;

    while (remaining > 0)
    {
        if (MixBufferUsed == MixBufferSize)
        {
            MixCallBack();
            MixBufferUsed = 0;

            if (++MixBufferCurrent >= MixBufferCount)
                MixBufferCurrent -= MixBufferCount;
        }

        while (remaining > 0 && MixBufferUsed < MixBufferSize)
        {
            auto sptr = MixBuffer + (MixBufferCurrent * MixBufferSize) + MixBufferUsed;
            int  len  = MixBufferSize - MixBufferUsed;

            if (remaining < len)
                len = remaining;

            memcpy(ptr, sptr, len);

            ptr += len;
            MixBufferUsed += len;
            remaining -= len;
        }
    }
}

#ifdef EDUKE32_COREAUDIO_PLAYBACK
static AudioDeviceID playbackDevice;
static AudioDeviceIOProcID playbackProc;
static AudioQueueRef playbackQueue;
static AudioQueueBufferRef playbackBuffers[3];
static std::atomic<bool> queueFeeding;
static constexpr UInt32 queueFrames = 512;
static SDL_AudioDeviceID silentDevice;
static std::mutex playbackLock;
static int playbackChannels;
#ifdef EDUKE32_METAL_QA
static bool tracePlayback;
static std::atomic<uint64_t> callbacks, frames, nonzeroSamples;
static std::atomic<unsigned> peakSample;

static void traceOutput(int16_t const *pcm, UInt32 frameCount)
{
    if (!tracePlayback)
        return;

    uint64_t nonzero = 0;
    unsigned peak = 0;
    for (UInt32 index = 0; index < frameCount * unsigned(playbackChannels); ++index)
    {
        const int magnitude = abs(int(pcm[index]));
        nonzero += magnitude != 0;
        peak = max(peak, unsigned(magnitude));
    }
    frames.fetch_add(frameCount, std::memory_order_relaxed);
    nonzeroSamples.fetch_add(nonzero, std::memory_order_relaxed);
    if (peak > peakSample.load(std::memory_order_relaxed))
        peakSample.store(peak, std::memory_order_relaxed);
}
#endif

static OSStatus enqueuePlayback(AudioQueueRef queue, AudioQueueBufferRef buffer)
{
    const UInt32 bytes = queueFrames * playbackChannels * sizeof(int16_t);
    buffer->mAudioDataByteSize = bytes;
    std::memset(buffer->mAudioData, 0, bytes);
    std::unique_lock<std::mutex> lock(playbackLock, std::try_to_lock);
    if (lock.owns_lock())
        fillData(nullptr, static_cast<Uint8 *>(buffer->mAudioData), bytes);
#ifdef EDUKE32_METAL_QA
    traceOutput(static_cast<int16_t *>(buffer->mAudioData), queueFrames);
#endif
    return AudioQueueEnqueueBuffer(queue, buffer, 0, nullptr);
}

static void queueOutput(void *, AudioQueueRef queue, AudioQueueBufferRef buffer)
{
#ifdef EDUKE32_METAL_QA
    if (tracePlayback)
        callbacks.fetch_add(1, std::memory_order_relaxed);
#endif
    if (queueFeeding.load(std::memory_order_acquire))
        enqueuePlayback(queue, buffer);
}

static OSStatus renderOutput(AudioObjectID, AudioTimeStamp const *, AudioBufferList const *,
                             AudioTimeStamp const *, AudioBufferList *output, AudioTimeStamp const *, void *)
{
    if (!output->mNumberBuffers)
        return noErr;

    UInt32 frameCount = UINT32_MAX;
    for (UInt32 i = 0; i < output->mNumberBuffers; ++i)
    {
        auto const &buffer = output->mBuffers[i];
        if (!buffer.mData || !buffer.mNumberChannels)
            continue;
        std::memset(buffer.mData, 0, buffer.mDataByteSize);
        frameCount = min(frameCount, buffer.mDataByteSize / (buffer.mNumberChannels * UInt32(sizeof(float))));
    }
    if (frameCount == UINT32_MAX)
        return noErr;

    std::unique_lock<std::mutex> lock(playbackLock, std::try_to_lock);
    if (!lock.owns_lock())
        return noErr;

    constexpr unsigned chunkCapacity = 256;
    int16_t pcm[chunkCapacity * 2];
    for (UInt32 offset = 0; offset < frameCount;)
    {
        const auto count = min(chunkCapacity, frameCount - offset);
        const auto bytes = count * unsigned(playbackChannels) * sizeof(*pcm);
        std::memset(pcm, 0, bytes);
        fillData(nullptr, reinterpret_cast<Uint8 *>(pcm), bytes);

        unsigned channel = 0;
        for (UInt32 i = 0; i < output->mNumberBuffers && channel < 2; ++i)
        {
            auto const &buffer = output->mBuffers[i];
            if (!buffer.mData)
                continue;
            auto *samples = static_cast<float *>(buffer.mData);
            for (unsigned c = 0; c < buffer.mNumberChannels && channel < 2; ++c, ++channel)
                for (UInt32 frame = 0; frame < count; ++frame)
                    samples[(offset + frame) * buffer.mNumberChannels + c] =
                        pcm[frame * playbackChannels + (playbackChannels == 1 ? 0 : channel)] * (1.f / 32768.f);
        }

#ifdef EDUKE32_METAL_QA
        traceOutput(pcm, count);
#endif
        offset += count;
    }

#ifdef EDUKE32_METAL_QA
    if (tracePlayback)
        callbacks.fetch_add(1, std::memory_order_relaxed);
#endif
    return noErr;
}

static int coreAudioError(char const *operation, OSStatus status)
{
    ErrorCode = SDLErr_OpenAudio;
    SDL_SetError("CoreAudio playback %s failed (%d)", operation, int(status));
    LOG_F(ERROR, "%s", SDL_GetError());
    return SDLErr_Error;
}

static int openSilentPlayback(int rate, int channels)
{
    // Keep the mixer clock running for silent sessions and hidden Metal QA.
    if (SDL_AudioInit("dummy") < 0)
        return SDLErr_Error;
    SDL_AudioSpec format = {};
    format.freq = rate;
    format.channels = channels;
    format.format = AUDIO_S16SYS;
    format.samples = 512;
    format.callback = fillData;
    silentDevice = SDL_OpenAudioDevice(nullptr, 0, &format, nullptr, 0);
    if (!silentDevice)
    {
        SDL_AudioQuit();
        return SDLErr_Error;
    }
    Initialised = 1;
    VLOG_F(LOG_ASS, "Audio output disabled for this session.");
    return SDLErr_Ok;
}

static int openPlayback(int *mixrate, int channels)
{
    if (channels != 1 && channels != 2)
        return coreAudioError("PCM format", kAudioDeviceUnsupportedFormatError);

    AudioDeviceID device = edukeDefaultAudioOutput();
    if (const char *saved = Bgetenv("EDUKE32_AUDIO_OUTPUT_UID"))
    {
        CFStringRef uid = CFStringCreateWithCString(nullptr, saved, kCFStringEncodingUTF8);
        device = uid ? edukeAudioOutputForUID(uid) : kAudioObjectUnknown;
        if (uid)
            CFRelease(uid);
    }
    const int halRate = edukeAudioPlaybackRate(device);
    // The distributed launcher runs hardened without audio-input entitlement.
    // Standalone engine invocations must retain the input-free HAL restriction.
    const bool allowQueue = Bgetenv("EDUKE32_METAL_BETA_LAUNCHER") != nullptr;
    const int rate = halRate ? halRate : (allowQueue ? edukeAudioQueueRate(device) : 0);
    if (!rate)
        return coreAudioError("find a compatible output device", kAudioDeviceUnsupportedFormatError);

    if (halRate)
    {
        // Use the direct HAL callback only on hardware with no input streams.
        const OSStatus status = AudioDeviceCreateIOProcID(device, renderOutput, nullptr, &playbackProc);
        if (status != noErr)
            return coreAudioError("register output callback", status);
    }
    else
    {
        // AudioQueueNewOutput opens a playback stream even on duplex hardware.
        CFStringRef uid = edukeCopyAudioDeviceString(device, kAudioDevicePropertyDeviceUID);
        if (!uid)
            return coreAudioError("read output UID", kAudioHardwareBadDeviceError);
        AudioStreamBasicDescription format = {};
        format.mSampleRate = rate;
        format.mFormatID = kAudioFormatLinearPCM;
        format.mFormatFlags = kAudioFormatFlagIsSignedInteger | kAudioFormatFlagIsPacked;
        format.mBytesPerPacket = format.mBytesPerFrame = channels * sizeof(int16_t);
        format.mFramesPerPacket = 1;
        format.mChannelsPerFrame = channels;
        format.mBitsPerChannel = 16;
        OSStatus status = AudioQueueNewOutput(&format, queueOutput, nullptr, nullptr, nullptr, 0, &playbackQueue);
        if (status == noErr)
            status = AudioQueueSetProperty(playbackQueue, kAudioQueueProperty_CurrentDevice, &uid, sizeof(uid));
        CFRelease(uid);
        for (auto &buffer : playbackBuffers)
            if (status == noErr)
                status = AudioQueueAllocateBuffer(playbackQueue, queueFrames * format.mBytesPerFrame, &buffer);
        if (status != noErr)
        {
            if (playbackQueue)
                AudioQueueDispose(playbackQueue, true);
            playbackQueue = nullptr;
            return coreAudioError("open playback queue", status);
        }
    }

    *mixrate = rate;
    playbackDevice = device;
    playbackChannels = channels;
#ifdef EDUKE32_METAL_QA
    tracePlayback = Bgetenv("EDUKE32_AUDIO_TRACE") != nullptr;
    callbacks = frames = nonzeroSamples = 0;
    peakSample = 0;
#endif
    Initialised = 1;

    char label[256] = {};
    if (CFStringRef name = edukeCopyAudioDeviceString(device, kAudioObjectPropertyName))
    {
        CFStringGetCString(name, label, sizeof(label), kCFStringEncodingUTF8);
        CFRelease(name);
    }
    VLOG_F(LOG_ASS, "Using CoreAudio %s output only on %s, %d Hz, %d channels", playbackQueue ? "AudioQueue" : "HAL", label, rate, channels);
    return SDLErr_Ok;
}
#endif

int SDLDrv_GetError(void) { return ErrorCode; }

const char *SDLDrv_ErrorString(int ErrorNumber)
{
    switch (ErrorNumber)
    {
        case SDLErr_Error:         return SDLDrv_ErrorString(ErrorCode);
        case SDLErr_Ok:            return "SDL Audio ok.";
        case SDLErr_Uninitialised: return "SDL Audio uninitialized.";
        case SDLErr_InitSubSystem: return "SDL Audio: error in Init or InitSubSystem.";
        case SDLErr_OpenAudio:     return "SDL Audio: error in OpenAudio.";
        default:                   return "Unknown SDL Audio error code.";
    }
}

#if SDL_MAJOR_VERSION >= 2
void SDLDrv_PCM_PrintDrivers(void)
{
    LOG_F(INFO, "Available audio drivers:");
#ifdef EDUKE32_COREAUDIO_PLAYBACK
    LOG_F(INFO, "coreaudio (default playback device)");
#else
    for (int i = 0; i < SDL_GetNumAudioDrivers(); ++i)
        LOG_F(INFO, "%s", SDL_GetAudioDriver(i));
#endif
}

int SDLDrv_PCM_CheckDriverName(char const *dev)
{
#ifdef EDUKE32_COREAUDIO_PLAYBACK
    return !Bstrcasecmp(dev, "coreaudio");
#else
    for (int i = 0; i < SDL_GetNumAudioDrivers(); ++i)
        if (!Bstrcasecmp(dev, SDL_GetAudioDriver(i)))
            return true;
    return false;
#endif
}

#ifdef EDUKE32_COREAUDIO_PLAYBACK
char const *SDLDrv_PCM_GetDriverName(void) { return "coreaudio"; }
#else
char const *SDLDrv_PCM_GetDriverName(void) { return SDL_GetCurrentAudioDriver(); }
static void SDLDrv_Cleanup(void) { DO_FREE_AND_NULL(SDLAudioDriverNameEnv); }
#endif
#endif

int SDLDrv_PCM_Init(int *mixrate, int *numchannels, void * initdata)
{
    UNREFERENCED_PARAMETER(initdata);

#ifdef EDUKE32_COREAUDIO_PLAYBACK
    if (Initialised)
        SDLDrv_PCM_Shutdown();
#ifdef EDUKE32_METAL_QA
    if (Bgetenv("EDUKE32_METAL_QA_HIDDEN"))
        return openSilentPlayback(*mixrate, *numchannels);
#endif
    if (Bgetenv("EDUKE32_AUDIO_DISABLED"))
        return openSilentPlayback(*mixrate, *numchannels);
    return openPlayback(mixrate, *numchannels);
#else
    Uint32 inited;
    int err = 0;

    if (Initialised)
        SDLDrv_PCM_Shutdown();
#if SDL_MAJOR_VERSION >= 2
    else if (SDLAudioDriverNameEnv == nullptr)
    {
        static int done;

        if (!done)
        {
            if (auto s = SDL_getenv("SDL_AUDIODRIVER"))
                SDLAudioDriverNameEnv = Xstrdup(s);
        }
    }

    if (SDLAudioDriverName[0])
        SDL_setenv("SDL_AUDIODRIVER", SDLAudioDriverName, true);
#endif

    inited = SDL_WasInit(SDL_INIT_AUDIO);

    if (!(inited & SDL_INIT_AUDIO))
    {
        err        = SDL_InitSubSystem(SDL_INIT_AUDIO);
        StartedSDL = SDL_WasInit(SDL_INIT_AUDIO);
    }

    if (err < 0)
    {
        ErrorCode = SDLErr_InitSubSystem;
        return SDLErr_Error;
    }

    int chunksize = 512;
#ifdef __ANDROID__
    chunksize = droidinfo.audio_buffer_size;
#endif

    SDL_AudioSpec spec = {};

    spec.freq = *mixrate;
    spec.format = AUDIO_S16SYS;
    spec.channels = *numchannels;
    spec.samples = chunksize;
    spec.callback = fillData;
    spec.userdata = nullptr;

    SDL_AudioSpec actual = {};

#if (SDL_MAJOR_VERSION >= 2)
    audio_dev = err = SDL_OpenAudioDevice(nullptr, 0, &spec, &actual, 0);
#else
    err = !SDL_OpenAudio(&spec, &actual);
#endif

#if SDL_MAJOR_VERSION >= 2
    // restore original value
    if (SDLAudioDriverNameEnv)
        SDL_setenv("SDL_AUDIODRIVER", SDLAudioDriverNameEnv, true);
#endif

    if (err == 0)
    {
        ErrorCode = SDLErr_OpenAudio;
        return SDLErr_Error;
    }

#if (SDL_MAJOR_VERSION >= 2)
    char *drivername = Xstrdup(SDL_GetCurrentAudioDriver());

    for (int i=0;drivername[i] != 0;++i)
        drivername[i] = toupperlookup[drivername[i]];

    auto devname = Xstrdup(SDL_GetAudioDeviceName(0, 0));
    auto pdevname = Bstrchr(devname, '(');

    if (pdevname)
    {
        auto rt = Bstrchr(pdevname++, ')');
        if (rt != nullptr) *rt = '\0';
    }
    else
        pdevname = devname;

    VLOG_F(LOG_ASS, "Using SDL %s driver on %s", drivername, pdevname);

    Xfree(devname);
    Xfree(drivername);
#else
    char drivernamestr[64] = "(error)";
    SDL_AudioDriverName(drivernamestr, sizeof(drivernamestr));
    VLOG_F(LOG_ASS, "Using SDL %s driver", drivernamestr);
    VLOG_F(LOG_ASS, "SDL %s driver", drivernamestr);

    if (actual.freq == 0 || actual.channels == 0)
    {
        // hack for when SDL said it opened the audio, but clearly didn't
        SDL_CloseAudio();
        ErrorCode = SDLErr_OpenAudio;
        return SDLErr_Error;
    }
#endif
    err = 0;

    *mixrate = actual.freq;
    if (actual.format == AUDIO_U8 || actual.format == AUDIO_S8)
    {
        ErrorCode = SDLErr_OpenAudio;
        err = 1;
    }

    *numchannels = actual.channels;
    if (actual.channels != 1 && actual.channels != 2)
    {
        ErrorCode = SDLErr_OpenAudio;
        err = 1;
    }

    if (err)
    {
        SDL_CloseAudio();
        return SDLErr_Error;
    }

    Initialised = 1;
    return SDLErr_Ok;
#endif
}

void SDLDrv_PCM_Shutdown(void)
{
    if (!Initialised)
        return;

#ifdef EDUKE32_COREAUDIO_PLAYBACK
    SDLDrv_PCM_StopPlayback();
    if (silentDevice)
    {
        SDL_CloseAudioDevice(silentDevice);
        SDL_AudioQuit();
        silentDevice = 0;
    }
    else if (playbackQueue)
    {
        AudioQueueDispose(playbackQueue, true);
        playbackQueue = nullptr;
    }
    else
    {
        AudioDeviceDestroyIOProcID(playbackDevice, playbackProc);
        playbackProc = nullptr;
        playbackDevice = kAudioObjectUnknown;
    }
    Initialised = 0;
#else
    if (StartedSDL)
        SDL_QuitSubSystem(StartedSDL);

    StartedSDL = 0;
    Initialised = 0;
#if SDL_MAJOR_VERSION >= 2
    SDLDrv_Cleanup();
#endif
#endif
}

int SDLDrv_PCM_BeginPlayback(char *BufferStart, int BufferSize,
                        int NumDivisions, void ( *CallBackFunc )( void ) )
{
    if (!Initialised)
    {
        ErrorCode = SDLErr_Uninitialised;
        return SDLErr_Error;
    }

    if (Playing)
        SDLDrv_PCM_StopPlayback();

    MixBuffer = BufferStart;
    MixBufferSize = BufferSize;
    MixBufferCount = NumDivisions;
    MixBufferCurrent = 0;
    MixBufferUsed = 0;
    MixCallBack = CallBackFunc;

    // prime the buffer
    MixCallBack();

#if defined(EDUKE32_COREAUDIO_PLAYBACK)
    if (silentDevice)
        SDL_PauseAudioDevice(silentDevice, 0);
    else if (playbackQueue)
    {
        OSStatus status = noErr;
        for (auto buffer : playbackBuffers)
            if (status == noErr)
                status = enqueuePlayback(playbackQueue, buffer);
        if (status == noErr)
        {
            queueFeeding.store(true, std::memory_order_release);
            status = AudioQueueStart(playbackQueue, nullptr);
        }
        if (status != noErr)
        {
            queueFeeding.store(false, std::memory_order_release);
            AudioQueueReset(playbackQueue);
            return coreAudioError("start playback queue", status);
        }
    }
    else
    {
        const OSStatus status = AudioDeviceStart(playbackDevice, playbackProc);
        if (status != noErr)
            return coreAudioError("start playback", status);
    }
#elif (SDL_MAJOR_VERSION >= 2)
    SDL_PauseAudioDevice(audio_dev, 0);
#else
    SDL_PauseAudio(0);
#endif
    Playing = 1;

    return SDLErr_Ok;
}

void SDLDrv_PCM_StopPlayback(void)
{
    if (!Initialised || !Playing)
        return;

#if defined(EDUKE32_COREAUDIO_PLAYBACK)
    if (silentDevice)
        SDL_PauseAudioDevice(silentDevice, 1);
    else
    {
        if (playbackQueue)
        {
            queueFeeding.store(false, std::memory_order_release);
            AudioQueueStop(playbackQueue, true);
        }
        else
            AudioDeviceStop(playbackDevice, playbackProc);
#ifdef EDUKE32_METAL_QA
        if (tracePlayback)
            LOG_F(INFO, "CoreAudio output trace: channels=%d callbacks=%llu frames=%llu nonzero_samples=%llu peak=%u",
                  playbackChannels, static_cast<unsigned long long>(callbacks.load()),
                  static_cast<unsigned long long>(frames.load()), static_cast<unsigned long long>(nonzeroSamples.load()),
                  peakSample.load());
#endif
    }
#elif (SDL_MAJOR_VERSION >= 2)
    SDL_PauseAudioDevice(audio_dev, 1);
#else
    SDL_PauseAudio(1);
#endif

    Playing = 0;
}

void SDLDrv_PCM_Lock(void)
{
#if defined(EDUKE32_COREAUDIO_PLAYBACK)
    if (silentDevice) SDL_LockAudioDevice(silentDevice);
    else playbackLock.lock();
#elif (SDL_MAJOR_VERSION >= 2)
    SDL_LockAudioDevice(audio_dev);
#else
    SDL_LockAudio();
#endif
}

void SDLDrv_PCM_Unlock(void)
{
#if defined(EDUKE32_COREAUDIO_PLAYBACK)
    if (silentDevice) SDL_UnlockAudioDevice(silentDevice);
    else playbackLock.unlock();
#elif (SDL_MAJOR_VERSION >= 2)
    SDL_UnlockAudioDevice(audio_dev);
#else
    SDL_UnlockAudio();
#endif
}
