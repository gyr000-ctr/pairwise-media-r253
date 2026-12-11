//! 位图索引入口。
//!
//! `BitIndex::new` 在只读位图上建立索引，之后提供三类查询：
//! - `count()`：全位图 1 的个数；
//! - `rank(pos)`：前 pos 位里 1 的个数，pos 超过位宽返回 None；
//! - `select(k)`：从 0 起第 k 个 1 的位置，k 越界返回 None；
//! - `range_count(lo, hi)`：区间 [lo, hi) 里 1 的个数，参数不合法返回 None。
//!
//! 非法请求只返回 None，不影响后续查询。索引常驻字节由 `index_bytes()` 给出。
//!
//! 索引结构：只保存「每块之前的 1 总数」这张稀疏前缀表 —— 位图按块划分、
//! 块内按 2 的幂对齐，每块最少 512 位、块数上限 500，块大小随位图规模翻倍，
//! 因此无论位图多大前缀表都不超过 4 KB。count/rank/select/range_count 都先在
//! 前缀表跳到最近的块，再在块内对整字做 popcount（极少数字位用掩码），
//! 查询代价与位图规模几乎无关，不再逐位扫描。所有字段只读，可被多线程共享。

/// 每个索引块最少覆盖的字数（64 位字，即 512 位），块大小必为 2 的幂。
const MIN_BLOCK_SHIFT: u32 = 3;
/// 索引前缀表的最大项数（不含末尾的总数项），借此把常驻内存压在 4 KB 内：
/// 结构体 64 字节 + (500+1)*8 字节 = 4072 字节，仍在 4096 以内。
const MAX_BLOCKS: usize = 500;

/// 返回 `w` 中第 `k` 个 1（从 0 起）的位偏移，要求 `k < popcount(w)`。
///
/// 对 32/16/8/4/2/1 逐级二分：每级比较低半区 1 的个数，最多 6 次 popcount，
/// 不随字内名次线性增长。
#[inline]
fn select_in_word(w: u64, k: u64) -> u64 {
    let mut x = w;
    let mut k = k;
    let mut pos = 0u64;
    for shift in [32u32, 16, 8, 4, 2, 1] {
        let low = (x & ((1u64 << shift) - 1)).count_ones() as u64;
        if k >= low {
            k -= low;
            x >>= shift;
            pos += shift as u64;
        }
    }
    pos
}

/// 位图上的计数、名次与定位查询。
pub struct BitIndex<'a> {
    words: &'a [u64],
    /// 位宽（位）。
    bits: u64,
    /// 全位图 1 的个数。
    count: u64,
    /// 每块覆盖字数的桶下标：块内有 `1 << block_shift` 个字；
    /// 从 `MIN_BLOCK_SHIFT` 起按规模翻倍，保证块数不超上限。
    block_shift: u32,
    /// 索引常驻字节数，建表时一次算定。
    bytes: usize,
    /// `prefix[b]` 是前 b 块（共 `b << block_shift` 个字）里 1 的总数；
    /// 末尾多一项保存全图总数。
    prefix: Vec<u64>,
}

#[inline]
fn popcount(word: u64) -> u64 {
    word.count_ones() as u64
}

/// 统计整字切片里 1 的总数；4 条独立累加链让 popcnt 的延迟被并行掩盖。
#[inline]
fn popcount_words(words: &[u64]) -> u64 {
    // 单字以内的小切片直接查完，省掉分块循环。
    if words.len() <= 2 {
        return words.iter().map(|&w| popcount(w)).sum();
    }
    let mut lanes = [0u64; 4];
    let (full, tail) = words.as_chunks::<4>();
    for chunk in full {
        lanes[0] += popcount(chunk[0]);
        lanes[1] += popcount(chunk[1]);
        lanes[2] += popcount(chunk[2]);
        lanes[3] += popcount(chunk[3]);
    }
    let mut c = lanes[0] + lanes[1] + lanes[2] + lanes[3];
    for &w in tail {
        c += popcount(w);
    }
    c
}

