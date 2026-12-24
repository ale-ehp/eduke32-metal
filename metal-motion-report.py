#!/usr/bin/env python3
import csv
import math
import statistics
import sys
from pathlib import Path

lines = Path(sys.argv[1]).read_text().splitlines()
start, end = [int(line.split(",")[1]) for line in lines if line.startswith(("# motion-start,", "# motion-end,"))]
rows = list(csv.DictReader(line for line in lines if not line.startswith("#")))
assert end - start == 5_000_000_000 and int(rows[-1]["completion_ns"]) >= end
assert int(rows[0]["completion_ns"]) == start
window = [r for r in rows if int(r["completion_ns"]) <= end]
gpu_ends = [round(float(r["gpu_end_s"]) * 1e9) for r in window]
assert all(a < b for a, b in zip(gpu_ends, gpu_ends[1:]))
ms = sorted((b - a) / 1e6 for a, b in zip(gpu_ends, gpu_ends[1:]))
within = sum(g * 240 <= 1000 for g in ms)
def p(q):
    return ms[math.ceil(q * len(ms)) - 1]
poses = [(int(r["x"]), int(r["y"]), int(r["sector"])) for r in window]
assert len(set(poses)) > 1, "motion not observed"
print(f"{len(ms)} completed GPU frames / 5.000 s, {len(ms)/5:.2f} FPS, P95 {p(.95):.3f}, P99 {p(.99):.3f}, max {ms[-1]:.3f} ms")
print(f"Within 4.166667 ms: {within}/{len(ms)} ({within/len(ms):.1%}).")
scene = statistics.median(int(r["cpu_scene_ns"]) for r in window) / 1e6
encode = statistics.median(int(r["cpu_encode_ns"]) for r in window) / 1e6
gpu = statistics.median((float(r["gpu_end_s"]) - float(r["gpu_start_s"])) * 1000 for r in window)
print(f"Median scene preparation {scene:.3f}, encoding including waits {encode:.3f}, GPU command buffer {gpu:.3f} ms.")
present = [float(l.split(",")[3]) for l in lines if l.startswith("# presented,") and float(l.split(",")[3]) > 0]
print(f"Drawable present callbacks with timestamp: {len(present)}; pose {poses[0]} -> {poses[-1]}.")

if "acquire_ns" in window[0] and "reuse_ns" in window[0]:
    acquire = [int(r["acquire_ns"]) for r in window]
    reuse = [int(r["reuse_ns"]) for r in window]
    total = sum(int(r["cpu_encode_ns"]) for r in window)
    print(f"Median nextDrawable {statistics.median(acquire)/1e6:.3f} ms, "
          f"frame slot check and wait {statistics.median(reuse)/1e6:.4f} ms.")
    if total:
        print(f"Share of total encoding time in nextDrawable: {sum(acquire)/total:.1%}.")
if len(present) >= 2:
    intervals = sorted((b - a) * 1000 for a, b in zip(present, present[1:]))
    if intervals[0] > 0:
        print(f"Metal presentation timestamps: median {statistics.median(intervals):.3f} ms, "
              f"P95 {intervals[math.ceil(.95 * len(intervals))-1]:.3f} ms, "
              f"P99 {intervals[math.ceil(.99 * len(intervals))-1]:.3f} ms.")
    else:
        print("Non-increasing Metal presentation timestamps. Check the capture.")
else:
    print("Presentation cadence unavailable. GPU timings alone do not measure display cadence.")
