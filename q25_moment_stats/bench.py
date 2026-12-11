
"""指标打印：吞吐与常驻字节。"""
import time
import tracemalloc

import cases
from core.core import MomentTracker


def run(chunks):
    tracker = MomentTracker()
    t0 = time.perf_counter()
    for chunk in chunks:
        tracker.update_many(chunk)
        tracker.stats()
    return time.perf_counter() - t0, tracker.stats()


values = cases.make_values(seed=1)
chunks = cases.chunked(values, 20)
run(chunks)
dt, stats = run(chunks)

tracemalloc.start()
tracker = MomentTracker()
peak = 0
for chunk in chunks:
    tracemalloc.reset_peak()
    tracker.update_many(chunk)
    peak = max(peak, tracemalloc.get_traced_memory()[1])
tracemalloc.stop()

print("values=%d time=%.4fs rate=%.0f/s peak_bytes=%d var=%.6g"
      % (len(values), dt, len(values) / dt, peak, stats[2]))
