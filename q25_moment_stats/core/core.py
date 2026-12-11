
"""在线矩统计入口（待实现）。

update(x) 吃进一个值，update_many(xs) 吃进一段；stats() 返回
(count, 均值, 方差, 偏度, 峰度)，方差等用总体矩（除以 n），峰度是超额峰度。
merge(other) 把另一个同样累积出来的状态并进来，结果必须与一次性吃完全部数值等价。
非法值（非数值、NaN、无穷）必须被拒绝且不影响后续。

性能基线：每读一次统计量就把已收的数值重扫一遍的读法。
"""


class MomentTracker:
    """可合并的在线矩统计。"""

    def __init__(self):
        raise NotImplementedError("MomentTracker.__init__")

    def update(self, value):
        raise NotImplementedError("MomentTracker.update")

    def update_many(self, values):
        raise NotImplementedError("MomentTracker.update_many")

    def merge(self, other):
        raise NotImplementedError("MomentTracker.merge")

    def stats(self):
        raise NotImplementedError("MomentTracker.stats")
