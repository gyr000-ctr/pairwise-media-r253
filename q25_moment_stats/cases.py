
"""种子语料：均值远大于波动的时序数值。"""
import random

BASE = 1e4
SPREAD = 10.0


def make_values(seed=0, count=12000):
    """基线 1e4、波动 10 的数值，夹杂少量明显离群的点。"""
    rnd = random.Random(seed)
    out = []
    for i in range(count):
        if i % 997 == 0:
            out.append(BASE + 15.0 * SPREAD)
        else:
            out.append(BASE + rnd.gauss(0.0, SPREAD))
    return out


def chunked(values, size):
    return [values[i:i + size] for i in range(0, len(values), size)]
