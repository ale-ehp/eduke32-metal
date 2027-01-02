// Modified for the EDuke32 Metal beta on 2026-12-08, 2027-01-02.


#import <Cocoa/Cocoa.h>

#include "duke3d.h"
#include "game.h"
#include "common.h"
#include "common_game.h"
#include "build.h"
#include "compat.h"
#include "baselayer.h"
#include "grpscan.h"
#include "osxbits.h"

#include "metal_backend.h"

#import "GrpFile.game.h"
#import "GameListSource.game.h"

#ifndef MAC_OS_X_VERSION_10_5
# define NSImageScaleNone NSScaleNone
#endif

#ifndef MAC_OS_X_VERSION_10_12
# define NSEventModifierFlagOption NSAlternateKeyMask
# define NSEventModifierFlagCommand NSCommandKeyMask
# define NSEventMaskAny NSAnyEventMask
# define NSWindowStyleMaskTitled NSTitledWindowMask
# define NSWindowStyleMaskClosable NSClosableWindowMask
# define NSWindowStyleMaskMiniaturizable NSMiniaturizableWindowMask
# define NSWindowStyleMaskResizable NSResizableWindowMask
# define NSAlertStyleInformational NSInformationalAlertStyle
# define NSControlSizeSmall NSSmallControlSize
#endif

#ifndef MAC_OS_X_VERSION_10_14
# define NSButtonTypeSwitch NSSwitchButton
# define NSBezelStyleRounded NSRoundedBezelStyle
# define NSControlStateValueOn NSOnState
# define NSControlStateValueOff NSOffState
#endif

static inline NSRect NSRectChangeXY(NSRect const rect, CGFloat const x, CGFloat const y)
{
    return NSMakeRect(x, y, rect.size.width, rect.size.height);
}
static inline NSRect NSSizeAddXY(NSSize const size, CGFloat const x, CGFloat const y)
{
    return NSMakeRect(x, y, size.width, size.height);
}
static inline CGFloat NSRightEdge(NSRect rect)
{
    return rect.origin.x + rect.size.width;
}
static inline CGFloat NSTopEdge(NSRect rect)
{
    return rect.origin.y + rect.size.height;
}

static inline void setFontToSmall(id control)
{
    [control setFont:[NSFont fontWithDescriptor:[[control font] fontDescriptor] size:[NSFont smallSystemFontSize]]];
}

static inline void setControlToSmall(id control)
{
    [control setControlSize:NSControlSizeSmall];
}

static inline NSTextField * makeLabel(NSString * labelText)
{
    NSTextField *textField = [[NSTextField alloc] init];
    setFontToSmall(textField);
    setControlToSmall([textField cell]);
    [textField setStringValue:labelText];
    [textField setBezeled:NO];
    [textField setDrawsBackground:NO];
    [textField setEditable:NO];
    [textField setSelectable:NO];
    [textField sizeToFit];
    return textField;
}

static inline NSButton * makeCheckbox(NSString * labelText)
{
    NSButton *checkbox = [[NSButton alloc] init];
    setFontToSmall(checkbox);
    setControlToSmall([checkbox cell]);
    [checkbox setTitle:labelText];
    [checkbox setButtonType:NSButtonTypeSwitch];
    [checkbox sizeToFit];
    return checkbox;
}

static inline NSPopUpButton * makeComboBox(void)
{
    NSPopUpButton *comboBox = [[NSPopUpButton alloc] init];
    [comboBox setPullsDown:NO];
    setFontToSmall(comboBox);
    setControlToSmall([comboBox cell]);
    [comboBox setBezelStyle:NSBezelStyleRounded];
    [comboBox setPreferredEdge:NSMaxYEdge];
    [[comboBox cell] setArrowPosition:NSPopUpArrowAtCenter];
    [comboBox sizeToFit];
    return comboBox;
}

static inline NSString * GetApplicationName(void)
{
    NSString *appName = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"CFBundleDisplayName"];
    if (!appName)
        appName = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"CFBundleName"];
    if (![appName length])
        appName = [[NSProcessInfo processInfo] processName];

    return appName;
}

