
"""验收：精度、非法输入、内存上限、吞吐倍数。"""
import math
import time
import tracemalloc

import _golden
import cases
from core.core import GradAccumulator

MEM_BUDGET = 16 * 1024
MIN_SPEEDUP = 20.0
REL = 1e-12


def exact(batches, width):
    return [math.fsum(weight * grads[j] for grads, weight in batches) for j in range(width)]


def drive(acc, batches):
    for grads, weight in batches:
        acc.add(grads, weight)
        acc.value()
    return acc.value()


def reread(batches, width):
    store = []
    for grads, weight in batches:
        store.append((grads, weight))
        for j in range(width):
            math.fsum(row[0][j] * row[1] for row in store)
    return None


def main():
    batches = cases.make_batches(seed=5)
    width = len(batches[0][0])
    got = drive(GradAccumulator(width), batches)
    want = exact(batches, width)
    for j in range(width):
        allowed = REL * max(1.0, abs(want[j]))
        assert abs(got[j] - want[j]) <= allowed, (j, got[j], want[j])

    small = cases.make_batches(seed=11, count=140, width=12)
    small_got = drive(GradAccumulator(12), small)
    gold = _golden.DATA["values"]
    assert len(gold) == 12
    for j, want_v in enumerate(gold):
        assert abs(small_got[j] - want_v) <= REL * max(1.0, abs(want_v))

    acc = GradAccumulator(width)
    zero = acc.value()
    assert zero == [0.0] * width
    for bad in ([0.0] * (width - 1), [0.0] * width + [1.0], "x"):
        try:
            acc.add(bad, 1.0)
        except Exception:
            pass
        else:
            raise AssertionError("长度不符未被拒绝")
        assert acc.value() == zero
    for bad_weight in (float("nan"), float("inf")):
        try:
            acc.add([1.0] * width, bad_weight)
        except Exception:
            pass
        else:
            raise AssertionError("非法权重未被拒绝")
        assert acc.value() == zero
    bad_grads = [1.0] * width
    bad_grads[3] = float("nan")
    try:
        acc.add(bad_grads, 1.0)
    except Exception:
        pass
    else:
        raise AssertionError("非法梯度未被拒绝")
    assert acc.value() == zero

    acc.add([1.0] * width, 0.5)
    assert abs(acc.value()[0] - 0.5) <= 1e-15
    acc.add([-1.0] * width, 0.5)
    assert abs(acc.value()[0]) <= 1e-15
    acc.reset()
    assert acc.value() == [0.0] * width

    tracemalloc.start()
    try:
        mem_acc = GradAccumulator(width)
        peak = 0
        for grads, weight in batches:
            tracemalloc.reset_peak()
            mem_acc.add(grads, weight)
            mem_acc.value()
            peak = max(peak, tracemalloc.get_traced_memory()[1])
    finally:
        tracemalloc.stop()
    assert peak <= MEM_BUDGET, "峰值额外内存 %d 字节超过上限" % peak

    drive(GradAccumulator(width), batches)
    t0 = time.perf_counter()
    drive(GradAccumulator(width), batches)
    t1 = time.perf_counter()
    reread(batches, width)
    t2 = time.perf_counter()
    fast = t1 - t0
    slow = t2 - t1
    assert slow >= MIN_SPEEDUP * fast, "加速比 %.1f 不足" % (slow / fast)
    print("OK grad_accum width=%d batches=%d peak=%d fast=%.4fs slow=%.4fs speedup=%.1f"
          % (width, len(batches), peak, fast, slow, slow / fast))


main()
