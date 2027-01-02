#import <AppKit/AppKit.h>
#include "metal-beta-dependencies.h"
#include "metal-beta-audio.h"
#include "metal-beta-dialog.h"
#include <errno.h>
#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>
#include <zlib.h>

static NSString *const BetaName = @"EDuke32 Metal Beta";
static NSApplicationActivationPolicy dialogPolicy = NSApplicationActivationPolicyRegular;
static BOOL allowDialogs, needsDialog;

// The engine creates its own NSApplication after execv. If the launcher
// already created one in the same process, RunningBoard can reject the
// engine's App Nap request with "Specified target process does not exist".
BOOL EDuke32PrepareLauncherDialog(void)
{
    if (!allowDialogs)
    {
        needsDialog = YES;
        return NO;
    }
    NSApplication *app = NSApplication.sharedApplication;
    [app setActivationPolicy:dialogPolicy];
    [app activate];
    return YES;
}

static void report(NSString *message)
{
    if (!EDuke32PrepareLauncherDialog())
        return;
    fprintf(stderr, "%s\n", message.UTF8String);
    NSAlert *alert = [NSAlert new];
    alert.messageText = BetaName;
    alert.informativeText = message;
    [alert runModal];
}

static NSSet<NSString *> *zipEntries(NSURL *url)
{
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:@"/usr/bin/unzip"];
    task.arguments = @[@"-Z1", url.path];
    NSPipe *pipe = [NSPipe pipe];
    task.standardOutput = pipe;
    task.standardError = [NSFileHandle fileHandleWithNullDevice];
    NSError *error;
    if (![task launchAndReturnError:&error])
        return nil;
    NSData *output = [pipe.fileHandleForReading readDataToEndOfFile];
    [task waitUntilExit];
    if (task.terminationStatus != 0)
        return nil;
    NSString *entries = [[NSString alloc] initWithData:output encoding:NSUTF8StringEncoding];
    if (!entries)
        return nil;
    return [NSSet setWithArray:[entries.lowercaseString componentsSeparatedByCharactersInSet:NSCharacterSet.newlineCharacterSet]];
}

static uLong archiveCRC(NSData *contents)
{
    uLong checksum = crc32(0, Z_NULL, 0);
    const Bytef *cursor = contents.bytes;
    for (NSUInteger offset = 0; offset < contents.length;)
    {
        const uInt count = (uInt)MIN((NSUInteger)(1 << 20), contents.length - offset);
        checksum = crc32(checksum, cursor + offset, count);
        offset += count;
    }
    return checksum;
}

static BOOL isShadowWarriorArchive(NSURL *url)
{
    // Base editions recognized by VoidSW's built-in group scanner.
    static const struct { NSUInteger size; uint32_t crc; } editions[] = {
        {47536148, 0x7545319F}, {47536148, 0xD4A1E153}, {47536148, 0x3EE68767}, {47537951, 0x1A8776D2},
        {25702245, 0xDAA6BECE}, {25833456, 0xF21A6B35}, {26056769, 0x08A7FA1F}, {26056769, 0x4227F535},
    };
    NSNumber *size = nil;
    if (![url getResourceValue:&size forKey:NSURLFileSizeKey error:nil])
        return NO;
    for (NSUInteger i = 0; i < sizeof(editions) / sizeof(*editions); ++i)
    {
        if (editions[i].size != size.unsignedIntegerValue)
            continue;
        NSData *bytes = [NSData dataWithContentsOfURL:url options:NSDataReadingMappedIfSafe error:nil];
        if (!bytes || bytes.length != size.unsignedIntegerValue)
            return NO;
        uLong crc = archiveCRC(bytes);
        for (; i < sizeof(editions) / sizeof(*editions); ++i)
            if (editions[i].size == bytes.length && editions[i].crc == crc)
                return YES;
        return NO;
    }
    return NO;
}