static inline void CreateApplicationMenus(void)
{
    NSString *appName;
    NSString *title;
    NSMenu *rootMenu;
    NSMenu *serviceMenu;
    NSMenuItem *menuItem;

    NSMenu *mainMenu = [[NSMenu alloc] init];

    /* Create the application menu */
    appName = GetApplicationName();
    rootMenu = [[NSMenu alloc] init];

    /* Put menu into the menubar */
    menuItem = [[NSMenuItem alloc] initWithTitle:@"" action:nil keyEquivalent:@""];
    [menuItem setSubmenu:rootMenu];
    [mainMenu addItem:menuItem];
    [menuItem release];

    /* Add menu items */
    title = [@"About " stringByAppendingString:appName];
    [rootMenu addItemWithTitle:title action:@selector(orderFrontStandardAboutPanel:) keyEquivalent:@""];

    [rootMenu addItem:[NSMenuItem separatorItem]];

    serviceMenu = [[NSMenu alloc] init];
    menuItem = (NSMenuItem *)[rootMenu addItemWithTitle:@"Services" action:nil keyEquivalent:@""];
    [menuItem setSubmenu:serviceMenu];

    [nsapp setServicesMenu:serviceMenu];
    [serviceMenu release];

    [rootMenu addItem:[NSMenuItem separatorItem]];

    title = [@"Hide " stringByAppendingString:appName];
    [rootMenu addItemWithTitle:title action:@selector(hide:) keyEquivalent:@"h"];

    menuItem = (NSMenuItem *)[rootMenu addItemWithTitle:@"Hide Others" action:@selector(hideOtherApplications:) keyEquivalent:@"h"];
    [menuItem setKeyEquivalentModifierMask:(NSEventModifierFlagOption|NSEventModifierFlagCommand)];

    [rootMenu addItemWithTitle:@"Show All" action:@selector(unhideAllApplications:) keyEquivalent:@""];

    [rootMenu addItem:[NSMenuItem separatorItem]];

    title = [@"Quit " stringByAppendingString:appName];
    [rootMenu addItemWithTitle:title action:@selector(terminate:) keyEquivalent:@"q"];

    /* Create the main menu bar */
    [nsapp setMainMenu:mainMenu];
    [mainMenu release];  /* we're done with it, let NSApp own it. */

    [rootMenu release];
}

static int retval = -1;

static struct {
    grpfile_t const * grp;
    ud_setup_t shared;
#ifdef EDUKE32_METAL_BACKEND
    int32_t renderer;
#endif
} settings;

@interface StartupWindow : NSWindow <NSWindowDelegate>
{
    NSMutableArray *modeslist3d;
    BOOL desktopVideoModes;
    GameListSource *gamelistsrc;

    NSButton *alwaysShowButton;
    NSButton *fullscreenButton;
    NSTextView *messagesView;
    NSTabView *tabView;
    NSTabViewItem *tabViewItemSetup;
    NSTabViewItem *tabViewItemMessageLog;
    NSPopUpButton *videoMode3DPUButton;
    NSScrollView *gameList;
    NSTextField *labelGame;
#ifdef EDUKE32_METAL_BACKEND
    NSPopUpButton *rendererButton;
    int windowModeWidth, windowModeHeight;
#endif

    NSButton *cancelButton;
    NSButton *startButton;
#ifdef EDUKE32_METAL_BACKEND
    NSButton *chooseGameButton;
#endif
}

- (StartupWindow *)init;

- (void)dealloc;
- (void)populateVideoModes:(BOOL)firstTime;

- (void)fullscreenClicked:(id)sender;

- (void)cancel:(id)sender;
- (void)start:(id)sender;
#ifdef EDUKE32_METAL_BACKEND
- (void)chooseGame:(id)sender;
#endif

- (void)setupRunMode;
- (void)setupMessagesMode;

- (void)putsMessage:(NSString *)str;

@end

@implementation StartupWindow : NSWindow

