# macOS and Metal proposal for EDuke32

We’d like to discuss contributing parts of EDuke32 Metal to EDuke32. The fork is based on EDuke32 r10673-0baaeaab4 and adds a native Metal backend for Polymost on Apple silicon. [0.1.15 beta and source](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.15-beta)

## Proposed first patch

We propose starting with macOS window and render surface handling. The patch would cover the platform code needed to switch renderers and restore the saved video mode. We can prepare it against your preferred branch and include steps to verify those behaviors.

## Polymost follow-up

If the platform changes fit, we’d like to submit the native Polymost draw path for review. It draws level geometry, indexed ART textures, sprites, and the game UI directly with Metal. We can provide a reproducible Duke Nukem 3D Shareware test and a GPU capture summary covering palette lookup, blending, and depth. The current beta runs Polymer and its dynamic lighting through GL4ES/ANGLE. [Testing notes](TESTING.md#polymer-rendering-on-metal)

Would the macOS platform patch be a useful starting point? We’d welcome feedback on its scope and your preferred branch and review process. [Official EDuke32 repository](https://voidpoint.io/terminx/eduke32) · [Official contact channels](https://www.eduke32.com/contact)
