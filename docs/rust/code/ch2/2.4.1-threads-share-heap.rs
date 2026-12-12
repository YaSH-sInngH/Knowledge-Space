use std::sync::Arc;
use std::time::Instant;

fn burn() -> u64 {
    let mut x = 0u64;
    for i in 0..400_000_000u64 { x = x.wrapping_add(std::hint::black_box(i) & 3); }
    x
}

fn main() {
    let shared = Arc::new(vec![10u8, 20, 30]);
    let main_local = 0u8;
    println!("main    local {:p}  shared heap {:p}", &main_local, shared.as_ptr());
    let hs: Vec<_> = (0..2).map(|i| {
        let s = Arc::clone(&shared);
        std::thread::spawn(move || {
            let local = i as u8;
            format!("thread{i} local {:p}  shared heap {:p}", &local, s.as_ptr())
        })
    }).collect();
    for h in hs { println!("{}", h.join().unwrap()); }

    let t = Instant::now(); for _ in 0..4 { std::hint::black_box(burn()); }
    println!("4 jobs one after another: {:.2}s", t.elapsed().as_secs_f64());
    let t = Instant::now();
    let hs: Vec<_> = (0..4).map(|_| std::thread::spawn(|| std::hint::black_box(burn()))).collect();
    for h in hs { h.join().unwrap(); }
    println!("4 jobs on 4 threads:      {:.2}s", t.elapsed().as_secs_f64());
}