- (StartupWindow *)init
{
    NSUInteger const style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable;
    NSRect const windowFrame = NSMakeRect(0, 0, 620, 350);
    self = [super initWithContentRect:windowFrame styleMask:style backing:NSBackingStoreBuffered defer:NO];

    if (self)
    {
        // window properties
        [self setDelegate:self];
        [self setReleasedWhenClosed:NO];
#if defined MAC_OS_X_VERSION_10_3 && MAC_OS_X_VERSION_MIN_REQUIRED >= MAC_OS_X_VERSION_10_3
        [self setContentMinSize:[[self contentView] frame].size];
#else
        [self setMinSize:[NSWindow frameRectForContentRect:[[self contentView] frame] styleMask:[self styleMask]].size];
#endif


        // image on the left
        NSRect const imageFrame = NSMakeRect(0, 0, 100, windowFrame.size.height);
        NSImageView * imageView = [[NSImageView alloc] initWithFrame:imageFrame];
        [imageView setImageScaling:NSImageScaleProportionallyDown];
        [imageView setImage:[NSImage imageNamed:@"game"]];
        [[self contentView] addSubview:imageView];
        [imageView setAutoresizingMask:NSViewMaxXMargin | NSViewHeightSizable];


        // buttons
        CGFloat const buttonWidth = 84;
        CGFloat const buttonHeight = 32;
        CGFloat const bottomInset = 10;
        CGFloat const edgeInset = 12;

        NSRect const startButtonFrame = NSMakeRect(windowFrame.size.width - buttonWidth - edgeInset, bottomInset, buttonWidth, buttonHeight);
        startButton = [[NSButton alloc] initWithFrame:startButtonFrame];
        [[self contentView] addSubview:startButton];
        [startButton setTitle:@"Start"];
        [startButton setTarget:self];
        [startButton setAction:@selector(start:)];
        [startButton setBezelStyle:NSBezelStyleRounded];
        [startButton setKeyEquivalent:@"\r"];
        [startButton setAutoresizingMask:NSViewMinXMargin | NSViewMaxYMargin];

        NSRect const cancelButtonFrame = NSMakeRect(startButtonFrame.origin.x - buttonWidth - 8, bottomInset, buttonWidth, buttonHeight);
        cancelButton = [[NSButton alloc] initWithFrame:cancelButtonFrame];
        [[self contentView] addSubview:cancelButton];
        [cancelButton setTitle:@"Cancel"];
        [cancelButton setTarget:self];
        [cancelButton setAction:@selector(cancel:)];
        [cancelButton setKeyEquivalent:@"\033"];
        [cancelButton setBezelStyle:NSBezelStyleRounded];
        [cancelButton setAutoresizingMask:NSViewMinXMargin | NSViewMaxYMargin];


        // tab frame
        CGFloat const tabBottom = NSTopEdge(startButtonFrame) + 10;
        NSRect const tabViewFrame = NSMakeRect(imageFrame.size.width, tabBottom,
            windowFrame.size.width - imageFrame.size.width - edgeInset, windowFrame.size.height - tabBottom - edgeInset);
        tabView = [[NSTabView alloc] initWithFrame:tabViewFrame];
        [[self contentView] addSubview:tabView];
        setFontToSmall(tabView);
        setControlToSmall(tabView);
        [tabView setAutoresizingMask:NSViewWidthSizable | NSViewHeightSizable];


        // setup tab

        tabViewItemSetup = [[NSTabViewItem alloc] init];
        [tabView addTabViewItem:tabViewItemSetup];
        [tabViewItemSetup setLabel:@"Setup"];
        NSRect const tabViewItemSetupFrame = [[tabViewItemSetup view] frame];


        // always show checkbox
        alwaysShowButton = makeCheckbox(@"Always show this window at startup");
        [[tabViewItemSetup view] addSubview:alwaysShowButton];
        NSSize const alwaysShowButtonSize = [alwaysShowButton frame].size;
        NSRect const alwaysShowButtonFrame = NSSizeAddXY(alwaysShowButtonSize, edgeInset, 8);
        [alwaysShowButton setFrame:alwaysShowButtonFrame];
        [alwaysShowButton setAutoresizingMask:NSViewMaxXMargin | NSViewMaxYMargin];


        // video mode selectors and labels
        NSTextField * labelVideoMode = makeLabel(@"Video mode:");
        [[tabViewItemSetup view] addSubview:labelVideoMode];
        NSSize const labelVideoModeSize = [labelVideoMode frame].size;
        [labelVideoMode setAutoresizingMask:NSViewMaxXMargin | NSViewMinYMargin];

        fullscreenButton = makeCheckbox(@"Fullscreen");
        [[tabViewItemSetup view] addSubview:fullscreenButton];
        NSSize const fullscreenButtonSize = [fullscreenButton frame].size;
        [fullscreenButton setAction:@selector(fullscreenClicked:)];
        [fullscreenButton setAutoresizingMask:NSViewMinXMargin | NSViewMinYMargin];

        videoMode3DPUButton = makeComboBox();
        [[tabViewItemSetup view] addSubview:videoMode3DPUButton];
        NSSize const videoMode3DPUButtonSize = [videoMode3DPUButton frame].size;
        CGFloat const videoMode3DButtonX = edgeInset + labelVideoModeSize.width + 12;
        NSRect const videoMode3DPUButtonFrame = NSMakeRect(videoMode3DButtonX, tabViewItemSetupFrame.size.height - videoMode3DPUButtonSize.height - 10, tabViewItemSetupFrame.size.width - videoMode3DButtonX - fullscreenButtonSize.width - edgeInset - 14, videoMode3DPUButtonSize.height);
        [videoMode3DPUButton setFrame:videoMode3DPUButtonFrame];
        [videoMode3DPUButton setAutoresizingMask:NSViewWidthSizable | NSViewMinYMargin];

        NSRect const labelVideoModeFrame = NSSizeAddXY(labelVideoModeSize, edgeInset, videoMode3DPUButtonFrame.origin.y + rintf((videoMode3DPUButtonSize.height - labelVideoModeSize.height) * 0.5f) + 1);
        [labelVideoMode setFrame:labelVideoModeFrame];

        NSRect const fullscreenButtonFrame = NSSizeAddXY(fullscreenButtonSize, tabViewItemSetupFrame.size.width - fullscreenButtonSize.width - edgeInset, videoMode3DPUButtonFrame.origin.y + rintf((videoMode3DPUButtonSize.height - fullscreenButtonSize.height) * 0.5f) + 1);
        [fullscreenButton setFrame:fullscreenButtonFrame];


        // game selector and label
        labelGame = makeLabel(@"Game:");
        [[tabViewItemSetup view] addSubview:labelGame];
        NSSize const labelGameSize = [labelGame frame].size;
        NSRect const labelGameFrame = NSSizeAddXY(labelGameSize, edgeInset, videoMode3DPUButtonFrame.origin.y - (32 + labelGameSize.height) / 2);
        [labelGame setFrame:labelGameFrame];
        [labelGame setAutoresizingMask:NSViewMaxXMargin | NSViewMinYMargin];

#ifdef EDUKE32_METAL_BACKEND
        CGFloat gameHeaderBottom = labelGameFrame.origin.y - 5;
        if (Bgetenv("EDUKE32_METAL_BETA_LAUNCHER"))
        {
            chooseGameButton = [[NSButton alloc] init];
            [chooseGameButton setTitle:@"Choose Game…"];
            [chooseGameButton setBezelStyle:NSBezelStyleRounded];
            setControlToSmall([chooseGameButton cell]);
            [chooseGameButton setTarget:self];
            [chooseGameButton setAction:@selector(chooseGame:)];
            [chooseGameButton sizeToFit];
            NSRect frame = [chooseGameButton frame];
            frame.origin.x = videoMode3DButtonX;
            frame.origin.y = labelGameFrame.origin.y + (labelGameFrame.size.height - frame.size.height) * .5;
            [chooseGameButton setFrame:frame];
            gameHeaderBottom = frame.origin.y;
            [chooseGameButton setAutoresizingMask:NSViewMaxXMargin | NSViewMinYMargin];
            [[tabViewItemSetup view] addSubview:chooseGameButton];
        }
#else
        CGFloat const gameHeaderBottom = labelGameFrame.origin.y - 5;
#endif

        CGFloat const gameListVerticalPadding = 10;
        CGFloat const gameListY = NSTopEdge(alwaysShowButtonFrame) + gameListVerticalPadding;
        NSRect const gameListFrame = NSMakeRect(edgeInset, gameListY, tabViewItemSetupFrame.size.width - 2 * edgeInset,
            gameHeaderBottom - gameListY - gameListVerticalPadding);
        gameList = [[NSScrollView alloc] initWithFrame:gameListFrame];
        [[tabViewItemSetup view] addSubview:gameList];
        [gameList setBorderType:NSBezelBorder];
        [gameList setHasVerticalScroller:YES];
        [gameList setHasHorizontalScroller:NO];
        setControlToSmall([[gameList verticalScroller] cell]);
        NSSize const gameListContentSize = [gameList contentSize];
        [gameList setAutoresizingMask:NSViewWidthSizable | NSViewHeightSizable];

        NSTableView * gameListTable = [[NSTableView alloc] initWithFrame:NSMakeRect(0, 0, gameListContentSize.width, gameListContentSize.height)];
        [gameList setDocumentView:gameListTable];

        NSTableColumn * nameColumn = [[NSTableColumn alloc] initWithIdentifier:@"0"];
        [gameListTable addTableColumn:nameColumn];
        [nameColumn setEditable:NO];
        [[nameColumn headerCell] setStringValue:@"Name"];
        if (Bgetenv("EDUKE32_METAL_BETA_FIXED_GAME"))
        {
            [nameColumn setWidth:gameListContentSize.width];
        }
        else
        {
            NSTableColumn * fileColumn = [[NSTableColumn alloc] initWithIdentifier:@"1"];
            [gameListTable addTableColumn:fileColumn];
            [nameColumn setWidth:gameListContentSize.width * (2.f/3.f)];
            [fileColumn setEditable:NO];
            [[fileColumn headerCell] setStringValue:@"File"];
            [fileColumn release];
        }
        [nameColumn release];
        [gameListTable sizeLastColumnToFit];
        [gameListTable setColumnAutoresizingStyle:NSTableViewLastColumnOnlyAutoresizingStyle];
        [gameListTable setAutoresizingMask:NSViewWidthSizable];


        // message log tab

        tabViewItemMessageLog = [[NSTabViewItem alloc] init];
        [tabView addTabViewItem:tabViewItemMessageLog];
        [tabViewItemMessageLog setLabel:@"Message Log"];
        NSRect const tabViewItemMessageLogFrame = [[tabViewItemMessageLog view] frame];


        // message log
        NSScrollView * messagesScrollView = [[NSScrollView alloc] initWithFrame:NSRectChangeXY(tabViewItemMessageLogFrame, 0, 0)];
        [[tabViewItemMessageLog view] addSubview:messagesScrollView];
        [messagesScrollView setBorderType:NSBezelBorder];
        [messagesScrollView setHasVerticalScroller:YES];
        [messagesScrollView setHasHorizontalScroller:NO];
        setControlToSmall([[messagesScrollView verticalScroller] cell]);
        NSSize const messagesScrollViewContentSize = [messagesScrollView contentSize];
        [messagesScrollView setAutoresizingMask:NSViewWidthSizable | NSViewHeightSizable];

        messagesView = [[NSTextView alloc] initWithFrame:NSMakeRect(0, 0, messagesScrollViewContentSize.width, messagesScrollViewContentSize.height)];
        [messagesScrollView setDocumentView:messagesView];
        [messagesView setEditable:NO];
        [messagesView setRichText:NO];
        setFontToSmall(messagesView);
        [messagesView setMinSize:NSMakeSize(0.0, messagesScrollViewContentSize.height)];
        [messagesView setMaxSize:NSMakeSize(FLT_MAX, FLT_MAX)];
        [messagesView setVerticallyResizable:YES];
        [messagesView setHorizontallyResizable:NO];
        [messagesView setAutoresizingMask:NSViewWidthSizable];

        [[messagesView textContainer] setContainerSize:NSMakeSize(messagesScrollViewContentSize.width, FLT_MAX)];
        [[messagesView textContainer] setWidthTracksTextView:YES];
    }

    return self;
}

