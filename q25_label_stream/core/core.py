
"""标签流汇聚入口（待实现）。

事件是 (entity, tag, version, op) 四元组：op=1 表示打上标签，op=0 表示撤回标签。
同一 (entity, tag) 只保留 version 最大的那一次；version 相同时以撤回为准。
snapshot() 返回 {entity: 按字典序排好的标签元组}，一个标签都不剩的实体不出现。
feed(chunk) 接收任意可迭代的分块：整块全部合法才生效，出现非法事件时抛异常且状态与
调用前完全一致（非法输入必须被拒绝且不影响后续）。

性能基线：每读一次快照就按已收事件整份重放的直读法。
"""


class TagStream:
    """增量维护实体标签集合。"""

    def __init__(self):
        raise NotImplementedError("TagStream.__init__")

    def feed(self, chunk):
        raise NotImplementedError("TagStream.feed")

    def snapshot(self):
        raise NotImplementedError("TagStream.snapshot")
