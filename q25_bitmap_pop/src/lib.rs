
//! 位图索引入口（待实现）。
//!
//! `BitIndex::new` 在只读位图上建立索引，之后提供三类查询：
//! - `count()`：全位图 1 的个数；
//! - `rank(pos)`：前 pos 位里 1 的个数，pos 超过位宽返回 None；
//! - `select(k)`：从 0 起第 k 个 1 的位置，k 越界返回 None；
//! - `range_count(lo, hi)`：区间 [lo, hi) 里 1 的个数，参数不合法返回 None。
//!
//! 非法请求只返回 None，不得影响后续查询。索引常驻字节由 `index_bytes()` 给出。

/// 位图上的计数、名次与定位查询。
pub struct BitIndex<'a> {
    _words: &'a [u64],
}

impl<'a> BitIndex<'a> {
    /// 在位图上建立索引。
    pub fn new(words: &'a [u64]) -> Self {
        todo!("BitIndex::new")
    }

    /// 位宽（以位计）。
    pub fn bits(&self) -> u64 {
        todo!("BitIndex::bits")
    }

    /// 索引常驻字节数。
    pub fn index_bytes(&self) -> usize {
        todo!("BitIndex::index_bytes")
    }

    /// 全位图 1 的个数。
    pub fn count(&self) -> u64 {
        todo!("BitIndex::count")
    }

    /// 前 pos 位里 1 的个数；pos 越界返回 None。
    pub fn rank(&self, pos: u64) -> Option<u64> {
        todo!("BitIndex::rank")
    }

    /// 第 k 个 1（从 0 起）的位置；k 越界返回 None。
    pub fn select(&self, k: u64) -> Option<u64> {
        todo!("BitIndex::select")
    }

    /// 区间 [lo, hi) 里 1 的个数；参数不合法返回 None。
    pub fn range_count(&self, lo: u64, hi: u64) -> Option<u64> {
        todo!("BitIndex::range_count")
    }
}
