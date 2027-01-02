#import <AppKit/AppKit.h>
#import <Metal/Metal.h>
#import <Security/Security.h>
#include <CommonCrypto/CommonDigest.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include "metal-beta-dependencies.h"
#include "metal-beta-dialog.h"
#include "metal-beta-manifest.h"

static NSString *sha256(NSData *data)
{
    if (!data || data.length > UINT32_MAX)
        return nil;
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes, (CC_LONG)data.length, hash);
    NSMutableString *hex = [NSMutableString stringWithCapacity:2 * sizeof hash];
    for (size_t i = 0; i < sizeof hash; ++i)
        [hex appendFormat:@"%02x", hash[i]];
    return hex;
}

static BOOL regularFile(NSURL *file)
{
    struct stat mode;
    return lstat(file.fileSystemRepresentation, &mode) == 0 && S_ISREG(mode.st_mode);
}

static NSData *localFile(NSURL *bundle, NSString *relative)
{
    NSURL *file = [bundle URLByAppendingPathComponent:relative];
    NSString *expected = [bundle.URLByResolvingSymlinksInPath.path stringByAppendingPathComponent:relative];
    if (!regularFile(file) || ![file.URLByResolvingSymlinksInPath.path isEqual:expected])
        return nil;
    return [NSData dataWithContentsOfURL:file options:NSDataReadingMappedIfSafe error:nil];
}

static BOOL validSignature(NSURL *bundle)
{
    SecStaticCodeRef code = NULL;
    if (SecStaticCodeCreateWithPath((__bridge CFURLRef)bundle, kSecCSDefaultFlags, &code) != errSecSuccess)
        return NO;
    OSStatus status = SecStaticCodeCheckValidity(code, kSecCSStrictValidate | kSecCSCheckNestedCode | kSecCSCheckAllArchitectures, NULL);
    CFRelease(code);
    return status == errSecSuccess;
}

static BOOL launchable(NSURL *bundle, NSUInteger index)
{
    NSString *relative = RuntimeFiles[index].path;
    return ![relative hasPrefix:@"Contents/MacOS/"] ||
           access([bundle URLByAppendingPathComponent:relative].fileSystemRepresentation, X_OK) == 0;
}

static BOOL checkRuntime(NSURL *bundle, NSMutableString *details)
{
    BOOL healthy = YES;
    for (NSUInteger i = 0; i < RuntimeFileCount; ++i)
    {
        NSString *relative = RuntimeFiles[i].path;
        NSData *bytes = localFile(bundle, relative);
        BOOL digestOkay = [sha256(bytes) isEqual:RuntimeFiles[i].digest];
        BOOL valid = digestOkay && launchable(bundle, i);
        healthy &= valid;
        [details appendFormat:@"%@ — %@\n", RuntimeFiles[i].name,
            valid ? @"verified" : digestOkay ? @"execution permission missing"
            : bytes ? @"damaged or wrong version" : @"missing or unreadable"];
    }
    return healthy;
}

static NSString *checkSystem(NSMutableString *details)
{
    NSOperatingSystemVersion minimum = {14, 0, 0};
    NSProcessInfo *process = NSProcessInfo.processInfo;
    BOOL system = [process isOperatingSystemAtLeastVersion:minimum];
    int arm = 0;
    size_t size = sizeof arm;
    BOOL architecture = sysctlbyname("hw.optional.arm64", &arm, &size, NULL, 0) == 0 && arm == 1;
    id<MTLDevice> gpu = MTLCreateSystemDefaultDevice();
    [details appendFormat:@"macOS 14 or newer — %@ (%@)\n", system ? @"available" : @"required", process.operatingSystemVersionString];
    [details appendFormat:@"Apple silicon (arm64) — %@\n", architecture ? @"available" : @"required"];
    [details appendFormat:@"Metal device — %@\n", gpu.name ?: @"unavailable"];
    if (!system || !architecture || !gpu)
        return @"This build requires Apple silicon and macOS 14 or newer with a Metal device.";
    return nil;
}

static NSModalResponse dependencyDialog(NSString *title, NSString *summary, NSString *details, BOOL repair)
{
    if (!EDuke32PrepareLauncherDialog())
        return NSModalResponseCancel;
    NSAlert *alert = [NSAlert new];
    alert.messageText = title;
    alert.informativeText = summary;
    if (repair)
    {
        [alert addButtonWithTitle:@"Install Repaired Copy"];
        [alert addButtonWithTitle:@"Cancel"];
        alert.buttons[0].keyEquivalent = @"";
        alert.buttons[1].keyEquivalent = @"\r";
    }
    else
        [alert addButtonWithTitle:@"OK"];
    NSScrollView *scroll = [[NSScrollView alloc] initWithFrame:NSMakeRect(0, 0, 605, 245)];
    scroll.hasVerticalScroller = YES;
    NSTextView *text = [[NSTextView alloc] initWithFrame:scroll.contentView.bounds];
    text.editable = NO;
    text.font = [NSFont monospacedSystemFontOfSize:11 weight:NSFontWeightRegular];
    text.string = details;
    scroll.documentView = text;
    alert.accessoryView = scroll;
    return [alert runModal];
}

