fn main() {
    let p: *const u32;
    {
        let x: u32 = 7;
        p = &x;
    }
    let v = unsafe { *p };
    println!("{v}");
}
