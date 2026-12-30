# Contributing to EDuke32 Metal

Use the [issue tracker](https://github.com/ale-ehp/eduke32-metal/issues) for problems with this Mac port. Search for the scene, renderer or error first. The [bug form](https://github.com/ale-ehp/eduke32-metal/issues/new?template=bug.yml) asks for the details I need to reproduce the problem.

## Reproduce a problem

1. Record the version, runtime ID, Mac chip and macOS version. Hold **⌥ Option** while opening the app and choose **Dependencies…** for the report.
2. Identify the game, edition, map and active renderer. Include the display size, fullscreen or windowed mode, 4K setting and any mods.
3. Start with a [temporary support directory](docs/UPSTREAM-PROPOSAL.md#try-it-on-a-mac) if you want to rule out saved settings. Describe the shortest route to the problem and how often it happens.
4. For a visual defect, compare the same view in another renderer when practical. Mention whether a fresh launch, an in-game switch or both reproduce it.

For example, the [missing street in Ion Fury](docs/TESTING.md#polymer-portal-control) appeared normal one map unit to either side of the fault. A recording that stops on the bad frame, or the map coordinates and direction of travel, would let me test that exact crossing.

For a Polymost report, include the mode selected in Setup. Both native Metal and ANGLE report renderer 3. I use the [render target in the log](docs/RENDERING.md#identifying-the-active-renderer) to distinguish them in an offscreen run.

Keep game archives, saves, commercial assets and personal paths out of reports and commits. Review log excerpts before posting them.

## How I work

I conceived this port and set its technical direction. I use Codex and Claude Code to assist with code review, implementation, tests and documentation. I’m responsible for the changes I publish.

## Submit a change

Branch from `main`. Keep platform, renderer and packaging changes separate when possible. Explain the problem, the trade-off behind the fix and the smallest test that fails before the change. Include both the change and a regression check when practical.

- Run `python3 -B scripts/test-metal-qa.py` for the data-free checks.
- For engine or packaging changes, follow [Build and verify](README.md#build-and-verify). Use a new destination when packaging.
- For renderer changes, include at least one affected scene and one unaffected control. See the [camera checks](docs/TESTING.md#exact-return-frames) and [renderer comparisons](docs/BUILD.md#compare-classic-polymost-and-polymer).
- Keep existing attribution. When changing a file from the upstream snapshot, update its dated notice and [the index](docs/MODIFICATION-NOTICES.tsv). Identify the provenance and license of any new third-party work.

The [license index](docs/LICENSES.md) describes the source and bundled components. For potential EDuke32 integration, see the [maintainer review guide](docs/UPSTREAM-PROPOSAL.md).
