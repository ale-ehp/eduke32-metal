#!/usr/bin/env python3
"""Compare ordered Metal batches with a deliberately reordered sprite pass in Aftershock."""
import argparse
import importlib.util
from pathlib import Path
import re
import sys
import tempfile


# Limit the negative control to contiguous, state-compatible sprite runs.
# Sort whole records, so each draw retains its vertex range and material.
REORDER = r'''
    qaMoved = 0;
    if (offscreen && !batch)
    {
        auto const eligible = [](const Draw &d) {
            return d.pass == PolymostMetalPass::Sprites && d.blend && d.colorWrite &&
                   d.tile >= 0 && d.mirror == PolymostMetalMirror::None;
        };
        for (size_t i = firstDraw; i < capture.draws.size();)
        {
            const auto &a = capture.draws[i];
            if (!eligible(a)) { ++i; continue; }

            size_t end = i + 1;
            for (; end < capture.draws.size(); ++end)
            {
                const auto &b = capture.draws[end];
                if (!eligible(b) || !(a.blendFactors == b.blendFactors) ||
                    a.depthTest != b.depthTest || a.depthWrite != b.depthWrite ||
                    a.depthAlways != b.depthAlways || a.depthClamp != b.depthClamp || a.cull != b.cull ||
                    std::memcmp(&a.viewport, &b.viewport, sizeof(a.viewport)) != 0)
                    break;
            }
            if (end > i + 1)
            {
                std::vector<size_t> positions;
                for (size_t j = i; j < end; ++j)
                    positions.push_back(capture.draws[j].first);
                std::stable_sort(capture.draws.begin() + i, capture.draws.begin() + end,
                                 [](const Draw &x, const Draw &y) { return x.tile < y.tile; });
                for (size_t j = i; j < end; ++j)
                    qaMoved += positions[j - i] != capture.draws[j].first;
            }
            i = end;
        }
    }
'''


def changed_pixels(before, after):
    """Count complete BGRA8 pixels, including alpha, at the same coordinates."""
    if len(before) != len(after) or not before or len(before) % 4:
        raise ValueError("Expected two complete BGRA8 buffers of equal size")
    return sum(a != b for a, b in zip(memoryview(before).cast("I"), memoryview(after).cast("I")))


def run(qa, data, tmp):
    stock_instrument = qa.instrument
    stock_verify = qa.verify
    case = (data, "native", "aftershock", 0)

    def control_probe(path, alpha_only):
        sort = REORDER
        if alpha_only:
            sort = qa.replace_once(sort, "d.blend &&", "d.blend && d.material.color.a < 1.f &&")

        def instrument(name, text, sw):
            text = stock_instrument(name, text, sw)
            if name != "polymost_metal":
                return text
            text = qa.replace_once(text, "unsigned qaEncoded;", "unsigned qaEncoded, qaMoved;")
            loop = "    for (size_t i = firstDraw; i < capture.draws.size();)"
            text = qa.replace_once(text, loop, sort + loop)
            sample = '        std::fprintf(stderr, "QA draws '
            return qa.replace_once(text, sample, '        std::fprintf(stderr, "QA moved %u\\n", qaMoved);\n' + sample)

        qa.instrument = instrument
        try:
            return qa.build(path, False)
        finally:
            qa.instrument = stock_instrument

    reference = []
    poses = []

    def measure(probe, *, batched=False, sorted_draws=False):
        # The return runner removes each launch directory immediately after
        # verification. Read its three unique frames while they still exist.
        moved = []
        differences = []

        def observe(directory, *args, **kwargs):
            hashes = stock_verify(directory, *args, **kwargs)
            log = (directory / "boot.log").read_text(errors="replace")
            cameras = re.findall(r"^QA cam .+$", log, re.M)
            if len(cameras) != 4 or (poses and cameras != poses):
                raise RuntimeError("The camera sequence changed between launches")
            paths = [directory / f"capture.{i:02d}.raw" for i in range(3)]
            if not reference:
                poses.extend(cameras)
                reference.extend(p.read_bytes() for p in paths)
            elif sorted_draws:
                counts = [int(x) for x in re.findall(r"^QA moved (\d+)$", log, re.M)]
                if len(counts) != 4 or counts[0] != counts[3]:
                    raise RuntimeError("Missing or inconsistent record counts on the return to A")
                moved.extend(counts[:3])
                differences.extend(changed_pixels(src, p.read_bytes()) for src, p in zip(reference, paths))
            elif any(src != p.read_bytes() for src, p in zip(reference, paths)):
                raise RuntimeError("Ordered batching changed a 4K readback")
            return hashes

        qa.verify = observe
        try:
            hashes, counts = qa.capture(probe, *case, batched=batched)
        finally:
            qa.verify = stock_verify
        return hashes, counts, moved, differences

    normal = qa.build(tmp / "normal", False)
    baseline, records, _, _ = measure(normal)
    grouped, batches, _, _ = measure(normal, batched=True)
    if baseline != grouped:
        raise RuntimeError("Ordered frame hashes differ")
    for a, b in zip(records, batches):
        if a._replace(batched=1, encoded=b.encoded) != b or a.encoded <= b.encoded:
            raise RuntimeError("Ordered batching changed the inputs or failed to reduce draws")

    for label, alpha_only in (("blended", False), ("alpha-below-one", True)):
        control = control_probe(tmp / label, alpha_only)
        reordered, counts, moved, differences = measure(control, sorted_draws=True)
        if records != counts:
            raise RuntimeError("The tile sort changed draw, geometry or resource counts")
        for i, view in enumerate("ABC"):
            if (baseline[i] == reordered[i]) != (differences[i] == 0) or (differences[i] and not moved[i]):
                raise RuntimeError(f"Inconsistent readbacks or sort counts in {view}")
            print(f"{label} {view} · {records[i].encoded} individual, {batches[i].encoded} ordered batches, "
                  f"{moved[i]} sprite records moved by tile sort, {differences[i]} pixels changed by sort")
        if not alpha_only and not any(differences):
            raise RuntimeError("The negative control did not expose a draw-order error in any view")
    print("PASS Ordered batches matched all three reference frames and the tile sort changed the image.")



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Parent of fury/fury.grp and fury/fury.grpinfo with Aftershock")
    args = parser.parse_args()
    scripts = Path.cwd() / "scripts"
    source = scripts / "qa-metal-returns.py"
    if not source.is_file():
        parser.error("Run from the EDuke32 Metal source root")
    for name in ("fury.grp", "fury.grpinfo"):
        if not (args.data / "fury" / name).is_file():
            parser.error(f"Missing fury/{name}")
    sys.path.insert(0, str(scripts))
    spec = importlib.util.spec_from_file_location("returns", source)
    qa = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(qa)
    with tempfile.TemporaryDirectory(prefix="sprite-order-") as tmp:
        run(qa, args.data.resolve(), Path(tmp))


if __name__ == "__main__":
    main()