static NSString *gameAt(NSURL *url)
{
    NSFileHandle *handle = [NSFileHandle fileHandleForReadingAtPath:url.path];
    if (!handle)
        return nil;
    NSData *magic = [handle readDataOfLength:12];
    [handle closeFile];
    if (magic.length == 12 && memcmp(magic.bytes, "KenSilverman", 12) == 0 &&
        [url.pathExtension caseInsensitiveCompare:@"grp"] == NSOrderedSame)
    {
        if ([url.lastPathComponent caseInsensitiveCompare:@"duke3d.grp"] == NSOrderedSame)
            return @"DukeNukem3D";
        if (isShadowWarriorArchive(url))
            return @"ShadowWarrior";
    }
    if (magic.length < 4 || memcmp(magic.bytes, "PK\x03\x04", 4) != 0 ||
        [url.pathExtension caseInsensitiveCompare:@"grp"] != NSOrderedSame)
        return nil;

    NSSet *entries = zipEntries(url);
    if (![entries containsObject:@"scripts/main.con"])
        return nil;
    if ([entries containsObject:@"ashock.def"])
        return @"Aftershock";
    if ([entries containsObject:@"fury.def"])
        return @"IonFury";
    return nil;
}

static NSString *gameName(NSString *game)
{
    NSDictionary *names = @{@"DukeNukem3D": @"Duke Nukem 3D", @"IonFury": @"Ion Fury", @"Aftershock": @"Ion Fury: Aftershock", @"ShadowWarrior": @"Shadow Warrior"};
    return names[game];
}

static NSMutableArray<NSDictionary *> *gameChoicesAt(NSURL *url)
{
    NSFileManager *fm = NSFileManager.defaultManager;
    BOOL isFolder;
    if (![fm fileExistsAtPath:url.path isDirectory:&isFolder])
        return nil;
    NSArray<NSURL *> *files;
    if (isFolder)
        files = [fm contentsOfDirectoryAtURL:url.URLByResolvingSymlinksInPath includingPropertiesForKeys:nil
                                     options:NSDirectoryEnumerationSkipsHiddenFiles error:nil];
    else
        files = @[url];
    NSMutableArray<NSDictionary *> *choices = [NSMutableArray array];
    NSMutableSet<NSString *> *seen = [NSMutableSet set];
    for (NSURL *file in files)
    {
        if ([file.pathExtension caseInsensitiveCompare:@"grp"] != NSOrderedSame)
            continue;
        // Check the same file the profile will reopen. SW's size check would
        // otherwise measure the link while the CRC reads its target.
        NSURL *archive = file.URLByResolvingSymlinksInPath;
        if (!archive.path.length || [seen containsObject:archive.path])
            continue;
        [seen addObject:archive.path];
        NSString *game = gameAt(archive);
        if (game)
            [choices addObject:@{@"Game": game, @"Archive": archive.path}];
    }
    return choices;
}

static NSDictionary *selectionAt(NSURL *url, BOOL *cancelled)
{
    NSMutableArray<NSDictionary *> *choices = gameChoicesAt(url);
    if (choices.count <= 1)
        return choices.firstObject;
    if (!EDuke32PrepareLauncherDialog())
        return nil;
    NSSize size = NSMakeSize(400, 26);
    NSPopUpButton *games = [[NSPopUpButton alloc] initWithFrame:NSMakeRect(0, 0, size.width, size.height) pullsDown:NO];
    [choices sortUsingComparator:^NSComparisonResult(NSDictionary *first, NSDictionary *second) {
        NSComparisonResult byTitle = [gameName(first[@"Game"]) localizedStandardCompare:gameName(second[@"Game"])];
        return byTitle == NSOrderedSame ? [first[@"Archive"] compare:second[@"Archive"] options:NSLiteralSearch] : byTitle;
    }];
    NSCountedSet *titles = [[NSCountedSet alloc] initWithArray:[choices valueForKey:@"Game"]];
    NSMutableDictionary<NSString *, NSNumber *> *copies = [NSMutableDictionary dictionary];
    for (NSDictionary *choice in choices)
    {
        NSString *game = choice[@"Game"];
        NSString *title = gameName(game);
        BOOL duplicate = [titles countForObject:game] > 1;
        if (duplicate)
        {
            NSInteger copy = [copies[game] integerValue] + 1;
            copies[game] = @(copy);
            title = [NSString stringWithFormat:@"%@ (copy %ld)", title, (long)copy];
        }
        [games addItemWithTitle:title];
        games.lastItem.representedObject = choice;
        if (duplicate)
            games.lastItem.toolTip = choice[@"Archive"];
    }
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"Choose a game";
    [alert addButtonWithTitle:@"Play"];
    [alert addButtonWithTitle:@"Cancel"];
    alert.accessoryView = games;
    if ([alert runModal] != NSAlertFirstButtonReturn)
    {
        *cancelled = YES;
        return nil;
    }
    return games.selectedItem.representedObject;
}

