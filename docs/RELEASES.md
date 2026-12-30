# Downloads and source patches

## Mac builds

Download the app ZIP to play on Apple silicon with macOS 14 or later. Each ZIP includes the runtime libraries and an offline guide. Supply your own game files. [First launch](QUICKSTART.md) · [Build from source](BUILD.md)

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

I prepared [Metal review 1](https://github.com/ale-ehp/eduke32-metal/releases/tag/metal-review-1) against [EDuke32 r10673](https://github.com/ale-ehp/eduke32-metal/commit/0baaeaab4d4169e6842a45002298b4458aff49a0). These downloads are source changes for an existing EDuke32 checkout. The Mac app and dependency sources are in the table above.

| Scope | Inspect | Download |
| --- | --- | --- |
| Polymer voxel loading, rendering and lighting | [6 BUILD files and 1 VoidSW file](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...2018c3a8086b1fb5bbbad94158b08b72a9ee2e80) | [Voxel patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Polymer-voxels.patch) |
| Rotating bridge controllers | [2 game files](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...5bcc48b5c54b2670b84e1c1517d6191d78668f93) | [Bridge patch](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Bridge-controllers.patch) |
| Complete review series, including both changes | [9 commits](https://github.com/ale-ehp/eduke32-metal/compare/0baaeaab4d4169e6842a45002298b4458aff49a0...e5e2e4eaed210f65b833e61c56a102640447dfea) | [Mailbox](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/EDuke32-r10673-Metal-review.mbox) |

[Patch checksums](https://github.com/ale-ehp/eduke32-metal/releases/download/metal-review-1/SHA256SUMS) · [Application instructions and tests](UPSTREAM-PROPOSAL.md#apply-the-patches)

Each standalone patch starts at r10673. The bridge patch leaves map diagnostics unchanged. Apply the mailbox to a clean base for all nine commits, including both fixes and the separate Ion Fury diagnostic handling. The port’s version numbers and review numbers are independent of Voidpoint’s revision numbers.