- (BOOL)canBecomeKeyWindow
{
    return YES;
}

- (BOOL)canBecomeMainWindow
{
    return YES;
}

- (BOOL) windowShouldClose:(id)sender
{
    UNREFERENCED_PARAMETER(sender);

    retval = 0;

    return YES;
}

- (void)dealloc
{
    [gamelistsrc release];
    [modeslist3d release];
    [super dealloc];
}

#ifdef EDUKE32_METAL_BACKEND
- (void)showRendererPicker
{
    if (!rendererButton)
    {
        NSRect const video = [videoMode3DPUButton frame];
        CGFloat const rendererRow = video.size.height + 10;
        CGFloat const y = video.origin.y - rendererRow;
        NSView *const setup = [tabViewItemSetup view];

        rendererButton = makeComboBox();
        [rendererButton setFrame:NSMakeRect(video.origin.x, y, video.size.width, video.size.height)];
        [rendererButton setAutoresizingMask:NSViewWidthSizable | NSViewMinYMargin];
        [rendererButton setTarget:self];
        [rendererButton setAction:@selector(rendererClicked:)];
        [setup addSubview:rendererButton];

        struct { NSString *title; NSInteger renderer; } const options[] = {
            { @"Classic (8-bit)", REND_CLASSIC },
            { @"Polymost (Native Metal / MSL)", REND_POLYMOST },
            { @"Polymer (ANGLE Metal)", REND_POLYMER },
            { @"Polymost ANGLE (Mods)", MetalProfilePolymostAngle },
        };
        for (auto const &option : options)
        {
            [rendererButton addItemWithTitle:option.title];
            [[rendererButton lastItem] setTag:option.renderer];
        }

        NSTextField *const label = makeLabel(@"Renderer:");
        NSRect labelFrame = [label frame];
        labelFrame.origin.x = [labelGame frame].origin.x;
        labelFrame.origin.y = y + rintf((video.size.height - labelFrame.size.height) * 0.5f) + 1;
        [label setFrame:labelFrame];
        [label setAutoresizingMask:NSViewMaxXMargin | NSViewMinYMargin];
        [setup addSubview:label];
        [rendererButton setAccessibilityLabel:@"Renderer"];

        NSRect gameLabel = [labelGame frame];
        gameLabel.origin.y -= rendererRow;
        [labelGame setFrame:gameLabel];
        if (chooseGameButton)
        {
            NSRect frame = [chooseGameButton frame];
            frame.origin.y -= rendererRow;
            [chooseGameButton setFrame:frame];
        }
        NSRect list = [gameList frame];
        list.size.height -= rendererRow;
        [gameList setFrame:list];
    }

    if (![rendererButton selectItemWithTag:settings.renderer])
        [rendererButton selectItemWithTag:REND_POLYMOST];
}