static NSDictionary *chooseData(NSURL *initialFolder)
{
    if (!EDuke32PrepareLauncherDialog())
        return nil;
    for (;;)
    {
        NSOpenPanel *panel = [NSOpenPanel openPanel];
        panel.title = @"Choose EDuke32 game data";
        panel.message = @"Choose the folder where you installed Duke Nukem 3D, Ion Fury, Aftershock, or Shadow Warrior. You can also select a game data file directly.";
        panel.prompt = @"Choose Data";
        panel.canChooseDirectories = YES;
        panel.canChooseFiles = YES;
        panel.allowsMultipleSelection = NO;
        if (initialFolder)
            panel.directoryURL = initialFolder;
        if ([panel runModal] != NSModalResponseOK)
            return nil;
        BOOL cancelled = NO;
        NSDictionary *chosen = selectionAt(panel.URL, &cancelled);
        if (chosen || cancelled)
            return chosen;
        report(@"No supported game data was found here. Choose the folder where the game was installed.");
    }
}

static NSArray<NSString *> *gameOrder(void)
{
    return @[@"DukeNukem3D", @"IonFury", @"Aftershock", @"ShadowWarrior"];
}

static NSDictionary<NSString *, NSString *> *registeredArchives(NSDictionary *saved)
{
    NSMutableDictionary *archives = [NSMutableDictionary dictionary];
    NSDictionary *known = [saved[@"Archives"] isKindOfClass:NSDictionary.class] ? saved[@"Archives"] : nil;
    for (NSString *game in gameOrder())
    {
        if ([known[game] isKindOfClass:NSString.class] && [known[game] length])
            archives[game] = known[game];
    }

    // The 0.1.6 launcher stored just the active game and archive.
    NSString *active = saved[@"Game"];
    NSString *archive = saved[@"Archive"];
    if ([active isKindOfClass:NSString.class] && [gameOrder() containsObject:active] &&
        [archive isKindOfClass:NSString.class] && archive.length)
        archives[active] = archive;
    return archives;
}

static BOOL saveGameSelection(NSURL *prefs, NSString *game, NSString *archive, NSError **error)
{
    // Do not lock the plist itself: the atomic write replaces its inode.
    NSURL *lock = [[prefs URLByDeletingLastPathComponent] URLByAppendingPathComponent:@"Game.lock"];
    int fd = open(lock.fileSystemRepresentation, O_CREAT | O_RDWR, 0600);
    if (fd < 0)
    {
        *error = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:nil];
        return NO;
    }

    int locked;
    do
        locked = flock(fd, LOCK_EX);
    while (locked < 0 && errno == EINTR);

    BOOL saved = NO;
    if (locked < 0)
    {
        *error = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:nil];
    }
    else
    {
        NSDictionary *latest = [NSDictionary dictionaryWithContentsOfURL:prefs];
        NSMutableDictionary *archives = [registeredArchives(latest) mutableCopy];
        archives[game] = archive;
        NSDictionary *updated = @{@"Game":game, @"Archive":archive, @"Archives":archives};
        saved = [updated isEqual:latest] || [updated writeToURL:prefs error:error];
    }
    close(fd);
    return saved;
}

static NSDictionary *validGame(NSString *game, NSString *archive)
{
    if (!archive.length || ![gameAt([NSURL fileURLWithPath:archive]) isEqual:game])
        return nil;
    return @{@"Game":game, @"Archive":archive};
}