static NSData *readPayloadFile(NSURL *payload, NSString *entry)
{
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:@"/usr/bin/unzip"];
    task.arguments = @[@"-p", payload.path, entry];
    NSPipe *pipe = [NSPipe pipe];
    task.standardOutput = pipe;
    task.standardError = NSFileHandle.fileHandleWithNullDevice;
    if (![task launchAndReturnError:nil])
        return nil;
    NSData *data = [pipe.fileHandleForReading readDataToEndOfFile];
    [task waitUntilExit];
    return task.terminationStatus == 0 ? data : nil;
}

static BOOL repairFiles(NSURL *source, NSURL *copy)
{
    NSString *relative = @"Contents/Resources/runtime-repair.zip";
    NSURL *payload = [source URLByAppendingPathComponent:relative];
    if (![sha256(localFile(source, relative)) isEqual:RuntimePayloadDigest])
        return NO;
    NSFileManager *fm = NSFileManager.defaultManager;
    for (NSUInteger i = 0; i < RuntimeFileCount; ++i)
    {
        NSString *path = RuntimeFiles[i].path;
        if ([sha256(localFile(copy, path)) isEqual:RuntimeFiles[i].digest] && launchable(copy, i))
            continue;
        NSData *data = readPayloadFile(payload, path);
        if (![sha256(data) isEqual:RuntimeFiles[i].digest])
            return NO;
        NSURL *destination = [copy URLByAppendingPathComponent:path];
        NSURL *parent = destination.URLByDeletingLastPathComponent;
        NSString *parentRelative = path.stringByDeletingLastPathComponent;
        NSString *expected = [copy.URLByResolvingSymlinksInPath.path stringByAppendingPathComponent:parentRelative];
        if (![parent.URLByResolvingSymlinksInPath.path isEqual:expected] ||
            ![fm createDirectoryAtURL:parent withIntermediateDirectories:YES attributes:nil error:nil])
            return NO;
        struct stat pathStatus;
        if (lstat(destination.fileSystemRepresentation, &pathStatus) == 0 &&
            (!S_ISREG(pathStatus.st_mode) || ![fm removeItemAtURL:destination error:nil]))
            return NO;
        if (![data writeToURL:destination options:NSDataWritingAtomic error:nil] ||
            ![fm setAttributes:@{NSFilePosixPermissions:@0755} ofItemAtPath:destination.path error:nil])
            return NO;
    }
    return checkRuntime(copy, [NSMutableString string]) && validSignature(copy);
}

static NSURL *findRepair(NSURL *repairs, NSString *name)
{
    NSArray<NSURL *> *contents = [NSFileManager.defaultManager contentsOfDirectoryAtURL:repairs
        includingPropertiesForKeys:nil options:NSDirectoryEnumerationSkipsHiddenFiles error:nil];
    NSString *prefix = name.stringByDeletingPathExtension;
    for (NSURL *candidate in contents)
    {
        NSString *base = candidate.lastPathComponent;
        if (([base isEqual:name] || ([base hasPrefix:[prefix stringByAppendingString:@" "]] && [base hasSuffix:@".app"])) &&
            checkRuntime(candidate, [NSMutableString string]) && validSignature(candidate))
            return candidate;
    }
    return nil;
}

static NSURL *installRepair(NSURL *original, NSURL *repairs, NSString *name)
{
    NSFileManager *fm = NSFileManager.defaultManager;
    if (![fm createDirectoryAtURL:repairs withIntermediateDirectories:YES
                        attributes:@{NSFilePosixPermissions:@0700} error:nil])
        return nil;
    NSURL *staging = [repairs URLByAppendingPathComponent:NSUUID.UUID.UUIDString isDirectory:YES];
    NSURL *copy = [staging URLByAppendingPathComponent:name isDirectory:YES];
    NSURL *destination = [repairs URLByAppendingPathComponent:name isDirectory:YES];
    if (![fm createDirectoryAtURL:staging withIntermediateDirectories:NO
                        attributes:@{NSFilePosixPermissions:@0700} error:nil])
        return nil;
    BOOL verified = [fm copyItemAtURL:original toURL:copy error:nil] && repairFiles(original, copy);
    NSURL *installed = nil;
    if (verified)
    {
        if ([fm moveItemAtURL:copy toURL:destination error:nil])
            installed = destination;
        else
        {
            // Another launch may have published the same repair in the meantime.
            installed = findRepair(repairs, name);
            if (!installed)
            {
                NSString *alternate = [NSString stringWithFormat:@"%@ %@.app",
                                       name.stringByDeletingPathExtension, NSUUID.UUID.UUIDString];
                destination = [repairs URLByAppendingPathComponent:alternate isDirectory:YES];
                if ([fm moveItemAtURL:copy toURL:destination error:nil])
                    installed = destination;
            }
        }
    }
    [fm removeItemAtURL:staging error:nil];
    return installed;
}

