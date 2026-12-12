fn main() {
    let bytes = [0u8; 16];
    let p = unsafe { bytes.as_ptr().add(1) } as *const u32;
    let w = unsafe { *p };
    println!("{w}");
}
