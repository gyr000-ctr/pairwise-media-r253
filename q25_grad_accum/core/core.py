
"""加权梯度累积入口（待实现）。

add(grads, weight) 把一列梯度按 weight 累加进内部状态；value() 返回当前各列的累积值。
value()[j] 必须等于把所有小批的 weight * grads[j] 做精确求和的结果（一个 ulp 量级），
而不是把它们按到达顺序做朴素浮点累加。
add 必须整批校验：长度不符、非有限值、非有限权重都要抛异常且状态不变。
reset() 清空状态。

性能基线：每读一次累积值就把已收的全部小批重算一遍的读法。
"""


class GradAccumulator:
    """按列累积加权梯度。"""

    def __init__(self, width):
        raise NotImplementedError("GradAccumulator.__init__")

    def add(self, grads, weight=1.0):
        raise NotImplementedError("GradAccumulator.add")

    def value(self):
        raise NotImplementedError("GradAccumulator.value")

    def reset(self):
        raise NotImplementedError("GradAccumulator.reset")
