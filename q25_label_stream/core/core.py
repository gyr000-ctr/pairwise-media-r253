"""标签流汇聚入口。

事件是 (entity, tag, version, op) 四元组：op=1 表示打上标签，op=0 表示撤回标签。
同一 (entity, tag) 只保留 version 最大的那一次；version 相同时以撤回为准。
snapshot() 返回 {entity: 按字典序排好的标签元组}，一个标签都不剩的实体不出现。
feed(chunk) 接收任意可迭代的分块：整块全部合法才生效，出现非法事件时抛异常且状态与
调用前完全一致。

实现要点：
* 每个 (entity, tag) 只存一个 (version, op) 单元格，打标/撤回/升级/普通重复都是
  一次字典读写，与分块方式、到达顺序无关，天然满足「任意切块、乱序重放」等价。
* 快照按实体现算并缓存，只有真正改变单元格的事件才置脏，读取路径几乎零分配。
* 整个分块先校验后写入，非法分块（缺字段、类型错、版本为负、空实体/标签等）抛出
  ValueError，状态保持原样。
* 全部状态是实例私有的；feed/snapshot 由同一把可重入锁保护，多线程共享实例时
  结果与单线程一致。
"""

import threading


_INVALID = "非法事件: %r"


def _bad(event):
    raise ValueError(_INVALID % (event,))


def _validate(events):
    """校验整块事件；不合法直接抛 ValueError，调用方状态尚未被触碰。"""
    for event in events:
        if type(event) is not tuple or len(event) != 4:
            _bad(event)
        entity, tag, version, op = event
        if type(entity) is not str or not entity:
            _bad(event)
        if type(tag) is not str or not tag:
            _bad(event)
        if type(version) is not int or version < 0:
            _bad(event)
        if type(op) is not int or op not in (0, 1):
            _bad(event)


class TagStream:
    """增量维护实体标签集合。"""

    def __init__(self):
        # 实体 -> {tag: (version, op)}；只保留每个键的胜出单元格。
        self._cells = {}
        # 快照缓存：脏时才重算。
        self._cache = {}
        self._dirty = True
        self._lock = threading.RLock()
        # 行为统计（只做计数，不保留事件本体）。
        self._stats = {
            "events": 0,
            "entities": 0,
            "pairs": 0,
            "tagged": 0,
            "retracted": 0,
            "new_pair": 0,
            "upgraded": 0,
            "same_version": 0,
            "duplicates": 0,
            "stale": 0,
            "active_tags": 0,
        }

    # ---------- 写入 ----------

    def feed(self, chunk):
        """接收一块事件。

        分块须整体合法：任一事件不合法则抛 ValueError，且不改变任何状态。
        迭代器分块会被先物化以保证这种原子性。
        """
        if chunk is None:
            raise TypeError("chunk 不能为 None")
        if not isinstance(chunk, (list, tuple)):
            # 迭代器分块先完整物化，保证「要么整块生效、要么完全不生效」。
            chunk = list(chunk)
        _validate(chunk)
        with self._lock:
            self._apply(chunk)

    def _apply(self, events):
        cells = self._cells
        st = self._stats
        applied = 0
        for entity, tag, version, op in events:
            slots = cells.get(entity)
            if slots is None:
                cells[entity] = {tag: (version, op)}
                st["entities"] += 1
                st["pairs"] += 1
                st["new_pair"] += 1
                if op:
                    st["tagged"] += 1
                else:
                    st["retracted"] += 1
                applied += 1
                continue
            cur = slots.get(tag)
            if cur is None:
                slots[tag] = (version, op)
                st["pairs"] += 1
                st["new_pair"] += 1
                applied += 1
                if op:
                    st["tagged"] += 1
                else:
                    st["retracted"] += 1
            elif version > cur[0]:
                slots[tag] = (version, op)
                st["upgraded"] += 1
                applied += 1
                if op:
                    st["tagged"] += 1
                else:
                    st["retracted"] += 1
            elif version == cur[0]:
                if op < cur[1]:
                    # 同版本撤回优先：0 < 1，撤回覆盖打标（或同 op 无变化）。
                    slots[tag] = (version, op)
                    st["same_version"] += 1
                    applied += 1
                    if op:
                        st["tagged"] += 1
                    else:
                        st["retracted"] += 1
                else:
                    # 完全重复：单元格已是同一 (version, op)。
                    st["duplicates"] += 1
            else:
                # 版本号回退：旧事件，忽略。
                st["stale"] += 1
        st["events"] += len(events)
        if applied:
            self._dirty = True

    # ---------- 读取 ----------

    def snapshot(self):
        """返回当前 {entity: 标签元组} 的一致快照（新字典，可安全持有/修改）。"""
        with self._lock:
            if self._dirty:
                out = {}
                for entity, slots in self._cells.items():
                    tags = [tag for tag, cell in slots.items() if cell[1]]
                    if tags:
                        if len(tags) > 1:
                            tags.sort()
                        out[entity] = tuple(tags)
                self._cache = out
                self._dirty = False
            return dict(self._cache)

    def stats(self):
        """返回累计行为计数（新字典）。"""
        with self._lock:
            snap = dict(self._stats)
            snap["entities"] = len(self._cells)
            snap["active_tags"] = sum(len(v) for v in self._cache.values()) \
                if not self._dirty else self._count_active()
            return snap

    def _count_active(self):
        return sum(
            1 for slots in self._cells.values()
            for cell in slots.values() if cell[1]
        )
