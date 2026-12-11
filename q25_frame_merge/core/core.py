
"""多路变长帧合流入口。

事件是 (producer, seq, ts, size) 四元组：producer 在 [0, producers) 内，seq、ts 非负，size 为正。
同一路 ts 随 seq 严格递增由上游保证。输出帧同样写成 (producer, seq, ts, size)，
按 (ts, producer, seq) 升序发出：一帧只有在任何一路都不可能再送来更早的帧之后才允许发出。
完全相同的重复事件只计一次；已经发出之后才到的同一路同一序号直接丢弃。
push(chunk) 返回本次发出的帧列表，flush() 把剩余帧按序发完。
非法输入必须被拒绝且不影响后续：整块全部合法才生效。

实现要点（仅依赖标准库）：
- 水位线 watermark = 各路已见最大 ts 的最小值；ts < watermark 的帧才允许发出，
  因此堆中始终只保留一个进度差窗口内的帧，缓冲与分片总量无关，十万级分片也有界。
- 去重用每路一个 Python 大整数位图（1<<seq），3000 个序号仅四百余字节，
  远小于等价的 set；同一路同一序号在整个生命周期内只生效一次。
- 堆项键序 (ts, producer, seq, size)，弹出时转回事件四元组，天然满足输出排序。
- push 先完整校验整块，任何一项非法即整体拒绝（抛 ValueError），状态不变。
- FrameMerger 各实例互不共享可变状态，多线程各持一个实例时无数据竞争。
"""

import heapq

__all__ = ["FrameMerger"]


class FrameMerger:
    """多路变长帧的有序合流。"""

    __slots__ = ("_n", "_max_ts", "_seen", "_heap", "_heappush", "_heappop")

    def __init__(self, producers):
        # 严格限定为 int：bool 是 int 的子类，必须显式排除；float 等也一并拒绝。
        if type(producers) is not int or producers <= 0:
            raise ValueError("producers 必须为正整数: %r" % (producers,))
        self._n = producers
        # 每路已见的最大 ts；-1 表示该路尚未到达任何帧。
        self._max_ts = [-1] * producers
        # 每路一个序号位图，bit seq 置 1 表示该序号已经接收过。
        self._seen = [0] * producers
        self._heap = []
        self._heappush = heapq.heappush
        self._heappop = heapq.heappop

    def push(self, chunk):
        n = self._n
        max_ts = self._max_ts
        seen = self._seen
        heappush = self._heappush

        # 先物化为列表并完整校验：整块全部合法才生效，任何非法项都不得改动状态。
        # type(x) is int 同时拒绝 bool（int 子类）与 float，零函数调用开销。
        items = list(chunk)
        for ev in items:
            if (type(ev) is not tuple or len(ev) != 4
                    or type(ev[0]) is not int or type(ev[1]) is not int
                    or type(ev[2]) is not int or type(ev[3]) is not int):
                raise ValueError("非法分片，字段或结构不合法: %r" % (ev,))
            p, seq, ts, size = ev
            if not (0 <= p < n) or seq < 0 or ts < 0 or size <= 0:
                raise ValueError("非法分片，取值越界: %r" % (ev,))

        # 校验通过，逐帧提交。上游保证同一路按 seq 升序送达、ts 随 seq 严格递增。
        for p, seq, ts, size in items:
            bit = 1 << seq
            mask = seen[p]
            if mask & bit:
                # 同一路同一序号重复送达（无论是否已经发出），直接丢弃。
                # 重复序号的 ts 不可能大于该路已见最大值，故也无需更新水位线状态。
                continue
            seen[p] = mask | bit
            if ts > max_ts[p]:
                max_ts[p] = ts
            heappush(self._heap, (ts, p, seq, size))

        # 水位线：任何一路都不可能再送来 ts 小于它的帧。
        watermark = min(max_ts)
        heappop = self._heappop
        heap = self._heap
        out = []
        while heap and heap[0][0] < watermark:
            ts, p, seq, size = heappop(heap)
            out.append((p, seq, ts, size))
        return out

    def flush(self):
        # 流结束后不存在“未来更早的帧”，把剩余帧按 (ts, producer, seq) 全部发完。
        heap = self._heap
        heappop = self._heappop
        out = []
        while heap:
            ts, p, seq, size = heappop(heap)
            out.append((p, seq, ts, size))
        return out