/// 低 `n` 位为 1 的掩码，`n` 在 0..=64；n==64 时返回全 1。
#[inline]
fn low_mask(n: u32) -> u64 {
    if n >= 64 {
        u64::MAX
    } else {
        (1u64 << n) - 1
    }
}

/// 把 `[lo, hi)` 落在同一个字内的位段掩码；要求 hi - lo <= 64 且同字。
#[inline]
fn span_mask(lo_off: u32, hi_off: u32) -> u64 {
    low_mask(hi_off) & !low_mask(lo_off)
}

impl<'a> BitIndex<'a> {
    /// 在位图上建立索引。
    pub fn new(words: &'a [u64]) -> Self {
        let bits = words.len() as u64 * 64;
        // 块大小取不小于 ceil(len / MAX_BLOCKS) 的 2 的幂，一兆位规模下块数
        // 远低于 MAX_BLOCKS；块数上限保证前缀表不超 4 KB。
        let needed = words.len().div_ceil(MAX_BLOCKS);
        let mut block_shift = MIN_BLOCK_SHIFT;
        while block_shift < 62 && (1usize << block_shift) < needed {
            block_shift += 1;
        }
        let block_words = 1usize << block_shift;
        let blocks = words.len().div_ceil(block_words);
        let mut prefix = Vec::with_capacity(blocks + 1);
        let mut acc = 0u64;
        prefix.push(acc);
        for chunk in words.chunks(block_words) {
            acc += chunk.iter().map(|&w| popcount(w)).sum::<u64>();
            prefix.push(acc);
        }
        BitIndex {
            words,
            bits,
            count: acc,
            block_shift,
            bytes: std::mem::size_of::<BitIndex>()
                + prefix.len() * std::mem::size_of::<u64>(),
            prefix,
        }
    }

    /// 位宽（以位计）。
    pub fn bits(&self) -> u64 {
        self.bits
    }

    /// 索引常驻字节数（结构体本身加堆上的前缀表）。
    pub fn index_bytes(&self) -> usize {
        self.bytes
    }

    /// 全位图 1 的个数。
    pub fn count(&self) -> u64 {
        self.count
    }

    /// 前 pos 位里 1 的个数；pos 越界返回 None。
    pub fn rank(&self, pos: u64) -> Option<u64> {
        if pos > self.bits {
            return None;
        }
        Some(self.rank_unchecked(pos))
    }

    /// 前 pos 位里 1 的个数，要求 pos <= bits。
    #[inline]
    fn rank_unchecked(&self, pos: u64) -> u64 {
        if pos == self.bits {
            return self.count;
        }
        let full_words = (pos / 64) as usize;
        let rem = (pos % 64) as u32;
        let block = full_words >> self.block_shift;
        let start_word = block << self.block_shift;
        let mut c = self.prefix[block];
        for &w in &self.words[start_word..full_words] {
            c += popcount(w);
        }
        if rem != 0 {
            c += popcount(self.words[full_words] & low_mask(rem));
        }
        c
    }

    /// 第 k 个 1（从 0 起）的位置；k 越界返回 None。
    pub fn select(&self, k: u64) -> Option<u64> {
        if k >= self.count {
            return None;
        }
        self.select_unchecked(k)
    }

    /// 第 k 个 1 的位置，要求 k < count。
    #[inline]
    fn select_unchecked(&self, k: u64) -> Option<u64> {
        // 找 b 使 prefix[b] <= k < prefix[b+1]。
        let b = self.prefix.partition_point(|&p| p <= k) - 1;
        let start = b << self.block_shift;
        let end = (start + (1usize << self.block_shift)).min(self.words.len());
        let mut base = self.prefix[b];
        for i in start..end {
            let w = self.words[i];
            let pc = popcount(w);
            if base + pc > k {
                let off = select_in_word(w, k - base);
                return Some((i as u64) * 64 + off);
            }
            base += pc;
        }
        // 前缀表与数据一致时不会走到这里；保持不 panic。
        None
    }

