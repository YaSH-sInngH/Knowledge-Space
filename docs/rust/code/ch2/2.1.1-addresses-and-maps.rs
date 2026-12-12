use std::mem::size_of;

static GREETING: &str = "host: a.example";

fn main() {
    let n: u32 = 0x01020304;
    println!("n = {n:#010x}  bytes in memory = {:?}", n.to_ne_bytes());
    println!("size_of::<u32>() = {}", size_of::<u32>());

    let a: [u32; 4] = [10, 20, 30, 40];
    for i in 0..4 {
        println!("a[{i}] = {:>2} at {:p}", a[i], &a[i]);
    }
    let base = &a[0] as *const u32 as usize;
    let third = &a[2] as *const u32 as usize;
    println!("a[2] - a[0] = {} bytes", third - base);

    let p: &u32 = &a[1];
    println!("p holds {:p}, *p = {}", p, *p);
    println!("size_of::<&u32>() = {}", size_of::<&u32>());
    println!("size_of::<Option<&u32>>() = {}", size_of::<Option<&u32>>());
    println!("size_of::<usize>() = {}", size_of::<usize>());

    let local = 5u8;
    let boxed = Box::new(5u8);
    println!("local  {:p}", &local);
    println!("boxed  {:p}", &*boxed);
    println!("static {:p}", GREETING.as_ptr());
    println!("code   {:p}", main as fn());
    let maps = std::fs::read_to_string("/proc/self/maps").unwrap();
    let addrs = [&local as *const u8 as usize, &*boxed as *const u8 as usize,
                 GREETING.as_ptr() as usize, main as fn() as usize];
    for line in maps.lines() {
        let range = line.split_whitespace().next().unwrap();
        let (lo, hi) = range.split_once('-').unwrap();
        let (lo, hi) = (usize::from_str_radix(lo,16).unwrap(), usize::from_str_radix(hi,16).unwrap());
        if addrs.iter().any(|&a| a >= lo && a < hi) {
            println!("{line}");
        }
    }
}
