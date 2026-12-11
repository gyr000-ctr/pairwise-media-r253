
"""指标打印：吞吐与常驻缓冲。"""
import time
import tracemalloc

import cases
from core.core import FrameMerger

PRODUCERS = 8


def run(chunks):
    merger = FrameMerger(PRODUCERS)
    t0 = time.perf_counter()
    emitted = 0
    for chunk in chunks:
        emitted += len(merger.push(chunk))
    emitted += len(merger.flush())
    return time.perf_counter() - t0, emitted


events = cases.make_events(seed=1)
chunks = cases.chunked(events, 128)
run(chunks)
dt, emitted = run(chunks)

tracemalloc.start()
merger = FrameMerger(PRODUCERS)
peak = 0
for chunk in chunks:
    merger.push(chunk)
    peak = max(peak, tracemalloc.get_traced_memory()[0])
merger.flush()
tracemalloc.stop()

print("events=%d emitted=%d time=%.4fs rate=%.0f/s buffer_bytes=%d"
      % (len(events), emitted, dt, len(events) / dt, peak))
