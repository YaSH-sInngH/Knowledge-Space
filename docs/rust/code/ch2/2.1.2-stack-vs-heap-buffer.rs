use std::hint::black_box;

#[inline(never)]
fn on_stack() {
    let mut buf = [0u8; 16 * 1024 * 1024];
    buf[black_box(5)] = 1;
    println!("stack buffer ok, sum {}", black_box(&buf).iter().map(|&b| b as u64).sum::<u64>());
}

#[inline(never)]
fn on_heap() {
    let mut v = vec![0u8; 16 * 1024 * 1024];
    v[black_box(5)] = 1;
    println!("heap buffer ok, sum {}", v.iter().map(|&b| b as u64).sum::<u64>());
}

fn main() {
    if std::env::args().nth(1).unwrap() == "stack" { on_stack() } else { on_heap() }
}
