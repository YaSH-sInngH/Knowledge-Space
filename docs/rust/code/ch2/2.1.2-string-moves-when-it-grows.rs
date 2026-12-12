fn main() {
    let mut s = String::from("host: a.example");
    let mut keep = Vec::new();
    let mut last = s.as_ptr() as usize;
    println!("len={:>3} cap={:>3} ptr={:#x}", s.len(), s.capacity(), last);
    for _ in 0..40 {
        keep.push(Box::new([0u8; 24])); // another allocation lands nearby
        s.push_str("ab");
        let now = s.as_ptr() as usize;
        if now != last {
            println!("len={:>3} cap={:>3} ptr={:#x}  moved", s.len(), s.capacity(), now);
            last = now;
        }
    }
    println!("{}", keep.len());
}
