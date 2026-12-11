
//! 对照：小位图上逐位扫描的结果、megabit 位图上的索引体积与查询倍数。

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

#[test]
fn matches_naive_on_small_bitmaps() {
    for words in 0..=40usize {
        let data = build(words, 0x1234_5678_9ABC_DEF1 ^ words as u64);
        let idx = BitIndex::new(&data);
        let bits = data.len() as u64 * 64;
        assert_eq!(idx.bits(), bits);
        let mut total = 0u64;
        for pos in 0..=bits {
            assert_eq!(idx.rank(pos), Some(total), "rank pos={}", pos);
            if pos < bits && bit_at(&data, pos) {
                total += 1;
            }
        }
        assert_eq!(idx.count(), total);
        for k in 0..total {
            let pos = idx.select(k).unwrap();
            assert_eq!(idx.rank(pos), Some(k));
            assert!(bit_at(&data, pos));
            if k > 0 {
                assert!(pos > idx.select(k - 1).unwrap());
            }
        }
        assert_eq!(idx.select(total), None);
        assert_eq!(idx.rank(bits + 1), None);
        assert_eq!(idx.range_count(bits, bits + 1), None);
    }
}

#[test]
fn range_counts_match_naive() {
    let data = build(97, 0xDEAD_BEEF_CAFE_1234);
    let idx = BitIndex::new(&data);
    let bits = data.len() as u64 * 64;
    let mut state = 7u64;
    for _ in 0..400 {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        let a = state % (bits + 1);
        let b = (state >> 17) % (bits + 1);
        let (lo, hi) = if a <= b { (a, b) } else { (b, a) };
        assert_eq!(idx.range_count(lo, hi), Some(naive_count(&data, lo, hi)));
        assert_eq!(idx.range_count(lo, hi), idx.rank(hi).map(|h| h - idx.rank(lo).unwrap()));
    }
    assert_eq!(idx.range_count(5, 3), None);
}

#[test]
fn index_stays_small_on_megabit_bitmap() {
    let data = build(1 << 14, 0x9E37_79B9_7F4A_7C15);
    let idx = BitIndex::new(&data);
    assert_eq!(idx.bits(), 1 << 20);
    assert!(idx.index_bytes() <= 4096, "index_bytes={}", idx.index_bytes());
    assert!(idx.index_bytes() > 0);
    assert_eq!(idx.rank(1 << 20), Some(idx.count()));
    assert_eq!(idx.select(idx.count()), None);
    assert_eq!(idx.range_count(0, 1 << 20), Some(idx.count()));
}

#[test]
fn queries_beat_bit_by_bit_scan() {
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
    let mut fast_total = 0u64;
    let t0 = Instant::now();
    for &(lo, hi) in &ranges {
        fast_total += idx.range_count(lo, hi).unwrap();
    }
    let fast = t0.elapsed().as_secs_f64();
    let mut slow_total = 0u64;
    let t1 = Instant::now();
    for &(lo, hi) in &ranges {
        slow_total += naive_count(&data, lo, hi);
    }
    let slow = t1.elapsed().as_secs_f64();
    assert_eq!(fast_total, slow_total);
    assert!(slow >= 20.0 * fast, "naive={:.6}s indexed={:.6}s", slow, fast);
}

#[test]
fn golden_pairs_hold() {
    let data = GOLDEN_WORDS.to_vec();
    let idx = BitIndex::new(&data);
    assert_eq!(idx.count() as usize, 174);
    for &(k, pos) in GOLDEN_SELECT.iter() {
        assert_eq!(idx.select(k), Some(pos));
    }
    for &(pos, rank) in GOLDEN_RANK.iter() {
        assert_eq!(idx.rank(pos), Some(rank));
    }
    for &(lo, hi, want) in GOLDEN_RANGE.iter() {
        assert_eq!(idx.range_count(lo, hi), Some(want));
    }
}

const GOLDEN_WORDS: [u64; 6] = [
    0x856D9C28A9741A02, 0x86AD14D4430C32B6,
    0xC366AE2C20764753, 0xCE6336EC93771F1D,
    0x1A79312058B39663, 0x3CA10C145535098F,
];

const GOLDEN_SELECT: [(u64, u64); 174] = [
    (0, 1), (1, 9), (2, 11), (3, 12), (4, 18), (5, 20),
    (6, 21), (7, 22), (8, 24), (9, 27), (10, 29), (11, 31),
    (12, 35), (13, 37), (14, 42), (15, 43), (16, 44), (17, 47),
    (18, 48), (19, 50), (20, 51), (21, 53), (22, 54), (23, 56),
    (24, 58), (25, 63), (26, 65), (27, 66), (28, 68), (29, 69),
    (30, 71), (31, 73), (32, 76), (33, 77), (34, 82), (35, 83),
    (36, 88), (37, 89), (38, 94), (39, 98), (40, 100), (41, 102),
    (42, 103), (43, 106), (44, 108), (45, 112), (46, 114), (47, 115),
    (48, 117), (49, 119), (50, 121), (51, 122), (52, 127), (53, 128),
    (54, 129), (55, 132), (56, 134), (57, 136), (58, 137), (59, 138),
    (60, 142), (61, 145), (62, 146), (63, 148), (64, 149), (65, 150),
    (66, 157), (67, 162), (68, 163), (69, 165), (70, 169), (71, 170),
    (72, 171), (73, 173), (74, 175), (75, 177), (76, 178), (77, 181),
    (78, 182), (79, 184), (80, 185), (81, 190), (82, 191), (83, 192),
    (84, 194), (85, 195), (86, 196), (87, 200), (88, 201), (89, 202),
    (90, 203), (91, 204), (92, 208), (93, 209), (94, 210), (95, 212),
    (96, 213), (97, 214), (98, 216), (99, 217), (100, 220), (101, 223),
    (102, 226), (103, 227), (104, 229), (105, 230), (106, 231), (107, 233),
    (108, 234), (109, 236), (110, 237), (111, 240), (112, 241), (113, 245),
    (114, 246), (115, 249), (116, 250), (117, 251), (118, 254), (119, 255),
    (120, 256), (121, 257), (122, 261), (123, 262), (124, 265), (125, 266),
    (126, 268), (127, 271), (128, 272), (129, 273), (130, 276), (131, 277),
    (132, 279), (133, 283), (134, 284), (135, 286), (136, 293), (137, 296),
    (138, 300), (139, 301), (140, 304), (141, 307), (142, 308), (143, 309),
    (144, 310), (145, 313), (146, 315), (147, 316), (148, 320), (149, 321),
    (150, 322), (151, 323), (152, 327), (153, 328), (154, 331), (155, 336),
    (156, 338), (157, 340), (158, 341), (159, 344), (160, 346), (161, 348),
    (162, 350), (163, 354), (164, 356), (165, 362), (166, 363), (167, 368),
    (168, 373), (169, 375), (170, 378), (171, 379), (172, 380), (173, 381),
];

const GOLDEN_RANK: [(u64, u64); 10] = [
    (0, 0), (1, 0), (63, 25), (64, 26), (65, 26),
    (127, 52), (128, 53), (173, 73), (174, 74), (384, 174),
];

const GOLDEN_RANGE: [(u64, u64, u64); 8] = [
    (0, 7, 1), (5, 100, 39), (63, 65, 1), (100, 190, 41),
    (191, 192, 1), (0, 192, 83), (128, 192, 30), (7, 7, 0),
];
