#import <AppKit/AppKit.h>
#include "coreaudio_outputs.h"
#include "metal-beta-audio.h"
#include "metal-beta-dialog.h"

static NSArray<NSDictionary *> *playbackOutputs(void)
{
    AudioObjectPropertyAddress property = edukeAudioProperty(kAudioHardwarePropertyDevices);
    UInt32 size = 0;
    if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &property, 0, NULL, &size) != noErr || !size)
        return @[];
    NSMutableData *items = [NSMutableData dataWithLength:size];
    if (AudioObjectGetPropertyData(kAudioObjectSystemObject, &property, 0, NULL, &size, items.mutableBytes) != noErr)
        return @[];

    NSMutableArray *outputs = [NSMutableArray array];
    const AudioDeviceID *devices = items.bytes;
    for (NSUInteger i = 0; i < size / sizeof(*devices); ++i)
    {
        AudioDeviceID device = devices[i];
        if (!edukeAudioQueueRate(device))
            continue;
        NSString *uid = CFBridgingRelease(edukeCopyAudioDeviceString(device, kAudioDevicePropertyDeviceUID));
        NSString *name = CFBridgingRelease(edukeCopyAudioDeviceString(device, kAudioObjectPropertyName));
        if (uid.length && name.length)
            [outputs addObject:@{@"uid":uid, @"name":name}];
    }
    return outputs;
}

EDuke32AudioChoice EDuke32ChooseAudioOutput(NSURL *support, BOOL showChoice)
{
    unsetenv("EDUKE32_AUDIO_DISABLED");
    NSURL *prefs = [support URLByAppendingPathComponent:@"Audio Output.plist"];
    NSDictionary *saved = [NSDictionary dictionaryWithContentsOfURL:prefs];
    NSString *uid = saved[@"DeviceUID"];
    if (![uid isKindOfClass:NSString.class] || !uid.length)
        uid = nil;

    AudioDeviceID systemOutput = edukeDefaultAudioOutput();
    BOOL systemOutputSupported = edukeAudioQueueRate(systemOutput);
    if (!showChoice)
    {
        if (uid && edukeAudioQueueRate(edukeAudioOutputForUID((__bridge CFStringRef)uid)))
        {
            setenv("EDUKE32_AUDIO_OUTPUT_UID", uid.UTF8String, 1);
            return EDuke32AudioReady;
        }
        if (!uid && systemOutputSupported)
        {
            unsetenv("EDUKE32_AUDIO_OUTPUT_UID");
            return EDuke32AudioReady;
        }
    }

    if (!EDuke32PrepareLauncherDialog())
        return EDuke32AudioCancelled;
    NSArray<NSDictionary *> *outputs = playbackOutputs();
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"EDuke32 playback output";
    if (!outputs.count && !systemOutputSupported)
    {
        alert.informativeText = @"No compatible audio output is available. You can connect one, or play this session without audio.";
        [alert addButtonWithTitle:@"Play Without Audio"];
        [alert addButtonWithTitle:@"Cancel"];
        if ([alert runModal] != NSAlertFirstButtonReturn)
            return EDuke32AudioCancelled;
        return EDuke32AudioPlaySilent;
    }

    alert.informativeText = @"Choose where EDuke32 plays music and sound effects. macOS audio settings stay the same. Hold Option at launch to change this choice.";
    NSPopUpButton *picker = [[NSPopUpButton alloc] initWithFrame:NSMakeRect(0, 0, 390, 26) pullsDown:NO];
    if (systemOutputSupported)
        [picker addItemWithTitle:@"macOS default output"];
    for (NSDictionary *output in outputs)
    {
        [picker addItemWithTitle:output[@"name"]];
        picker.lastItem.representedObject = output[@"uid"];
        if ([output[@"uid"] isEqual:uid])
            [picker selectItem:picker.lastItem];
    }
    alert.accessoryView = picker;
    [alert addButtonWithTitle:@"Use This Output"];
    [alert addButtonWithTitle:@"Cancel"];
    if ([alert runModal] != NSAlertFirstButtonReturn)
        return EDuke32AudioCancelled;

    uid = picker.selectedItem.representedObject;
    if (![@{@"DeviceUID": uid ?: @""} writeToURL:prefs error:nil])
    {
        NSAlert *failure = [NSAlert new];
        failure.messageText = @"Could not save the audio output choice.";
        [failure runModal];
        return EDuke32AudioCancelled;
    }
    if (uid)
        setenv("EDUKE32_AUDIO_OUTPUT_UID", uid.UTF8String, 1);
    else
        unsetenv("EDUKE32_AUDIO_OUTPUT_UID");
    return EDuke32AudioReady;
}
