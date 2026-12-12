use std::hint::black_box;
use std::time::Instant;

#[derive(Clone, Copy)]
struct Batch { data: [u8; 1_000_000] }

#[inline(never)]
fn first_by_value(b: Batch) -> u8 { b.data[black_box(0)] }

#[inline(never)]
fn first_by_ref(b: &Batch) -> u8 { b.data[black_box(0)] }

fn main() {
    let batch = Box::new(Batch { data: [7; 1_000_000] });
    println!("size_of Batch = {}, size_of &Batch = {}", std::mem::size_of::<Batch>(), std::mem::size_of::<&Batch>());
    let n = 20_000;
    for round in 1..=3 {
        let t = Instant::now();
        let mut s = 0u64;
        for _ in 0..n { s += first_by_value(**black_box(&batch)) as u64; }
        let by_val = t.elapsed().as_secs_f64() * 1e6 / n as f64;
        let t = Instant::now();
        for _ in 0..n { s += first_by_ref(black_box(&batch)) as u64; }
        let by_ref = t.elapsed().as_secs_f64() * 1e6 / n as f64;
        println!("round {round}: by value {by_val:.2} us/call | by reference {by_ref:.4} us/call ({s})");
    }
}
