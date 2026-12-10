#pragma once

#include <CoreAudio/CoreAudio.h>
#include <string.h>

static inline AudioObjectPropertyAddress edukeAudioProperty(AudioObjectPropertySelector selector)
{
    AudioObjectPropertyAddress property = { selector, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain };
    return property;
}

static inline AudioDeviceID edukeDefaultAudioOutput(void)
{
    AudioObjectPropertyAddress property = edukeAudioProperty(kAudioHardwarePropertyDefaultOutputDevice);
    AudioDeviceID device = kAudioObjectUnknown;
    UInt32 size = sizeof(device);
    if (AudioObjectGetPropertyData(kAudioObjectSystemObject, &property, 0, NULL, &size, &device) != noErr)
        return kAudioObjectUnknown;
    return device;
}

static inline Boolean edukeAudioPlaybackOnly(AudioDeviceID device)
{
    if (device == kAudioObjectUnknown)
        return false;
    AudioObjectPropertyAddress property = edukeAudioProperty(kAudioDevicePropertyStreams);
    property.mScope = kAudioObjectPropertyScopeInput;
    UInt32 size = 0;
    if (AudioObjectGetPropertyDataSize(device, &property, 0, NULL, &size) != noErr || size != 0)
        return false;
    property.mScope = kAudioObjectPropertyScopeOutput;
    return AudioObjectGetPropertyDataSize(device, &property, 0, NULL, &size) == noErr && size != 0;
}

static inline int edukeAudioPlaybackRate(AudioDeviceID device)
{
    if (!edukeAudioPlaybackOnly(device))
        return 0;
    AudioObjectPropertyAddress streams = edukeAudioProperty(kAudioDevicePropertyStreams);
    streams.mScope = kAudioObjectPropertyScopeOutput;
    AudioStreamID ids[64];
    UInt32 size = 0;
    if (AudioObjectGetPropertyDataSize(device, &streams, 0, NULL, &size) != noErr ||
        size == 0 || size > sizeof(ids) || size % sizeof(*ids) != 0 ||
        AudioObjectGetPropertyData(device, &streams, 0, NULL, &size, ids) != noErr)
        return 0;

    AudioObjectPropertyAddress formatProperty = edukeAudioProperty(kAudioStreamPropertyVirtualFormat);
    int rate = 0;
    unsigned channels = 0;
    for (UInt32 i = 0; i < size / sizeof(*ids); ++i)
    {
        AudioStreamBasicDescription format;
        memset(&format, 0, sizeof(format));
        UInt32 formatSize = sizeof(format);
        if (AudioObjectGetPropertyData(ids[i], &formatProperty, 0, NULL, &formatSize, &format) != noErr ||
            format.mFormatID != kAudioFormatLinearPCM ||
            format.mBitsPerChannel != 32 || !(format.mFormatFlags & kAudioFormatFlagIsFloat) ||
            !(format.mFormatFlags & kAudioFormatFlagIsPacked) || (format.mFormatFlags & kAudioFormatFlagIsBigEndian) ||
            !(format.mSampleRate >= 8000 && format.mSampleRate <= 192000) ||
            (rate && rate != (int)format.mSampleRate))
            return 0;
        rate = (int)format.mSampleRate;
        channels += format.mChannelsPerFrame;
    }
    return channels >= 2 ? rate : 0;
}

static inline int edukeAudioQueueRate(AudioDeviceID device)
{
    if (device == kAudioObjectUnknown)
        return 0;
    AudioObjectPropertyAddress streams = edukeAudioProperty(kAudioDevicePropertyStreams);
    streams.mScope = kAudioObjectPropertyScopeOutput;
    UInt32 size = 0;
    if (AudioObjectGetPropertyDataSize(device, &streams, 0, NULL, &size) != noErr || !size)
        return 0;

    AudioObjectPropertyAddress nominalRate = edukeAudioProperty(kAudioDevicePropertyNominalSampleRate);
    Float64 rate = 0;
    size = sizeof(rate);
    if (AudioObjectGetPropertyData(device, &nominalRate, 0, NULL, &size, &rate) != noErr ||
        !(rate >= 8000 && rate <= 192000))
        return 0;
    return (int)rate;
}

static inline AudioDeviceID edukeAudioOutputForUID(CFStringRef uid)
{
    AudioObjectPropertyAddress property = edukeAudioProperty(kAudioHardwarePropertyTranslateUIDToDevice);
    AudioDeviceID device = kAudioObjectUnknown;
    UInt32 size = sizeof(device);
    if (AudioObjectGetPropertyData(kAudioObjectSystemObject, &property, sizeof(uid), &uid, &size, &device) != noErr)
        return kAudioObjectUnknown;
    return device;
}

static inline CFStringRef edukeCopyAudioDeviceString(AudioDeviceID device, AudioObjectPropertySelector selector)
{
    AudioObjectPropertyAddress property = edukeAudioProperty(selector);
    CFStringRef value = NULL;
    UInt32 size = sizeof(value);
    if (AudioObjectGetPropertyData(device, &property, 0, NULL, &size, &value) != noErr)
        return NULL;
    return value;
}