- (void)rendererClicked:(id)sender
{
    UNREFERENCED_PARAMETER(sender);
    [self populateVideoModes:NO];
}
#endif

- (void)populateVideoModes:(BOOL)firstTime
{
    int i, mode3d, fullscreen = ([fullscreenButton state] == NSControlStateValueOn);
    int idx3d = -1;
    int xdim = 0, ydim = 0, bpp = 0;
#ifdef EDUKE32_METAL_BACKEND
    bool const metalProfile = g_metalProfile;
#else
    bool constexpr metalProfile = false;
#endif

    if (firstTime) {
        xdim = settings.shared.xdim;
        ydim = settings.shared.ydim;
        bpp  = settings.shared.bpp;
    } else if ([videoMode3DPUButton indexOfSelectedItem] >= 0) {
#ifdef EDUKE32_METAL_BACKEND
        if (desktopVideoModes)
        {
            xdim = windowModeWidth;
            ydim = windowModeHeight;
            bpp = settings.shared.bpp;
        }
        else
#endif
        {
            mode3d = [[modeslist3d objectAtIndex:[videoMode3DPUButton indexOfSelectedItem]] intValue];
            xdim = validmode[mode3d].xdim;
            ydim = validmode[mode3d].ydim;
            bpp = validmode[mode3d].bpp;
#ifdef EDUKE32_METAL_BACKEND
            if (metalProfile && !validmode[mode3d].fs)
            {
                windowModeWidth = xdim;
                windowModeHeight = ydim;
            }
#endif
        }
    }
#ifdef EDUKE32_METAL_BACKEND
    if (g_metalProfile)
        bpp = [[rendererButton selectedItem] tag] == REND_CLASSIC ? 8 : 32;
#endif
    mode3d = videoCheckMode(&xdim, &ydim, bpp, fullscreen, 1);
    if (mode3d < 0 && !metalProfile) {
        int i, cd[] = { 32, 24, 16, 15, 8, 0 };
        for (i=0; cd[i]; ) { if (cd[i] >= bpp) i++; else break; }
        for ( ; cd[i]; i++) {
            mode3d = videoCheckMode(&xdim, &ydim, cd[i], fullscreen, 1);
            if (mode3d < 0) continue;
            break;
        }
    }

    [modeslist3d release];
    [videoMode3DPUButton removeAllItems];

    modeslist3d = [[NSMutableArray alloc] init];

#ifdef EDUKE32_METAL_BACKEND
    SDL_DisplayMode desktop;
    desktopVideoModes = fullscreen && g_metalProfile &&
                        SDL_GetDesktopDisplayMode(r_displayindex, &desktop) == 0;
    if (desktopVideoModes)
    {
        xdim = desktop.w;
        ydim = desktop.h;
        [videoMode3DPUButton addItemWithTitle:[NSString stringWithFormat:@"Desktop (%d × %d)", xdim, ydim]];
        [videoMode3DPUButton setEnabled:NO];
        [startButton setEnabled:YES];
        return;
    }
#endif

    for (i = 0; i < validmodecnt; i++) {
        if (fullscreen != validmode[i].fs || (metalProfile && bpp != validmode[i].bpp))
            continue;

        if (i == mode3d) idx3d = [modeslist3d count];
        [modeslist3d addObject:[NSNumber numberWithInt:i]];
        NSString *modeTitle = [NSString stringWithFormat:@"%d × %d", validmode[i].xdim, validmode[i].ydim];
        if (!metalProfile)
            modeTitle = [modeTitle stringByAppendingFormat:@" %d-bpp", validmode[i].bpp];
        [videoMode3DPUButton addItemWithTitle:modeTitle];
    }

    if (idx3d >= 0) [videoMode3DPUButton selectItemAtIndex:idx3d];
    [videoMode3DPUButton setEnabled:[modeslist3d count] > 0];
    [startButton setEnabled:[modeslist3d count] > 0];
}