static NSDictionary *chooseRegisteredGame(NSDictionary<NSString *, NSString *> *archives,
                                          NSString *active, NSURL *initialFolder)
{
    if (!archives.count)
        return chooseData(initialFolder);

    if (!EDuke32PrepareLauncherDialog())
        return nil;
    NSPopUpButton *games = [[NSPopUpButton alloc] initWithFrame:NSMakeRect(0, 0, 420, 26) pullsDown:NO];
    for (NSString *game in gameOrder())
    {
        NSString *archive = archives[game];
        if (!archive)
            continue;
        NSString *label = gameName(game);
        if (!validGame(game, archive))
            label = [label stringByAppendingString:@" (data unavailable)"];
        [games addItemWithTitle:label];
        games.lastItem.representedObject = game;
        if ([game isEqual:active])
            [games selectItem:games.lastItem];
    }

    NSAlert *alert = [NSAlert new];
    alert.messageText = @"Choose an EDuke32 game";
    alert.informativeText = @"Select a game, or choose its installation folder to add or update it. Each game keeps its own settings and saves.";
    alert.accessoryView = games;
    [alert addButtonWithTitle:@"Use Selected Game"];
    [alert addButtonWithTitle:@"Choose Game Folder…"];
    [alert addButtonWithTitle:@"Cancel"];
    NSModalResponse response = [alert runModal];
    if (response == NSAlertFirstButtonReturn)
    {
        NSString *game = games.selectedItem.representedObject;
        NSString *archive = archives[game];
        NSDictionary *selection = validGame(game, archive);
        if (selection)
            return selection;
        report(@"That game’s data is unavailable. Choose its new installation folder.");
        return chooseData([[NSURL fileURLWithPath:archive] URLByDeletingLastPathComponent]);
    }
    if (response == NSAlertSecondButtonReturn)
        return chooseData(initialFolder);
    return nil;
}

static BOOL prepareProfile(NSURL *folder, NSURL *archive, NSString *game, NSError **error)
{
    NSFileManager *fm = NSFileManager.defaultManager;
    if (![fm createDirectoryAtURL:folder withIntermediateDirectories:YES attributes:@{NSFilePosixPermissions: @0700} error:error])
        return NO;
    if ([game isEqual:@"DukeNukem3D"] || [game isEqual:@"ShadowWarrior"])
        return YES;

    // Keep a fallback in the profile. EDuke32 parses the real .grpinfo files
    // and gives a matching record precedence over this generated one.
    NSData *contents = [NSData dataWithContentsOfURL:archive options:NSDataReadingMappedIfSafe error:error];
    if (!contents)
        return NO;
    uLong checksum = archiveCRC(contents);
    // The VFS hides duplicate basenames before the scanner can compare
    // records. Keep the generated file outside the *.grpinfo search.
    NSURL *metadata = [folder URLByAppendingPathComponent:@"selected-game.grpinfo.fallback"];
    BOOL aftershock = [game isEqual:@"Aftershock"];
    NSString *header = [NSString stringWithFormat:@"grpinfo { name \"%@\" scriptname \"scripts/main.con\" defname \"%@\" ",
                        aftershock ? @"Ion Fury: Aftershock" : @"Ion Fury", aftershock ? @"ashock.def" : @"fury.def"];
    NSString *info = [NSString stringWithFormat:@"%@size %lu crc 0x%08lX flags 1664 dependency 0 }\n", header,
                      (unsigned long)contents.length, checksum];
    // Older launchers used the same layout for every release of the game.
    // A changed archive can have a different size and CRC on the first run.
    NSURL *legacy = [folder URLByAppendingPathComponent:@"selected-game.grpinfo"];
    NSString *old = [NSString stringWithContentsOfURL:legacy encoding:NSUTF8StringEncoding error:nil];
    NSString *previous = [NSString stringWithContentsOfURL:metadata encoding:NSUTF8StringEncoding error:nil];
    if (![previous isEqualToString:info] &&
        ![info writeToURL:metadata atomically:YES encoding:NSUTF8StringEncoding error:error])
        return NO;
    if (![old hasPrefix:header])
        return YES;
    NSString *tail = [old substringFromIndex:header.length];
    if ([tail rangeOfString:@"\\Asize [0-9]+ crc 0x[0-9A-F]{8} flags 1664 dependency 0 \\}\n\\z"
                   options:NSRegularExpressionSearch].location == NSNotFound)
        return YES;
    // Keep an older archive's metadata outside the scanner's search.
    if (![old isEqualToString:info])
        return [fm moveItemAtURL:legacy toURL:[legacy URLByAppendingPathExtension:NSUUID.UUID.UUIDString] error:error];
    return [fm removeItemAtURL:legacy error:error];
}

