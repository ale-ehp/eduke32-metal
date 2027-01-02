# Downloads and source patches

For a Mac test, use **0.1.22 Beta**. To review a change in an existing EDuke32 checkout, start with the [engine patches](#engine-patches). I publish the app and patches separately because they have different build requirements.

## Mac builds

I am testing [0.1.23 with EDuke32 r10676](TESTING.md#eduke32-r10676) in the source tree. The links below point to published builds.

The app ZIP includes the runtime libraries and an offline guide. It requires Apple silicon, macOS 14 or later and your own game files. The matching source archive includes the tools I used to package that version. [First launch](QUICKSTART.md) · [Build from source](BUILD.md)

The published 0.1.22 app reports build **23** and runtime ID `6a950f875e35`. Hold **Option** at launch and open **Dependencies…** to check both. I moved the camera and timing controls to [separate QA executables](BUILD.md#build-the-qa-engines) in this version. The [Polymost timings](TESTING.md#native-polymost-and-angle) use the 0.1.21 executable.

| Beta and release notes | Mac app | Matching source | Checksums |
| --- | --- | --- | --- |
| [0.1.22](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.22-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/EDuke32-Metal-0.1.22-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/EDuke32-Metal-0.1.22-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/SHA256SUMS) |
| [0.1.21](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.21-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.21-beta/EDuke32-Metal-0.1.21-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.21-beta/EDuke32-Metal-0.1.21-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.21-beta/SHA256SUMS) |
| [0.1.20](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.20-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.20-beta/EDuke32-Metal-0.1.20-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.20-beta/EDuke32-Metal-0.1.20-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.20-beta/SHA256SUMS) |
| [0.1.19](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.19-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.19-beta/EDuke32-Metal-0.1.19-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.19-beta/EDuke32-Metal-0.1.19-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.19-beta/SHA256SUMS) |
| [0.1.18](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.18-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.18-beta/EDuke32-Metal-0.1.18-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.18-beta/EDuke32-Metal-0.1.18-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.18-beta/SHA256SUMS) |
| [0.1.17](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.17-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.17-beta/EDuke32-Metal-0.1.17-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.17-beta/EDuke32-Metal-0.1.17-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.17-beta/SHA256SUMS) |
| [0.1.16](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.16-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.16-beta/EDuke32-Metal-0.1.16-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.16-beta/EDuke32-Metal-0.1.16-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.16-beta/SHA256SUMS) |
| [0.1.15](https://github.com/ale-ehp/eduke32-metal/releases/tag/v0.1.15-beta) | [ZIP](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.15-beta/EDuke32-Metal-0.1.15-beta-macOS-app.zip) | [tar.gz](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.15-beta/EDuke32-Metal-0.1.15-beta-source.tar.gz) | [SHA256SUMS](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.15-beta/SHA256SUMS) |

To verify just the current app, download its [ZIP checksum](https://github.com/ale-ehp/eduke32-metal/releases/download/v0.1.22-beta/EDuke32-Metal-0.1.22-beta-macOS-app.zip.sha256) into the same folder and run `shasum -c EDuke32-Metal-0.1.22-beta-macOS-app.zip.sha256`. For both downloads, save the release’s `SHA256SUMS` with the two archives and run `shasum -c SHA256SUMS`.

## Engine patches

The [r10673 review guide](UPSTREAM-PROPOSAL.md) covers the two standalone patches, the Mac series and the tests for each change. I prepared [Metal review 1](https://github.com/ale-ehp/eduke32-metal/releases/tag/metal-review-1) against [EDuke32 r10673](https://github.com/ale-ehp/eduke32-metal/commit/0baaeaab4d4169e6842a45002298b4458aff49a0).

| Scope | Inspect | Download |
| --- | --- | --- |
| Polymer voxel loading, rendering and lighting | [6 BUILD files and 1 VoidSW file](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) | [Voxel patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Polymer-voxels.patch) |
| Rotating bridges with upstream diagnostics | [2 game files](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...5bcc48b5c54b2670b84e1c1517d6191d78668f93) | [Bridge patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Bridge-controllers.patch) |
| Complete review series, including both changes | [9 commits](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...e5e2e4eaed210f65b833e61c56a102640447dfea) | [Mailbox](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Metal-review.mbox) |

[Patch checksums](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/SHA256SUMS) · [Application instructions and tests](UPSTREAM-PROPOSAL.md#apply-the-patches)

Apply the mailbox once to a clean r10673 checkout for the full series. It includes the voxel patch as commit 1. Commit 6 contains the bridge fix and [one port-specific change to map diagnostics](UPSTREAM-PROPOSAL.md#why-the-bridge-patch-differs-from-commit-6).

The Mac release and the patch release each have their own `SHA256SUMS`. Keep the patches and their checksum list in a separate directory from the Mac archives.
