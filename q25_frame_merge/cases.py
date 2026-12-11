
"""种子语料：多路交错到达、带重复的变长帧流。"""
import random


def make_events(seed=0, per=3000, producers=8, skew=16):
    """每一路按 seq 升序发出，全局交错时把各路进度差压在 skew 帧以内。"""
    rnd = random.Random(seed)
    events = []
    progress = [0] * producers
    total = per * producers
    while len(events) < total:
        low = min(progress)
        ready = [p for p in range(producers) if progress[p] < low + skew and progress[p] < per]
        p = ready[rnd.randrange(len(ready))]
        seq = progress[p]
        ts = seq * 5 + (seq * 7 + p) % 3
        size = 12 + (seq * 13 + p * 5) % 900
        ev = (p, seq, ts, size)
        events.append(ev)
        if rnd.random() < 0.06:
            events.append(ev)
        progress[p] += 1
    return events


def chunked(events, size):
    return [events[i:i + size] for i in range(0, len(events), size)]
