
"""种子语料：量级悬殊、首尾相消的加权梯度小批。"""
import random


def make_batches(seed=0, count=600, width=32):
    """首个小批给到 1e12 量级，末个小批精确抵消它，中间是 ±1 量级的小分量。"""
    rnd = random.Random(seed)
    head = [rnd.uniform(-1.0, 1.0) * 1e12 for _ in range(width)]
    out = [(list(head), 1.0)]
    for _ in range(count - 2):
        out.append(([rnd.uniform(-1.0, 1.0) for _ in range(width)], rnd.uniform(0.5, 1.5)))
    out.append(([-x for x in head], 1.0))
    return out
