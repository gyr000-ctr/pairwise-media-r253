
"""指标打印：吞吐与峰值内存。"""
import time
import tracemalloc

import cases
from core.core import TagStream


def run(events, size):
    stream = TagStream()
    t0 = time.perf_counter()
    for chunk in cases.chunked(events, size):
        stream.feed(chunk)
        stream.snapshot()
    return time.perf_counter() - t0


events = cases.make_events(seed=1)
run(events, 200)
dt = run(events, 200)

chunks = cases.chunked(events, 200)
tracemalloc.start()
stream = TagStream()
peak = 0
for chunk in chunks:
    tracemalloc.reset_peak()
    stream.feed(chunk)
    peak = max(peak, tracemalloc.get_traced_memory()[1])
tracemalloc.stop()
print("events=%d time=%.4fs rate=%.0f/s peak_bytes=%d"
      % (len(events), dt, len(events) / dt, peak))