- (void)fullscreenClicked:(id)sender
{
    UNREFERENCED_PARAMETER(sender);

    [self populateVideoModes:NO];
}

#ifdef EDUKE32_METAL_BACKEND
- (void)chooseGame:(id)sender
{
    UNREFERENCED_PARAMETER(sender);
    NSError *error = nil;
    NSString *failure = @"Unable to open the game data chooser";
    char const *launcher = Bgetenv("EDUKE32_METAL_BETA_LAUNCHER");
    NSString *path = launcher ? [[NSFileManager defaultManager] stringWithFileSystemRepresentation:launcher length:strlen(launcher)] : nil;
    if (path)
    {
        // Keep this window and its uncommitted settings alive while choosing.
        NSTask *chooser = [[NSTask alloc] init];
        NSPipe *reply = [NSPipe pipe];
        [chooser setExecutableURL:[NSURL fileURLWithPath:path]];
        [chooser setArguments:@[@"--choose-game-from-setup"]];
        [chooser setStandardOutput:reply];
        if ([chooser launchAndReturnError:&error])
        {
            NSData *selection = [[reply fileHandleForReading] readDataToEndOfFile];
            [chooser waitUntilExit];
            int const status = [chooser terminationStatus];
            [chooser release];
            if (status == 0)
            {
                if (![selection length])
                {
                    [nsapp activate];
                    [self makeKeyAndOrderFront:nil];
                    return;
                }
                failure = @"Unable to start the selected game";
                NSString *archive = [[NSFileManager defaultManager] stringWithFileSystemRepresentation:
                    (char const *)[selection bytes] length:[selection length]];
                if (archive)
                {
                    // Setup already owns an NSApplication. Start the new title in
                    // a fresh process and close this window only after launch.
                    NSTask *next = [[NSTask alloc] init];
                    [next setExecutableURL:[NSURL fileURLWithPath:path]];
                    [next setArguments:@[@"--setup", @"--game-data", archive]];
                    BOOL const started = [next launchAndReturnError:&error];
                    [next release];
                    if (started)
                    {
                        retval = 0;
                        return;
                    }
                }
            }
        }
        else
            [chooser release];
    }

    [nsapp activate];
    [self makeKeyAndOrderFront:nil];
    NSAlert *alert = [[NSAlert alloc] init];
    [alert setMessageText:failure];
    [alert setInformativeText:[error localizedDescription] ?: @"Reopen EDuke32 Metal Beta while holding Option and select Choose Game."];
    [alert runModal];
    [alert release];
}
#endif

