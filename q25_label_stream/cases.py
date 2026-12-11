
"""种子语料：实体—标签事件流（按种子现场生成，含撤回、升级与重复）。"""
import random

TAGS = tuple("tag%02d" % i for i in range(6))


def make_events(seed=0, count=60000, entities=40):
    """生成事件序列；同一 (entity, tag) 会出现多个版本、撤回与完全相同的重复。"""
    rnd = random.Random(seed)
    events = []
    while len(events) < count:
        ev = ("ent%03d" % rnd.randrange(entities),
              TAGS[rnd.randrange(len(TAGS))],
              rnd.randrange(1, 300),
              0 if rnd.random() < 0.22 else 1)
        events.append(ev)
        events.append(ev)
        if rnd.random() < 0.5:
            events.append((ev[0], ev[1], ev[2] + rnd.randrange(1, 40), 1 - ev[3]))
    events = events[:count]
    rnd.shuffle(events)
    return events


def chunked(events, size):
    """按 size 切成若干块。"""
    return [events[i:i + size] for i in range(0, len(events), size)]
