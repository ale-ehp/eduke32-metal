#import <Foundation/Foundation.h>

// A NO result asks the launcher to repeat the selection in its UI process.
// Return before allocating any AppKit controls in the engine process.
BOOL EDuke32PrepareLauncherDialog(void);