static int launchGame(int argc, char **argv, BOOL optionHeld, BOOL helper, NSDictionary *selection)
{
    @autoreleasepool
    {
        NSFileManager *fm = NSFileManager.defaultManager;
        NSString *testSupport = NSProcessInfo.processInfo.environment[@"EDUKE32_METAL_BETA_SUPPORT"];
        NSURL *support = testSupport.length ? [NSURL fileURLWithPath:testSupport isDirectory:YES]
                                          : [[fm URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject
                                               URLByAppendingPathComponent:BetaName isDirectory:YES];
        NSURL *prefs = [support URLByAppendingPathComponent:@"Game.plist" isDirectory:NO];

        BOOL choose = NO, showDependencies = NO, checkDependencies = NO, chooseAudio = NO, forceSetup = NO;
        BOOL chooseFromSetup = NO;
        NSURL *explicitURL = nil;
        NSMutableArray<NSString *> *extra = [NSMutableArray array];
        for (int i = 1; i < argc; ++i)
        {
            NSString *arg = @(argv[i]);
            if ([arg isEqual:@"--choose-game"])
                choose = YES;
            else if ([arg isEqual:@"--choose-game-from-setup"])
            {
                choose = YES;
                chooseFromSetup = YES;
            }
            else if ([arg isEqual:@"--setup"])
                forceSetup = YES;
            else if ([arg isEqual:@"--dependencies"])
                showDependencies = YES;
            else if ([arg isEqual:@"--audio-output"])
                chooseAudio = YES;
            else if ([arg isEqual:@"--check-dependencies"])
                checkDependencies = YES;
            else if ([arg isEqual:@"--game-data"] && i + 1 < argc)
                explicitURL = [NSURL fileURLWithPath:@(argv[++i])];
            else if (![arg hasPrefix:@"-psn_"])
                [extra addObject:arg];
        }

        // Audio Output can also start a silent session. Keep its AppKit work
        // in the helper so the process that calls execv has no NSApplication.
        allowDialogs = helper || chooseFromSetup || showDependencies;
        if (selection)
        {
            explicitURL = [NSURL fileURLWithPath:selection[@"Archive"]];
            forceSetup = [selection[@"Setup"] boolValue];
            optionHeld = NO;
        }
        if (chooseFromSetup)
            dialogPolicy = NSApplicationActivationPolicyAccessory;
        NSDictionary *saved = [NSDictionary dictionaryWithContentsOfURL:prefs];
        NSString *active = [saved[@"Game"] isKindOfClass:NSString.class] ? saved[@"Game"] : nil;
        NSDictionary *requested = nil;
        BOOL cancelled = NO;
        if (!checkDependencies && optionHeld && !choose && !showDependencies && !chooseAudio && !forceSetup)
        {
            if (!EDuke32PrepareLauncherDialog())
                return 0;
            // --game-data can override the saved game in either direction.
            if (explicitURL)
            {
                requested = selectionAt(explicitURL, &cancelled);
                if (cancelled)
                    return 0;
            }
            NSAlert *options = [NSAlert new];
            options.messageText = BetaName;
            // VoidSW is built without the EDuke32 startup window.
            NSString *target = explicitURL ? requested[@"Game"] : active;
            BOOL const voidsw = [target isEqual:@"ShadowWarrior"];
            if (voidsw)
                options.informativeText = @"In Shadow Warrior, change video settings under Options → Screen Menu.";
            [options addButtonWithTitle:voidsw ? @"Play Shadow Warrior" : @"Startup Setup…"];
            [options addButtonWithTitle:@"Choose Game"];
            [options addButtonWithTitle:@"Dependencies…"];
            [options addButtonWithTitle:@"Audio Output…"];
            [options addButtonWithTitle:@"Cancel"];
            NSModalResponse choice = [options runModal];
            if (choice == NSAlertFirstButtonReturn + 4 || choice == NSModalResponseAbort)
                return 0;
            forceSetup = !voidsw && choice == NSAlertFirstButtonReturn;
            choose = choice == NSAlertSecondButtonReturn;
            if (choose)
                explicitURL = nil;
            showDependencies = choice == NSAlertThirdButtonReturn;
            chooseAudio = choice == NSAlertFirstButtonReturn + 3;
        }

        NSURL *runtime = nil;
        BOOL silent = [selection[@"Silent"] boolValue];
        if (!chooseFromSetup)
        {
            int dependencyStatus;
            runtime = EDuke32CheckDependencies(NSBundle.mainBundle.bundleURL, support,
                                                       showDependencies, checkDependencies, &dependencyStatus);
            if (!runtime || showDependencies || checkDependencies)
                return dependencyStatus;
            if (!silent)
            {
                EDuke32AudioChoice result = EDuke32ChooseAudioOutput(support, chooseAudio);
                if (result == EDuke32AudioCancelled || (chooseAudio && result == EDuke32AudioReady))
                    return 0;
                silent = result == EDuke32AudioPlaySilent;
            }
        }

        NSDictionary<NSString *, NSString *> *archives = registeredArchives(saved);
        NSString *activeArchive = active ? archives[active] : nil;
        if (chooseFromSetup)
        {
            NSDictionary<NSString *, NSString *> *environment = NSProcessInfo.processInfo.environment;
            active = environment[@"EDUKE32_METAL_BETA_ACTIVE_GAME"];
            activeArchive = environment[@"EDUKE32_METAL_BETA_ACTIVE_ARCHIVE"];
        }
        NSDictionary *current = validGame(active, activeArchive);
        NSDictionary *cfg = explicitURL ? (requested ?: selectionAt(explicitURL, &cancelled)) : choose ? nil : current;
        if (needsDialog)
            return 0;
        if (explicitURL && !cfg)
        {
            if (cancelled)
                return 0;
            report(@"The game archive or directory specified by --game-data is missing or unsupported.");
            return 2;
        }
        if (!cfg)
        {
            NSString *seed = testSupport.length ? NSProcessInfo.processInfo.environment[@"EDUKE32_METAL_BETA_TEST_DATA"] : nil;
            NSURL *initialFolder = seed.length ? [NSURL fileURLWithPath:seed isDirectory:YES] : nil;
            if (!initialFolder && activeArchive)
                initialFolder = [[NSURL fileURLWithPath:activeArchive] URLByDeletingLastPathComponent];
            cfg = chooseRegisteredGame(archives, active, initialFolder);
        }

        // The Setup window owns the selection until the chooser returns. An
        // empty result means Cancel or reselecting the already active title.
        if (chooseFromSetup)
        {
            if (cfg && ![cfg isEqual:current])
                fputs([cfg[@"Archive"] fileSystemRepresentation], stdout);
            return 0;
        }
        if (!cfg)
            return 0;

        if (helper)
        {
            // Return choices only. The original process rechecks the bundle,
            // audio device and archive before writing the game profile.
            NSDictionary *reply = @{@"Archive":cfg[@"Archive"], @"Setup":@(forceSetup),
                                    @"Silent":@(silent)};
            NSData *data = [NSJSONSerialization dataWithJSONObject:reply options:0 error:nil];
            return data && fwrite(data.bytes, 1, data.length, stdout) == data.length ? 0 : 2;
        }

        // A terminal error may still need an alert, but must never trigger
        // another selection or retry a failed execv.
        allowDialogs = YES;
        NSString *game = cfg[@"Game"];
        NSURL *archive = [NSURL fileURLWithPath:cfg[@"Archive"]];
        NSURL *profile = [[support URLByAppendingPathComponent:@"Profiles" isDirectory:YES]
                           URLByAppendingPathComponent:game isDirectory:YES];
        NSError *error = nil;
        if (!prepareProfile(profile, archive, game, &error))
        {
            report([NSString stringWithFormat:@"Cannot prepare the isolated game profile. %@", error.localizedDescription ?: @""]);
            return 2;
        }

        if (!saveGameSelection(prefs, game, archive.path, &error))
        {
            report([NSString stringWithFormat:@"Cannot write the isolated game profile. %@", error.localizedDescription ?: @""]);
            return 2;
        }
        if (chdir(profile.fileSystemRepresentation) != 0)
        {
            report([NSString stringWithFormat:@"Cannot enter the isolated game profile. %s", strerror(errno)]);
            return 2;
        }

        BOOL shadowWarrior = [game isEqual:@"ShadowWarrior"];
        NSString *executable = shadowWarrior ? @"Contents/MacOS/voidsw" : @"Contents/MacOS/eduke32";
        NSURL *engine = [runtime URLByAppendingPathComponent:executable isDirectory:NO];
        NSString *dataDirectory = archive.URLByDeletingLastPathComponent.path;
        NSMutableArray<NSString *> *arguments = [@[engine.path, @"-usecwd"] mutableCopy];
        if (shadowWarrior)
        {
            setenv("SWGRP", archive.lastPathComponent.fileSystemRepresentation, 1);
            [arguments addObjectsFromArray:@[@"-nosetup", @"-metal", [@"-j" stringByAppendingString:dataDirectory]]];
        }
        else
        {
            [arguments addObjectsFromArray:@[@"-metal-profile", @"-noautoload", @"-j", dataDirectory,
                                            @"-gamegrp", archive.lastPathComponent]];
            if (forceSetup)
                [arguments addObject:@"-setup"];
        }
        [arguments addObjectsFromArray:extra];
        if (silent)
        {
            unsetenv("EDUKE32_AUDIO_OUTPUT_UID");
            setenv("EDUKE32_AUDIO_DISABLED", "1", 1);
        }
        setenv("EDUKE32_METAL_BETA_FIXED_GAME", "1", 1);
        setenv("EDUKE32_METAL_BETA_ACTIVE_GAME", game.UTF8String, 1);
        setenv("EDUKE32_METAL_BETA_ACTIVE_ARCHIVE", archive.fileSystemRepresentation, 1);
        setenv("EDUKE32_METAL_BETA_LAUNCHER", NSBundle.mainBundle.executableURL.fileSystemRepresentation, 1);
        char **args = calloc(arguments.count + 1, sizeof(*args));
        if (!args)
            return 2;
        for (NSUInteger i = 0; i < arguments.count; ++i)
            args[i] = (char *)arguments[i].fileSystemRepresentation;
        unsetenv("ION_LOAD_BENCHMARK_SAVE");
        unsetenv("EDUKE32_METAL_DEPS");
        for (NSString *key in NSProcessInfo.processInfo.environment)
            if ([key hasPrefix:@"DYLD_"])
                unsetenv(key.UTF8String);
        execv(engine.fileSystemRepresentation, args);
        report([NSString stringWithFormat:@"Could not start EDuke32. %s", strerror(errno)]);
        free(args);
        return 2;
    }
}

int main(int argc, char **argv)
{
    @autoreleasepool
    {
        // Preserve the Option key sampled at startup even if it is released
        // while the launcher checks the runtime or starts the dialog process.
        if (argc > 1 && (!strcmp(argv[1], "--dialog") || !strcmp(argv[1], "--dialog-option")))
            return launchGame(argc - 1, argv + 1, !strcmp(argv[1], "--dialog-option"), YES, nil);

        BOOL optionHeld = (NSEvent.modifierFlags & NSEventModifierFlagOption) != 0;
        int status = launchGame(argc, argv, optionHeld, NO, nil);
        if (!needsDialog)
            return status;

        NSTask *task = [NSTask new];
        task.executableURL = NSBundle.mainBundle.executableURL;
        NSMutableArray *arguments = [NSMutableArray arrayWithObject:optionHeld ? @"--dialog-option" : @"--dialog"];
        for (int i = 1; i < argc; ++i)
            [arguments addObject:@(argv[i])];
        task.arguments = arguments;
        NSPipe *reply = [NSPipe pipe];
        task.standardOutput = reply;
        NSError *error = nil;
        if (![task launchAndReturnError:&error])
        {
            allowDialogs = YES;
            report(error.localizedDescription);
            return 2;
        }
        NSData *data = [reply.fileHandleForReading readDataToEndOfFile];
        [task waitUntilExit];
        if (task.terminationReason != NSTaskTerminationReasonExit)
        {
            allowDialogs = YES;
            report(@"The game selection window closed unexpectedly.");
            return 2;
        }
        if (task.terminationStatus || !data.length)
            return task.terminationStatus; // Error, Cancel, or a settings-only action.

        NSDictionary *selection = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if (![selection isKindOfClass:NSDictionary.class] ||
            ![selection[@"Archive"] isKindOfClass:NSString.class] || ![selection[@"Archive"] isAbsolutePath] ||
            ![selection[@"Setup"] isKindOfClass:NSNumber.class] || ![selection[@"Silent"] isKindOfClass:NSNumber.class])
        {
            allowDialogs = YES;
            report(@"The launcher could not read the selected game.");
            return 2;
        }

        needsDialog = NO;
        status = launchGame(argc, argv, NO, NO, selection);
        if (!needsDialog)
            return status;
        allowDialogs = YES;
        report(@"The game, playback device or runtime changed during selection. Open the app again.");
        return 2;
    }
}
