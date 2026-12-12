fn main() {
    let bytes = [0u8; 16];
    let base = bytes.as_ptr();
    // an address that is odd, so not a multiple of 4
    let p = unsafe { base.add(1) } as *const u32;
    println!("address {:p}, multiple of 4? {}", p, (p as usize) % 4 == 0);
    let v = unsafe { p.read_unaligned() };
    println!("read_unaligned ok: {v}");
    let w = unsafe { *p };
    println!("plain read: {w}");
}
