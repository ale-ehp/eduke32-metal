#!/usr/bin/env python3
import csv
import math
import statistics
import sys
from pathlib import Path

lines = Path(sys.argv[1]).read_text().splitlines()
start, end = [int(line.split(",")[1]) for line in lines if line.startswith(("# motion-start,", "# motion-end,"))]
rows = list(csv.DictReader(line for line in lines if not line.startswith("#")))
offscreen = "# offscreen,1" in lines
if offscreen:
    if any(line.startswith("# presented,") for line in lines) or any(int(r["acquire_ns"]) for r in rows):
        raise SystemExit("Offscreen capture includes display activity")
    if any(int(b["frame"]) != int(a["frame"]) + 1 for a, b in zip(rows, rows[1:])):
        raise SystemExit("Offscreen capture has missing or unordered GPU completions")
    print("Offscreen rendering to private textures. FPS measures GPU completions only.")
assert end - start == 5_000_000_000 and int(rows[-1]["completion_ns"]) >= end
assert int(rows[0]["completion_ns"]) == start
window = [r for r in rows if int(r["completion_ns"]) <= end]
gpu_ends = [round(float(r["gpu_end_s"]) * 1e9) for r in window]
assert all(a < b for a, b in zip(gpu_ends, gpu_ends[1:]))
gaps = [(b - a) / 1e6 for a, b in zip(gpu_ends, gpu_ends[1:])]
ms = sorted(gaps)
within = sum(g * 240 <= 1000 for g in ms)
def p(q):
    return ms[math.ceil(q * len(ms)) - 1]
poses = [(int(r["x"]), int(r["y"]), int(r["sector"])) for r in window]
assert len(set(poses)) > 1, "motion not observed"
print(f"{len(ms)} completed GPU frames / 5.000 s, {len(ms)/5:.2f} FPS, P95 {p(.95):.3f}, P99 {p(.99):.3f}, max {ms[-1]:.3f} ms")
print(f"Within 4.166667 ms: {within}/{len(ms)} ({within/len(ms):.1%}).")
scene = statistics.median(int(r["cpu_scene_ns"]) for r in window) / 1e6
encode = statistics.median(int(r["cpu_encode_ns"]) for r in window) / 1e6
gpu = [(float(r["gpu_end_s"]) - float(r["gpu_start_s"])) * 1000 for r in window]
print(f"Median scene preparation {scene:.3f}, encoding including waits {encode:.3f}, "
      f"GPU command buffer {statistics.median(gpu):.3f} ms.")
print(f"GPU command buffer P95 {sorted(gpu)[math.ceil(.95 * len(gpu))-1]:.3f} ms.")
# The presentation callback can arrive outside the measured completion window.
# Join on the frame ID when available, keeping older captures readable.
shown = {int(fields[1]): float(fields[3]) for fields in
         (line.split(",") for line in lines if line.startswith("# presented,"))}
if "frame" in window[0]:
    frames = [int(row["frame"]) for row in window]
else:
    frames = sorted(shown)
present = [(frame, shown[frame]) for frame in frames if shown.get(frame, 0) > 0]
if offscreen:
    print(f"Offscreen pose {poses[0]} -> {poses[-1]}.")
else:
    print(f"Drawable present callbacks with timestamp: {len(present)}; pose {poses[0]} -> {poses[-1]}.")
if not offscreen and len(frames) != len(present):
    print(f"Frames without a presentation timestamp: {len(frames) - len(present)}/{len(frames)}.")

if "acquire_ns" in window[0] and "reuse_ns" in window[0]:
    acquire = [int(r["acquire_ns"]) for r in window]
    reuse = [int(r["reuse_ns"]) for r in window]
    total = sum(int(r["cpu_encode_ns"]) for r in window)
    print(f"Median nextDrawable {statistics.median(acquire)/1e6:.3f} ms, "
          f"frame slot check and wait {statistics.median(reuse)/1e6:.4f} ms.")
    if "frame" in window[0]:
        slow = gaps.index(ms[-1]) + 1
        print(f"Longest GPU completion interval ends at frame {window[slow]['frame']}: "
              f"nextDrawable {acquire[slow]/1e6:.3f} ms, slot {reuse[slow]/1e6:.4f} ms, "
              f"GPU work {gpu[slow]:.3f} ms.")
    if total:
        print(f"Share of total encoding time in nextDrawable: {sum(acquire)/total:.1%}.")
if offscreen:
    sys.exit(0)
# A gap with a missing callback does not describe a single frame interval.
intervals = sorted((b - a) * 1000 for (i, a), (j, b) in zip(present, present[1:]) if j == i + 1)
if not intervals:
    print("Presentation cadence unavailable. GPU timings alone do not measure display cadence.")
elif intervals[0] <= 0:
    print("Non-increasing Metal presentation timestamps. Check the capture.")
else:
    print(f"Metal presentation timestamps: median {statistics.median(intervals):.3f} ms, "
          f"P95 {intervals[math.ceil(.95 * len(intervals))-1]:.3f} ms, "
          f"P99 {intervals[math.ceil(.99 * len(intervals))-1]:.3f} ms "
          f"({len(intervals)} consecutive intervals).")
