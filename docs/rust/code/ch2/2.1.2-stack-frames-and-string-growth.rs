use std::hint::black_box;

#[inline(never)]
fn level3() { let x = black_box(3u64); println!("  level3 local at {:p}", &x); }
#[inline(never)]
fn level2() { let x = black_box(2u64); println!(" level2 local at {:p}", &x); level3(); println!(" level2 again   {:p}", &x); }
#[inline(never)]
fn level1() { let x = black_box(1u64); println!("level1 local at {:p}", &x); level2(); }

#[inline(never)]
fn frame() -> u64 { let buf = [black_box(7u8); 4096]; buf[black_box(100)] as u64 }

fn main() {
    level1();
    let mut s = String::new();
    println!("size_of String = {}", std::mem::size_of::<String>());
    let mut last = (s.as_ptr() as usize, s.capacity());
    println!("len={:>3} cap={:>3} ptr={:#x}", s.len(), s.capacity(), last.0);
    for i in 0..70 {
        s.push('x');
        let now = (s.as_ptr() as usize, s.capacity());
        if now != last {
            println!("len={:>3} cap={:>3} ptr={:#x}  (after push #{})", s.len(), s.capacity(), now.0, i+1);
            last = now;
        }
    }
    println!("{}", frame());
}
