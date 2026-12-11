"""加权梯度累积：按列维护 math.fsum 风格的精确部分和。

每列保留一组互不重叠的部分和（partials），其精确值之和等于已收全部小批
``weight * grads[j]`` 的精确总和；``value()`` 用 ``math.fsum`` 折叠，得到
正确舍入结果，与对全部小批直接跑 ``math.fsum`` 逐项一致（相对偏差远低于
1e-12，正常语料逐位相同），不会像朴素累加那样被 1e12 量级的分量吃掉
±1 量级的小分量。

常驻状态只随列宽与浮点指数范围增长：每列 partials 数量受双精度指数范围
硬约束（有界，常见语料为个位数），不随步数线性上涨，因此不保留任何小批。
畸形输入（列宽不符、权重/分量非有限、空小批）整批校验、先验后改，拒绝时
内部状态不变、绝不越界。所有公开操作持同一把锁，八线程并发与单线程逐条
喂入结果一致，不存在数据竞争。仅使用 Python 标准库。
"""

import math
import threading

_isfinite = math.isfinite
_fsum = math.fsum
_abs = abs


class GradAccumulator:
    """按列累积加权梯度；常量级常驻内存，读取值与 math.fsum 参照一致。"""

    def __init__(self, width):
        if not isinstance(width, int) or isinstance(width, bool) or width < 0:
            raise ValueError("width 必须是非负整数")
        self._width = width
        # 每列一个 partials 列表：互不重叠的精确部分和。
        self._cols = [[] for _ in range(width)]
        self._lock = threading.Lock()

    def add(self, grads, weight=1.0):
        """把一整批梯度按 weight 加权后并入各列；畸形输入整批拒绝、状态不变。"""
        try:
            w = float(weight)
        except (TypeError, ValueError):
            raise TypeError("weight 必须是数值类型")
        if not _isfinite(w):
            raise ValueError("weight 必须有限，拒绝 nan/inf")

        n = self._width
        try:
            length = len(grads)
        except TypeError:
            raise TypeError("grads 必须是按列对齐的有限长度序列")
        if length != n:
            raise ValueError(
                "grads 长度 %d 与声明列宽 %d 不符" % (length, n))

        # 先整批校验并把加权分量落地到本地临时表：任何一列非有限（含
        # 相乘溢出成 inf）都在触碰内部状态前抛出，保证拒绝后状态不变、
        # 绝不越界。长度已在上面核对，故推导式不会越界。
        products = [g * w for g in grads]
        for j in range(n):
            if not _isfinite(products[j]):
                raise ValueError("第 %d 列加权分量非有限" % j)

        # 第二遍：逐列并入精确部分和。与 CPython math.fsum 的 sum_accum
        # 同构——每次合并满足 hi + lo == x + y（精确无舍入），lo 为 0 即
        # 丢弃，因此 partials 始终是已并入数值的一个精确（不重叠）分解。
        with self._lock:
            cols = self._cols
            for j in range(n):
                partials = cols[j]
                x = products[j]
                k = 0
                for y in partials:
                    if _abs(x) < _abs(y):
                        x, y = y, x
                    hi = x + y
                    lo = y - (hi - x)
                    if lo:
                        partials[k] = lo
                        k += 1
                    x = hi
                if k < len(partials):
                    partials[k] = x
                    del partials[k + 1:]
                else:
                    partials.append(x)

    def value(self):
        """返回各列当前累积值（新列表，调用方可自由持有/修改）。"""
        with self._lock:
            return [_fsum(p) for p in self._cols]

    def reset(self):
        """清空全部累积状态。"""
        with self._lock:
            self._cols = [[] for _ in range(self._width)]
