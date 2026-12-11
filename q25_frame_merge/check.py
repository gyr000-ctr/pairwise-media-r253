
"""验收：帧序等价、任意切块、非法输入、缓冲上限、吞吐倍数。"""
import random
import time
import tracemalloc

import _golden
import cases
from core.core import FrameMerger

BUF_BUDGET = 64 * 1024
MIN_SPEEDUP = 20.0
PRODUCERS = 8


def oracle(events):
    seen = {}
    for producer, seq, ts, size in events:
        seen.setdefault((producer, seq), (producer, seq, ts, size))
    return sorted(seen.values(), key=lambda e: (e[2], e[0], e[1]))


def drive(chunks):
    merger = FrameMerger(PRODUCERS)
    out = []
    for chunk in chunks:
        out.extend(merger.push(chunk))
    out.extend(merger.flush())
    return out


def resort(chunks):
    store = []
    done = set()
    max_ts = [-1] * PRODUCERS
    out = []
    for chunk in chunks:
        store.extend(chunk)
        for producer, seq, ts, size in store:
            if ts > max_ts[producer]:
                max_ts[producer] = ts
        watermark = min(max_ts)
        for producer, seq, ts, size in sorted(store, key=lambda e: (e[2], e[0], e[1])):
            key = (producer, seq)
            if key in done or ts >= watermark:
                continue
            done.add(key)
            out.append((producer, seq, ts, size))
    for producer, seq, ts, size in sorted(store, key=lambda e: (e[2], e[0], e[1])):
        key = (producer, seq)
        if key in done:
            continue
        done.add(key)
        out.append((producer, seq, ts, size))
    return out


def main():
    events = cases.make_events(seed=3)
    want = oracle(events)
    assert len(want) == len(set((e[0], e[1]) for e in events))
    assert len(want) > 20000
    for size in (13, 128, 4096, len(events)):
        got = drive(cases.chunked(events, size))
        assert got == want, size
        assert got == sorted(got, key=lambda e: (e[2], e[0], e[1]))

    small = cases.make_events(seed=17, per=300, producers=PRODUCERS, skew=8)
    small_want = oracle(small)
    assert drive(cases.chunked(small, 1)) == small_want
    assert drive(cases.chunked(small, 64)) == _golden.DATA["frames"]

    merger = FrameMerger(PRODUCERS)
    merger.push(events[:400])
    bad_chunks = [
        [(9, 0, 0, 10)],
        [(0, -1, 0, 10)],
        [(0, 0, 0, 0)],
        [(0, 0, -5, 10)],
        [(0, 0, 5)],
        [None],
        [(0, 0, 5, 3.5)],
        [["0", 0, 0, 1]],
    ]
    for chunk in bad_chunks:
        try:
            merger.push(chunk)
        except Exception:
            pass
        else:
            raise AssertionError("非法分片未被拒绝: %r" % (chunk,))
    out = []
    for chunk in cases.chunked(events[400:], 64):
        out.extend(merger.push(chunk))
    out.extend(merger.flush())
    kept = set((e[0], e[1]) for e in events[:400])
    assert len(out) > 0
    assert [e for e in out if (e[0], e[1]) not in kept] == [e for e in want if (e[0], e[1]) not in kept]

    chunks = cases.chunked(events, 128)
    tracemalloc.start()
    try:
        merger = FrameMerger(PRODUCERS)
        peak = 0
        for chunk in chunks:
            merger.push(chunk)
            peak = max(peak, tracemalloc.get_traced_memory()[0])
        merger.flush()
    finally:
        tracemalloc.stop()
    assert peak <= BUF_BUDGET, "缓冲 %d 字节超过上限" % peak

    drive(chunks)
    t0 = time.perf_counter()
    drive(chunks)
    t1 = time.perf_counter()
    resort(chunks)
    t2 = time.perf_counter()
    fast = t1 - t0
    slow = t2 - t1
    assert slow >= MIN_SPEEDUP * fast, "加速比 %.1f 不足" % (slow / fast)
    print("OK frame_merge events=%d frames=%d peak=%d fast=%.4fs slow=%.4fs speedup=%.1f"
          % (len(events), len(want), peak, fast, slow, slow / fast))


main()
