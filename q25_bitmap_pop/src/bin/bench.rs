
//! 指标打印：索引常驻字节、查询耗时与相对逐位扫描的倍数。

use q25_bitmap_pop::BitIndex;
use std::time::Instant;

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

#[inline(never)]
fn bit_at(words: &[u64], pos: u64) -> bool {
    (words[(pos >> 6) as usize] >> (pos & 63)) & 1 == 1
}

fn naive_count(words: &[u64], lo: u64, hi: u64) -> u64 {
    let mut c = 0u64;
    let mut i = lo;
    while i < hi {
        if bit_at(words, i) {
            c += 1;
        }
        i += 1;
    }
    c
}

fn main() {
    let data = build(1 << 14, 0x0123_4567_89AB_CDEF);
    let idx = BitIndex::new(&data);
    let bits = 1u64 << 20;
    let mut ranges = Vec::new();
    let mut state = 99u64;
    for _ in 0..192 {
        state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
        let lo = (state >> 8) % (bits - 65536);
        ranges.push((lo, lo + 65536));
    }

    let t0 = Instant::now();
    let mut fast_total = 0u64;
    for &(lo, hi) in &ranges {
        fast_total += idx.range_count(lo, hi).unwrap();
    }
    let fast = t0.elapsed().as_secs_f64();

    let t1 = Instant::now();
    let mut slow_total = 0u64;
    for &(lo, hi) in &ranges {
        slow_total += naive_count(&data, lo, hi);
    }
    let slow = t1.elapsed().as_secs_f64();

    let t2 = Instant::now();
    let mut rank_total = 0u64;
    for i in 0..4096u64 {
        rank_total += idx.rank((i * 257) % bits).unwrap();
    }
    let rank = t2.elapsed().as_secs_f64();

    println!(
        "bits={} index_bytes={} count={} checksum={} indexed_us={:.1} naive_us={:.1} speedup={:.1} rank_us={:.1}",
        idx.bits(),
        idx.index_bytes(),
        idx.count(),
        fast_total + slow_total + rank_total,
        fast * 1e6,
        slow * 1e6,
        slow / fast,
        rank * 1e6
    );
}
