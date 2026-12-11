
"""验收：等价性、非法输入、内存上限、吞吐倍数（只断行为，不比对错误编号）。"""
import random
import time
import tracemalloc

import _golden
import cases
from core.core import TagStream

MEM_BUDGET = 96 * 1024
MIN_SPEEDUP = 20.0


def replay(events):
    state = {}
    for entity, tag, version, op in events:
        slots = state.get(entity)
        if slots is None:
            slots = state[entity] = {}
        cur = slots.get(tag)
        if cur is None or version > cur[0] or (version == cur[0] and op < cur[1]):
            slots[tag] = (version, op)
    out = {}
    for entity, slots in state.items():
        tags = tuple(sorted(tag for tag, cell in slots.items() if cell[1] == 1))
        if tags:
            out[entity] = tags
    return out


def drive(events, size):
    stream = TagStream()
    snaps = []
    for i in range(0, len(events), size):
        stream.feed(events[i:i + size])
        snaps.append(stream.snapshot())
    return snaps


def full_replay(events, size):
    seen = []
    snaps = []
    for i in range(0, len(events), size):
        seen.extend(events[i:i + size])
        snaps.append(replay(seen))
    return snaps


def main():
    events = cases.make_events(seed=3, count=60000, entities=40)
    base = drive(events, 200)
    final = base[-1]
    assert final == replay(events)
    assert len(final) > 30
    for size in (37, 1024, 60000):
        assert drive(events, size)[-1] == final, size
    shuffled = list(events)
    random.Random(11).shuffle(shuffled)
    assert drive(shuffled, 555)[-1] == final
    for i in range(0, len(base), 60):
        assert base[i] == replay(events[:(i + 1) * 200]), i

    small = cases.make_events(seed=7, count=1500)
    assert drive(small, 97)[-1] == _golden.DATA["snap"]
    assert drive(small, 1)[-1] == _golden.DATA["snap"]

    stream = TagStream()
    stream.feed(events[:800])
    before = stream.snapshot()
    bad_chunks = [
        [("ent000", "tag00", 1)],
        [("ent000", "tag00", -3, 1)],
        [("ent000", "tag00", 4, 7)],
        [("ent000", 5, 4, 1)],
        [None],
        [("ent000", "tag00", 4, 1), ("ent000", "tag00", 4, 1, 0)],
        [["ent000", "tag00", 4, 1]],
    ]
    for chunk in bad_chunks:
        try:
            stream.feed(chunk)
        except Exception:
            pass
        else:
            raise AssertionError("非法分块未被拒绝: %r" % (chunk,))
        assert stream.snapshot() == before, chunk
    stream.feed(events[800:1600])
    assert stream.snapshot() == replay(events[:1600])

    tracemalloc.start()
    try:
        stream = TagStream()
        peak = 0
        for i in range(0, len(events), 200):
            tracemalloc.reset_peak()
            stream.feed(events[i:i + 200])
            peak = max(peak, tracemalloc.get_traced_memory()[1])
    finally:
        tracemalloc.stop()
    assert peak <= MEM_BUDGET, "峰值额外内存 %d 字节超过上限" % peak

    drive(events, 200)
    t0 = time.perf_counter()
    drive(events, 200)
    t1 = time.perf_counter()
    full_replay(events, 200)
    t2 = time.perf_counter()
    fast = t1 - t0
    slow = t2 - t1
    assert slow >= MIN_SPEEDUP * fast, "加速比 %.1f 不足" % (slow / fast)
    assert fast > 0.0
    print("OK label_stream events=%d peak=%d fast=%.4fs slow=%.4fs speedup=%.1f"
          % (len(events), peak, fast, slow, slow / fast))


main()
