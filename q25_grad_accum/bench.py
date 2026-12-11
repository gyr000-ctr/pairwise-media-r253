
"""指标打印：吞吐与峰值内存。"""
import time
import tracemalloc

import cases
from core.core import GradAccumulator


def run(batches, width):
    acc = GradAccumulator(width)
    t0 = time.perf_counter()
    for grads, weight in batches:
        acc.add(grads, weight)
        acc.value()
    return time.perf_counter() - t0


batches = cases.make_batches(seed=1)
width = len(batches[0][0])
run(batches, width)
dt = run(batches, width)

tracemalloc.start()
acc = GradAccumulator(width)
peak = 0
for grads, weight in batches:
    tracemalloc.reset_peak()
    acc.add(grads, weight)
    acc.value()
    peak = max(peak, tracemalloc.get_traced_memory()[1])
values = acc.value()
tracemalloc.stop()

print("batches=%d width=%d time=%.4fs peak_bytes=%d col0=%.6f"
      % (len(batches), width, dt, peak, values[0]))
