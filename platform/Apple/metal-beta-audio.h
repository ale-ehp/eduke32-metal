#pragma once
#import <Foundation/Foundation.h>

typedef NS_ENUM(NSInteger, EDuke32AudioChoice)
{
    EDuke32AudioCancelled,
    EDuke32AudioReady,
    EDuke32AudioPlaySilent,
};

EDuke32AudioChoice EDuke32ChooseAudioOutput(NSURL *support, BOOL showChoice);
