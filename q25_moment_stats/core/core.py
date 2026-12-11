"""可合并的在线矩统计（Pébay / Chan 高阶矩并行累积器）。

均值、方差、偏度、峰度全部从中心矩累积量 M1..M4 推出，不保存原始数值，
常驻 O(1)。方差由 M2（非负增量之和）给出，均值远大于波动时也不会出现
E[x^2]-E[x]^2 相消导致的负方差或量级错误。

- update(x) 吃进一个值；update_many(xs) 先整段校验再一次性应用，
  校验失败不落半截数据，状态保持原样。
- 非法值（非数值、bool、NaN、±inf）抛出异常，之后实例仍可继续使用。
- merge(other) 用 Pébay 并行合并公式，任意分段合并的结果与整段
  一次性吃进等价（浮点舍入差异在 1e-12 相对偏差以内）。
- 线程安全：update / update_many / merge / stats 均由内部锁保护，
  八线程并发不出现数据竞争。需要与单线程逐条结果可复现一致时，
  每线程各用一个实例分片累积，最后按固定顺序 merge。

性能基线：每读一次统计量就把已收的数值重扫一遍的读法。
"""

import math
import threading

__all__ = ["MomentTracker"]


def _coerce(value):
    """校验并转成 float；非法值抛异常。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("非法数值: %r" % (value,))
    x = float(value)
    if not math.isfinite(x):
        raise ValueError("非有限数值: %r" % (value,))
    return x


class MomentTracker:
    """可合并的在线矩统计。"""

    __slots__ = ("_n", "_mean", "_m2", "_m3", "_m4", "_lock")

    def __init__(self):
        self._n = 0          # 计数
        self._mean = 0.0     # 当前均值
        self._m2 = 0.0       # 二阶中心矩和（= n * 总体方差）
        self._m3 = 0.0       # 三阶中心矩和
        self._m4 = 0.0       # 四阶中心矩和
        self._lock = threading.Lock()

    # ---- 内部累积（调用方须已持有锁，x 须已校验） ----

    def _add(self, x):
        n1 = self._n
        n = n1 + 1
        delta = x - self._mean
        d2 = delta * delta
        self._mean += delta / n
        # 高阶矩更新引用的是旧累积量，先 M4、M3，最后 M2
        self._m4 += (d2 * d2 * n1 * (n1 * n1 - n1 + 1) / (n * n * n)
                     + 6.0 * d2 * self._m2 / (n * n)
                     - 4.0 * delta * self._m3 / n)
        self._m3 += (delta * d2 * n1 * (n1 - 1) / (n * n)
                     - 3.0 * delta * self._m2 / n)
        self._m2 += d2 * n1 / n
        self._n = n

    # ---- 对外接口 ----

    def update(self, value):
        x = _coerce(value)
        with self._lock:
            self._add(x)

    def update_many(self, values):
        # 先整段校验：任何一个值非法都抛异常且状态不变
        vals = [_coerce(v) for v in values]
        with self._lock:
            for x in vals:
                self._add(x)

    def merge(self, other):
        if not isinstance(other, MomentTracker):
            raise TypeError("只能 merge MomentTracker，收到 %r" % (other,))
        # 先在 other 的锁下取快照，再在 self 的锁下应用，避免死锁
        with other._lock:
            n2, mean2, b2, b3, b4 = (other._n, other._mean,
                                     other._m2, other._m3, other._m4)
        if n2 == 0:
            return
        with self._lock:
            n1 = self._n
            if n1 == 0:
                self._n, self._mean = n2, mean2
                self._m2, self._m3, self._m4 = b2, b3, b4
                return
            n = n1 + n2
            delta = mean2 - self._mean
            d2 = delta * delta
            a2, a3, a4 = self._m2, self._m3, self._m4
            self._mean += delta * n2 / n
            self._m4 = (a4 + b4
                        + d2 * d2 * n1 * n2 * (n1 * n1 - n1 * n2 + n2 * n2)
                        / (n * n * n)
                        + 6.0 * d2 * (n1 * n1 * b2 + n2 * n2 * a2) / (n * n)
                        + 4.0 * delta * (n1 * b3 - n2 * a3) / n)
            self._m3 = (a3 + b3
                        + delta * d2 * n1 * n2 * (n1 - n2) / (n * n)
                        + 3.0 * delta * (n1 * b2 - n2 * a2) / n)
            self._m2 = a2 + b2 + d2 * n1 * n2 / n
            self._n = n

    def stats(self):
        with self._lock:
            n = self._n
            mean = self._mean
            m2, m3, m4 = self._m2, self._m3, self._m4
        if n == 0:
            return (0, 0.0, 0.0, 0.0, 0.0)
        var = m2 / n
        if var > 0.0:
            skew = (m3 / n) / (var * math.sqrt(var))
            kurt = (m4 / n) / (var * var) - 3.0
        else:
            # 常数段（含单点）：高阶矩无定义，按 0 返回，不崩溃
            skew = 0.0
            kurt = 0.0
        return (n, mean, var, skew, kurt)
