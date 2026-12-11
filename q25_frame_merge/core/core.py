
"""多路变长帧合流入口（待实现）。

事件是 (producer, seq, ts, size) 四元组：producer 在 [0, producers) 内，seq、ts 非负，size 为正。
同一路 ts 随 seq 严格递增由上游保证。输出帧同样写成 (producer, seq, ts, size)，
按 (ts, producer, seq) 升序发出：一帧只有在任何一路都不可能再送来更早的帧之后才允许发出。
完全相同的重复事件只计一次；已经发出之后才到的同一路同一序号直接丢弃。
push(chunk) 返回本次发出的帧列表，flush() 把剩余帧按序发完。
非法输入必须被拒绝且不影响后续：整块全部合法才生效。

性能基线：每收到一个分片就把已收事件整份重排一遍的读法。
"""


class FrameMerger:
    """多路变长帧的有序合流。"""

    def __init__(self, producers):
        raise NotImplementedError("FrameMerger.__init__")

    def push(self, chunk):
        raise NotImplementedError("FrameMerger.push")

    def flush(self):
        raise NotImplementedError("FrameMerger.flush")