NSURL *EDuke32CheckDependencies(NSURL *bundle, NSURL *support, BOOL showDetails, BOOL textOnly, int *status)
{
    NSFileManager *fm = NSFileManager.defaultManager;
    NSMutableString *details = [NSMutableString string];
    [details appendFormat:@"EDuke32 Metal %@ Beta (build %@)\nRuntime ID %@\n\n",
        RuntimeRelease, [NSBundle.mainBundle objectForInfoDictionaryKey:@"CFBundleVersion"],
        [RuntimePayloadDigest substringToIndex:12]];
    NSString *systemError = checkSystem(details);
    [details appendString:@"CoreAudio, AppKit, Security, system libraries — provided by macOS\n"];
    [details appendString:@"\nBundled runtime (SHA-256 of signed arm64 files)\n"];
    [details appendString:@"Original app files:\n"];
    BOOL healthy = checkRuntime(bundle, details);
    [details appendString:@"Game data (GRP) — selected separately\n"];
    NSURL *repairs = [support URLByAppendingPathComponent:@"Repaired Apps" isDirectory:YES];
    NSString *name = [NSString stringWithFormat:@"EDuke32 Metal Beta %@ %@.app",
                       RuntimeRelease, [RuntimePayloadDigest substringToIndex:12]];
    NSURL *selected = healthy ? bundle : nil;
    BOOL signatureOkay = healthy && validSignature(bundle);
    if (!signatureOkay)
        selected = nil;
    if (!systemError && !healthy)
    {
        selected = findRepair(repairs, name);
        if (selected)
            [details appendString:@"\nEffective runtime: verified repaired copy for this version.\n"];
    }
    if (healthy && !signatureOkay)
        [details appendString:@"\nBundle seal invalid. Extract the original ZIP again.\n"];
    if (!systemError && !selected && !healthy)
        [details appendFormat:@"\nOffline repair payload — %@\n",
            [sha256(localFile(bundle, @"Contents/Resources/runtime-repair.zip")) isEqual:RuntimePayloadDigest]
                ? @"verified" : @"missing or damaged. Extract the original ZIP again."];
    [fm createDirectoryAtURL:support withIntermediateDirectories:YES attributes:@{NSFilePosixPermissions:@0700} error:nil];
    NSURL *log = [support URLByAppendingPathComponent:@"Runtime Dependencies.txt"];
    [details writeToURL:log atomically:YES encoding:NSUTF8StringEncoding error:nil];
    *status = systemError || !selected ? 2 : 0;
    if (textOnly)
    {
        fputs(details.UTF8String, stdout);
        return nil;
    }
    if (systemError || (healthy && !signatureOkay))
    {
        dependencyDialog(@"EDuke32 dependencies", systemError ?: @"The application seal is invalid.", details, NO);
        return nil;
    }
    if (selected)
    {
        if (showDetails)
            dependencyDialog(@"EDuke32 dependencies", @"The runtime is ready.", details, NO);
        return selected;
    }

    BOOL payloadValid = [sha256(localFile(bundle, @"Contents/Resources/runtime-repair.zip")) isEqual:RuntimePayloadDigest];
    NSString *summary = payloadValid
        ? @"The beta can install a verified offline copy in Application Support. Your original app and game profiles stay in place."
        : @"The repair archive is unavailable. Extract the original beta ZIP again.";
    if (dependencyDialog(@"EDuke32 dependencies", summary, details, payloadValid) != NSAlertFirstButtonReturn || !payloadValid)
        return nil;
    selected = installRepair(bundle, repairs, name);
    if (selected)
    {
        *status = 0;
        [details appendString:@"\nInstalled and verified repaired copy.\n"];
        [details writeToURL:log atomically:YES encoding:NSUTF8StringEncoding error:nil];
    }
    else
        dependencyDialog(@"Repair could not be completed", @"Extract the original beta ZIP again or make space in Application Support.", details, NO);
    return selected;
}
