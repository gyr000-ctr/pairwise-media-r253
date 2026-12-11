
"""验收：与高精度参照一致、分段合并等价、非法输入、常驻上限、吞吐倍数。"""
import random
import time
import tracemalloc
from decimal import Decimal, getcontext

import _golden
import cases
from core.core import MomentTracker

MEM_BUDGET = 8 * 1024
MIN_SPEEDUP = 20.0
REL = 1e-12
getcontext().prec = 60


def precise(values):
    vals = [Decimal(v) for v in values]
    n = len(vals)
    mean = sum(vals) / n
    m2 = sum((v - mean) ** 2 for v in vals)
    m3 = sum((v - mean) ** 3 for v in vals)
    m4 = sum((v - mean) ** 4 for v in vals)
    var = m2 / n
    return (n, mean, var, (m3 / n) / var ** Decimal("1.5"), (m4 / n) / var ** 2 - 3)


def check_stats(got, want):
    assert int(got[0]) == want[0], (got[0], want[0])
    for idx in range(1, 5):
        got_v = Decimal(repr(got[idx]))
        allowed = Decimal(REL) * max(abs(want[idx]), Decimal(1))
        assert abs(got_v - want[idx]) <= allowed, (idx, got[idx], want[idx])


def drive(chunks):
    tracker = MomentTracker()
    snaps = []
    for chunk in chunks:
        tracker.update_many(chunk)
        snaps.append(tracker.stats())
    return snaps, tracker


def reread(chunks):
    store = []
    for chunk in chunks:
        store.extend(chunk)
        n = len(store)
        total = 0.0
        for v in store:
            total += v
        mean = total / n
        m2 = m3 = m4 = 0.0
        for v in store:
            d = v - mean
            d2 = d * d
            m2 += d2
            m3 += d2 * d
            m4 += d2 * d2
        var = m2 / n
        if var > 0.0:
            (m3 / n) / (var ** 1.5)
            (m4 / n) / (var * var) - 3.0
    return None


def main():
    values = cases.make_values(seed=3)
    chunks = cases.chunked(values, 20)
    snaps, tracker = drive(chunks)
    want = precise(values)
    check_stats(snaps[-1], want)
    for i in range(79, len(snaps), 80):
        check_stats(snaps[i], precise(values[:(i + 1) * 20]))
    assert tracker.stats() == snaps[-1]

    parts = [MomentTracker() for _ in range(3)]
    for i, v in enumerate(values):
        parts[i % 3].update(v)
    merged = MomentTracker()
    for part in parts:
        merged.merge(part)
    check_stats(merged.stats(), want)

    shuffled = list(values)
    random.Random(5).shuffle(shuffled)
    mixed = MomentTracker()
    mixed.update_many(shuffled[:5000])
    mixed.update_many(shuffled[5000:])
    check_stats(mixed.stats(), want)

    empty = MomentTracker()
    assert empty.stats() == (0, 0.0, 0.0, 0.0, 0.0)
    single = MomentTracker()
    single.update(2.5)
    one = single.stats()
    assert one[0] == 1 and abs(one[1] - 2.5) <= 1e-15
    copy = MomentTracker()
    copy.merge(single)
    assert copy.stats() == one
    single.merge(MomentTracker())
    assert single.stats() == one

    keep = MomentTracker()
    keep.update_many(values[:200])
    before = keep.stats()
    for bad in (float("nan"), float("inf"), "x", True):
        try:
            keep.update(bad)
        except Exception:
            pass
        else:
            raise AssertionError("非法数值未被拒绝")
        assert keep.stats() == before
    for bad_chunk in ([1.0, 2.0, "x"], [1.0, float("nan")], [1.0, None]):
        try:
            keep.update_many(bad_chunk)
        except Exception:
            pass
        else:
            raise AssertionError("非法分块未被拒绝")
        assert keep.stats() == before
    keep.update(2.0)
    assert keep.stats()[0] == 201

    small = cases.make_values(seed=13, count=800)
    gold_tracker = MomentTracker()
    gold_tracker.update_many(small)
    gold_raw = _golden.DATA["stats"]
    gold_want = (int(gold_raw[0]),) + tuple(Decimal(repr(x)) for x in gold_raw[1:])
    check_stats(gold_tracker.stats(), gold_want)

    tracemalloc.start()
    try:
        mem = MomentTracker()
        peak = 0
        for chunk in chunks:
            tracemalloc.reset_peak()
            mem.update_many(chunk)
            peak = max(peak, tracemalloc.get_traced_memory()[1])
    finally:
        tracemalloc.stop()
    assert peak <= MEM_BUDGET, "常驻 %d 字节超过上限" % peak

    drive(chunks)
    t0 = time.perf_counter()
    drive(chunks)
    t1 = time.perf_counter()
    reread(chunks)
    t2 = time.perf_counter()
    fast = t1 - t0
    slow = t2 - t1
    assert slow >= MIN_SPEEDUP * fast, "加速比 %.1f 不足" % (slow / fast)
    print("OK moment_stats values=%d peak=%d fast=%.4fs slow=%.4fs speedup=%.1f"
          % (len(values), peak, fast, slow, slow / fast))


main()