- (void)cancel:(id)sender
{
    UNREFERENCED_PARAMETER(sender);

    retval = 0;
}

- (void)start:(id)sender
{
    UNREFERENCED_PARAMETER(sender);

    NSInteger const selected = [videoMode3DPUButton indexOfSelectedItem];
    if (selected < 0)
        return;

#ifdef EDUKE32_METAL_BACKEND
    if (desktopVideoModes)
    {
        settings.shared.bpp = [[rendererButton selectedItem] tag] == REND_CLASSIC ? 8 : 32;
        settings.shared.fullscreen = 1;
    }
    else
#endif
    {
        int const mode = [[modeslist3d objectAtIndex:selected] intValue];
        settings.shared.xdim = validmode[mode].xdim;
        settings.shared.ydim = validmode[mode].ydim;
        settings.shared.bpp = validmode[mode].bpp;
        settings.shared.fullscreen = validmode[mode].fs;
    }

#ifdef EDUKE32_METAL_BACKEND
    if (g_metalProfile)
        settings.renderer = (int32_t)[[rendererButton selectedItem] tag];
#endif

    int row = [[gameList documentView] selectedRow];
    if (row >= 0) {
        settings.grp = [[gamelistsrc grpAtIndex:row] entryptr];
    }

    settings.shared.forcesetup = [alwaysShowButton state] == NSControlStateValueOn;

    retval = 1;
}

- (void)setupRunMode
{
    videoGetModes();

    [fullscreenButton setState: (settings.shared.fullscreen ? NSControlStateValueOn : NSControlStateValueOff)];
    [alwaysShowButton setState: (settings.shared.forcesetup ? NSControlStateValueOn : NSControlStateValueOff)];
#ifdef EDUKE32_METAL_BACKEND
    if (g_metalProfile)
    {
        windowModeWidth = settings.shared.xdim;
        windowModeHeight = settings.shared.ydim;
        [self showRendererPicker];
    }
#endif

    // enable all the controls on the Configuration page
    NSEnumerator *enumerator = [[[tabViewItemSetup view] subviews] objectEnumerator];
    NSControl *control;
    while ((control = [enumerator nextObject]))
    {
        if ([control respondsToSelector:@selector(setEnabled:)])
            [control setEnabled:true];
    }

    grpfile_t const * fixedGroup = Bgetenv("EDUKE32_METAL_BETA_FIXED_GAME") ? settings.grp : nullptr;
    [gamelistsrc release];
    gamelistsrc = [[GameListSource alloc] initForGroup:fixedGroup];
    [[gameList documentView] setDataSource:gamelistsrc];
    [[gameList documentView] deselectAll:nil];

    if (settings.grp)
    {
        int row = [gamelistsrc findIndexForGrpname:[NSString stringWithUTF8String:settings.grp->filename]];
        if (row >= 0)
        {
            [[gameList documentView] scrollRowToVisible:row];
#if defined MAC_OS_X_VERSION_10_3 && MAC_OS_X_VERSION_MIN_REQUIRED >= MAC_OS_X_VERSION_10_3
            [[gameList documentView] selectRowIndexes:[NSIndexSet indexSetWithIndex:row] byExtendingSelection:NO];
#else
            [[gameList documentView] selectRow:row byExtendingSelection:NO];
#endif
        }
    }

    [cancelButton setEnabled:true];
    [self populateVideoModes:YES];

    [tabView selectTabViewItem:tabViewItemSetup];
    [NSCursor unhide]; // Why should I need to do this?
}

