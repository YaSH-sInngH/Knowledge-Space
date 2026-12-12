use std::hint::black_box;
use std::time::Instant;

fn main() {
    let n = 5_000_000u32;
    let inline: Vec<u32> = (0..n).collect();
    let mut boxed: Vec<Box<u32>> = (0..n).map(Box::new).collect();
    // shuffle the order of the pointers so the boxes are not visited in allocation order
    let mut x = 12345u64;
    for i in (1..boxed.len()).rev() {
        x = x.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        boxed.swap(i, (x >> 33) as usize % (i + 1));
    }
    let ordered: Vec<Box<u32>> = (0..n).map(Box::new).collect();
    for round in 1..=3 {
        let t = Instant::now();
        let a: u64 = black_box(&inline).iter().map(|&v| v as u64).sum();
        let t1 = t.elapsed().as_secs_f64() * 1e3;
        let t = Instant::now();
        let b: u64 = black_box(&ordered).iter().map(|v| **v as u64).sum();
        let t2 = t.elapsed().as_secs_f64() * 1e3;
        let t = Instant::now();
        let c: u64 = black_box(&boxed).iter().map(|v| **v as u64).sum();
        let t3 = t.elapsed().as_secs_f64() * 1e3;
        println!("round {round}: Vec<u32> {t1:.1} ms | Vec<Box<u32>> in order {t2:.1} ms | shuffled {t3:.1} ms  ({a} {b} {c})");
    }
}