    /// 区间 [lo, hi) 里 1 的个数；参数不合法返回 None。
    pub fn range_count(&self, lo: u64, hi: u64) -> Option<u64> {
        if lo > hi || hi > self.bits {
            return None;
        }
        Some(self.range_unchecked(lo, hi))
    }

    /// 统计 [lo, hi) 的 1 个数，要求 0 <= lo <= hi <= bits。
    #[inline]
    fn range_unchecked(&self, lo: u64, hi: u64) -> u64 {
        if lo == hi {
            return 0;
        }
        let lo_word = (lo / 64) as usize;
        let hi_word = (hi / 64) as usize;
        let lo_off = (lo % 64) as u32;
        let hi_off = (hi % 64) as u32;

        // 同一字内的极短区间：一次掩码 popcount。
        if lo_word == hi_word {
            return popcount(self.words[lo_word] & span_mask(lo_off, hi_off));
        }

        let mut c = 0u64;
        let mut start = lo_word;
        if lo_off != 0 {
            c += popcount(self.words[lo_word] & !low_mask(lo_off));
            start += 1;
        }
        let end = hi_word;
        if hi_off != 0 {
            c += popcount(self.words[hi_word] & low_mask(hi_off));
        }

        // 中间的完整字：短区间直接相加，长区间借块前缀跳过整块。
        if start < end {
            let b0 = start >> self.block_shift;
            let b1 = end >> self.block_shift;
            if b0 == b1 {
                c += popcount_words(&self.words[start..end]);
            } else if b1 == b0 + 1 {
                let b0_end = (b0 + 1) << self.block_shift;
                c += popcount_words(&self.words[start..b0_end]);
                c += popcount_words(&self.words[b0_end..end]);
            } else {
                let b0_end = (b0 + 1) << self.block_shift;
                c += popcount_words(&self.words[start..b0_end]);
                c += self.prefix[b1] - self.prefix[b0 + 1];
                let b1_start = b1 << self.block_shift;
                c += popcount_words(&self.words[b1_start..end]);
            }
        }
        c
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn build(words: usize, mut state: u64) -> Vec<u64> {
        let mut out = Vec::with_capacity(words);
        for _ in 0..words {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            out.push(state);
        }
        out
    }

    fn naive(words: &[u64], lo: u64, hi: u64) -> u64 {
        let mut c = 0u64;
        let mut i = lo;
        while i < hi {
            let take = (hi - i).min(64 - (i % 64));
            let w = words[(i / 64) as usize] >> (i % 64);
            let m = if take >= 64 {
                u64::MAX
            } else {
                (1u64 << take) - 1
            };
            c += (w & m).count_ones() as u64;
            i += take;
        }
        c
    }

    /// 真正的逐位扫描基线：每次只看 1 位，带下标检查。
    #[inline(never)]
    fn bit_by_bit(words: &[u64], lo: u64, hi: u64) -> u64 {
        let mut c = 0u64;
        let mut i = lo;
        while i < hi {
            if (words[(i >> 6) as usize] >> (i & 63)) & 1 == 1 {
                c += 1;
            }
            i += 1;
        }
        c
    }

    #[test]
    fn five_classes() {
        // 空
        let empty: [u64; 0] = [];
        let e = BitIndex::new(&empty);
        assert_eq!(e.bits(), 0);
        assert_eq!(e.count(), 0);
        assert_eq!(e.rank(0), Some(0));
        assert_eq!(e.rank(1), None);
        assert_eq!(e.select(0), None);
        assert_eq!(e.range_count(0, 0), Some(0));
        assert_eq!(e.range_count(0, 1), None);
        assert_eq!(e.range_count(1, 0), None);

        // 全零
        let zero = [0u64; 100];
        let z = BitIndex::new(&zero);
        assert_eq!(z.count(), 0);
        assert_eq!(z.select(0), None);
        for p in 0..=6400 {
            assert_eq!(z.rank(p), Some(0));
        }

        // 全一
        let ones = [u64::MAX; 100];
        let o = BitIndex::new(&ones);
        assert_eq!(o.count(), 6400);
        for k in 0..6400 {
            assert_eq!(o.select(k), Some(k));
        }
        assert_eq!(o.select(6400), None);
        assert_eq!(o.range_count(0, 6400), Some(6400));
        assert_eq!(o.range_count(3, 6400), Some(6397));

        // 稀疏
        let mut sparse = vec![0u64; 200];
        sparse[0] = 1;
        sparse[100] = 1 << 63;
        sparse[199] = 1 << 17;
        let s = BitIndex::new(&sparse);
        assert_eq!(s.count(), 3);
        assert_eq!(s.select(0), Some(0));
        assert_eq!(s.select(1), Some(6400 + 63));
        assert_eq!(s.select(2), Some(12736 + 17));

        // 密集
        let dense = build(300, 0xA5A5_5A5A_1234_5678);
        let d = BitIndex::new(&dense);
        assert_eq!(d.count(), dense.iter().map(|w| w.count_ones() as u64).sum());
        assert_eq!(d.rank(d.bits()), Some(d.count()));

        // 单字
        let one = [0x8000_0000_0000_0001u64];
        let w = BitIndex::new(&one);
        assert_eq!(w.count(), 2);
        assert_eq!(w.select(0), Some(0));
        assert_eq!(w.select(1), Some(63));
        assert_eq!(w.select(2), None);

        // 全零位图上的畸形区间
        assert_eq!(z.range_count(6400, 6401), None);
        assert_eq!(z.range_count(10, 5), None);
    }

    #[test]
    fn matches_naive_everywhere() {
        for words in 0..=200usize {
            let data = build(words, 0x9E37_79B9_7F4A_7C15 ^ words as u64);
            let idx = BitIndex::new(&data);
            let bits = data.len() as u64 * 64;
            let mut total = 0u64;
            for pos in 0..=bits {
                assert_eq!(idx.rank(pos), Some(total), "words={} pos={}", words, pos);
                if pos < bits && (data[(pos >> 6) as usize] >> (pos & 63)) & 1 == 1 {
                    total += 1;
                }
            }
            assert_eq!(idx.count(), total);
            for k in 0..total {
                let p = idx.select(k).unwrap();
                assert_eq!(idx.rank(p), Some(k));
            }
            assert_eq!(idx.select(total), None);

            let mut state = 1u64;
            for _ in 0..100 {
                state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
                let a = state % (bits + 1);
                let b = (state >> 17) % (bits + 1);
                let (lo, hi) = if a <= b { (a, b) } else { (b, a) };
                assert_eq!(
                    idx.range_count(lo, hi),
                    Some(naive(&data, lo, hi)),
                    "words={} lo={} hi={}",
                    words,
                    lo,
                    hi
                );
            }
        }
    }

    #[test]
    fn matches_naive_on_large_bitmaps() {
        // 块大小随规模翻倍，跨过 4096 位块与更大块的边界。
        for &words in &[4096usize, 32_000, 33_000, 1 << 14, 1 << 16] {
            let data = build(words, 0x5DEE_CE66_D1B3_2B4B ^ words as u64);
            let idx = BitIndex::new(&data);
            let bits = idx.bits();
            let mut total = 0u64;
            let step = (words / 300).max(1) as u64 * 64;
            let mut probes: Vec<u64> = (0..=bits).step_by(step as usize).collect();
            probes.extend([bits / 2 - 1, bits / 2, bits / 2 + 1, bits - 1, bits]);
            for &pos in &probes {
                let want = naive(&data, 0, pos);
                assert_eq!(idx.rank(pos), Some(want), "words={words} pos={pos}");
                total = want;
            }
            assert_eq!(idx.count(), total, "words={words}");

            let mut state = 12345u64;
            for _ in 0..500 {
                state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
                let a = state % (bits + 1);
                let b = (state >> 23) % (bits + 1);
                let (lo, hi) = if a <= b { (a, b) } else { (b, a) };
                assert_eq!(
                    idx.range_count(lo, hi),
                    Some(naive(&data, lo, hi)),
                    "words={words} lo={lo} hi={hi}"
                );
            }

            for k in (0..total).step_by((total / 200).max(1) as usize) {
                let pos = idx.select(k).unwrap();
                assert_eq!(idx.rank(pos), Some(k), "words={words} k={k}");
            }
        }
    }

    #[test]
    fn select_in_word_all_positions() {
        let words: [u64; 6] = [
            0x0000_0000_0000_0000,
            0x8000_0000_0000_0001,
            0x0102_0408_1020_4080,
            0xAAAA_AAAA_AAAA_AAAA,
            0x5555_5555_5555_5555,
            u64::MAX,
        ];
        for &w in &words {
            let pc = w.count_ones() as u64;
            for k in 0..pc {
                let off = select_in_word(w, k);
                assert_eq!((w >> off) & 1, 1, "w={w:#x} k={k} off={off}");
                let lower = if off == 0 {
                    0
                } else {
                    (w & ((1u64 << off) - 1)).count_ones() as u64
                };
                assert_eq!(lower, k, "w={w:#x} k={k} off={off}");
            }
        }
    }

    #[test]
    fn query_throughput_and_size_targets() {
        // 一兆位规模下：常驻 <= 4 KB，且查询吞吐至少是逐位扫描的 20 倍。
        let mega = build(1 << 14, 0x2468_ACE0_1357_9BDF);
        let idx = BitIndex::new(&mega);
        assert_eq!(idx.bits(), 1 << 20);
        assert!(idx.index_bytes() <= 4096);

        let bits = 1u64 << 20;
        let mut ranges = Vec::with_capacity(192);
        let mut state = 0xABCD_1234u64;
        for _ in 0..192 {
            state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
            let lo = (state >> 8) % (bits - 4096);
            ranges.push((lo, lo + 4096));
        }

        let mut want = Vec::with_capacity(ranges.len());
        for &(lo, hi) in &ranges {
            let w = naive(&mega, lo, hi);
            assert_eq!(idx.range_count(lo, hi), Some(w));
            want.push(w);
        }

        let mut best = f64::INFINITY;
        for _ in 0..5 {
            let t = std::time::Instant::now();
            let mut got = 0u64;
            for &(lo, hi) in &ranges {
                got += idx.range_count(lo, hi).unwrap();
            }
            assert_eq!(got, want.iter().sum::<u64>());
            best = best.min(t.elapsed().as_secs_f64());
        }

        let t = std::time::Instant::now();
        let mut naive_total = 0u64;
        for &(lo, hi) in &ranges {
            naive_total += bit_by_bit(&mega, lo, hi);
        }
        let slow = t.elapsed().as_secs_f64();
        assert_eq!(naive_total, want.iter().sum::<u64>());
        assert!(slow >= 20.0 * best, "naive={slow:.6}s indexed={best:.6}s");
        assert!(best > 0.0);
    }

    #[test]
    fn shared_across_threads() {
        // 一兆位：索引常驻须 <= 4 KB。
        let mega = build(1 << 14, 0x9E37_79B9_7F4A_7C15);
        let mi = BitIndex::new(&mega);
        assert_eq!(mi.bits(), 1 << 20);
        assert!(mi.index_bytes() <= 4096, "index_bytes={}", mi.index_bytes());
        assert!(mi.range_count(0, 1 << 20) == Some(mi.count()));
        let data = build(1 << 14, 0x0123_4567_89AB_CDEF);
        let idx = BitIndex::new(&data);
        let bits = idx.bits();
        let want: Vec<(u64, u64)> = (0..64)
            .map(|i| {
                let lo = (i * 16384) % (bits - 1000);
                (idx.rank(lo).unwrap(), idx.range_count(lo, lo + 1000).unwrap())
            })
            .collect();
        std::thread::scope(|s| {
            for _ in 0..8 {
                s.spawn(|| {
                    for i in 0..64u64 {
                        let lo = (i * 16384) % (bits - 1000);
                        assert_eq!(idx.rank(lo).unwrap(), want[i as usize].0);
                        assert_eq!(
                            idx.range_count(lo, lo + 1000).unwrap(),
                            want[i as usize].1
                        );
                    }
                });
            }
        });
    }
}