- (void)setupMessagesMode
{
    [tabView selectTabViewItem:tabViewItemMessageLog];

    // disable all the controls on the Configuration page except "always show", so the
    // user can enable it if they want to while waiting for something else to happen
    NSEnumerator *enumerator = [[[tabViewItemSetup view] subviews] objectEnumerator];
    NSControl *control;
    while ((control = [enumerator nextObject]))
    {
        if (control != alwaysShowButton && [control respondsToSelector:@selector(setEnabled:)])
            [control setEnabled:false];
    }

    [cancelButton setEnabled:false];
    [startButton setEnabled:false];
}

- (void)putsMessage:(NSString *)str
{
    NSRange end;
    NSTextStorage *text = [messagesView textStorage];
    BOOL shouldAutoScroll;

    shouldAutoScroll = ((int)NSMaxY([messagesView bounds]) == (int)NSMaxY([messagesView visibleRect]));

    end.location = [text length];
    end.length = 0;

    [text beginEditing];
    [messagesView replaceCharactersInRange:end withString:str];
    [text endEditing];

    if (shouldAutoScroll) {
        end.location = [text length];
        end.length = 0;
        [messagesView scrollRangeToVisible:end];
    }
}

@end

static StartupWindow *startwin = nil;

bool startwin_isopen(void)
{
    return startwin != nil;
}

int startwin_open(void)
{
    if (startwin != nil) return 1;

    startwin = [[StartupWindow alloc] init];
    if (startwin == nil) return -1;

    [startwin setupMessagesMode];

    [startwin center];

    CreateApplicationMenus();

    return 0;
}

int startwin_close(void)
{
    if (startwin == nil) return 1;

    [startwin close];
    [startwin release];
    startwin = nil;

    return 0;
}

int startwin_puts(const char *s)
{
    NSString *ns;

    if (!s) return -1;
    if (startwin == nil) return 1;

    ns = [NSString stringWithUTF8String:s];
    if (ns) [startwin putsMessage:ns];

    return 0;
}

int startwin_settitle(const char *s)
{
    NSString *ns;

    if (!s) return -1;
    if (startwin == nil) return 1;

    ns = [NSString stringWithUTF8String:s];
    if (ns) [startwin setTitle:ns];

    return 0;
}

int startwin_idle(void *v)
{
    UNREFERENCED_PARAMETER(v);

    if (startwin)
    {
        NSEvent *event;
        do
        {
            event = [nsapp nextEventMatchingMask:NSEventMaskAny untilDate:[NSDate date] inMode:NSDefaultRunLoopMode dequeue:YES];
            [nsapp sendEvent:event];
        }
        while (event != nil);

        [startwin displayIfNeeded];
        [nsapp updateWindows];
    }

    return 0;
}


int startwin_run(void)
{
    if (startwin == nil) return 0;

    settings.shared = ud.setup;
    settings.grp = g_selectedGrp;
    retval = -1;

#ifdef EDUKE32_METAL_BACKEND
    settings.renderer = g_metalProfileRenderer;
#endif

    [startwin setupRunMode];
    [nsapp setActivationPolicy:NSApplicationActivationPolicyRegular];
    [startwin makeKeyAndOrderFront:nil];
    [nsapp activate];

    do
    {
        NSEvent *event = [nsapp nextEventMatchingMask:NSEventMaskAny untilDate:[NSDate distantFuture] inMode:NSDefaultRunLoopMode dequeue:YES];
        [nsapp sendEvent:event];
        [nsapp updateWindows];
    }
    while (retval == -1);

    [startwin setupMessagesMode];
    [nsapp updateWindows];

    if (retval) {
        ud.setup = settings.shared;
        g_selectedGrp = settings.grp;
#ifdef EDUKE32_METAL_BACKEND
        if (g_metalProfile)
            g_metalProfileRenderer = settings.renderer;
#endif
    }

    return retval;
}
