fn main() {
    for s in ["Zoe", "Zoë", "山田", "👍"] {
        println!("{s:6} len()={} chars={} bytes={:02x?}", s.len(), s.chars().count(), s.as_bytes());
    }
    let s = "Zoë";
    for (i, c) in s.char_indices() {
        println!("  index {i}: {c:?} = U+{:04X} takes {} byte(s)", c as u32, c.len_utf8());
    }
    println!("size_of char = {}", std::mem::size_of::<char>());
    println!("char::from_u32(0xD800) = {:?}, char::from_u32(0x1F44D) = {:?}", char::from_u32(0xD800), char::from_u32(0x1F44D));
    println!("is_char_boundary: {:?}", (0..=4).map(|i| s.is_char_boundary(i)).collect::<Vec<_>>());
    println!("&s[0..2] = {:?}", &s[0..2]);
    println!("{:?}", std::str::from_utf8(&[0x5a, 0x6f, 0xeb]));
    println!("{:?}", String::from_utf8(vec![0x5a, 0x6f, 0xeb]));
    println!("{}", String::from_utf8_lossy(&[0x5a, 0x6f, 0xeb]));
    println!("{:?}", std::str::from_utf8(&[0xc3, 0xab]));
    println!("{:?}", s.get(0..3));
    let up = "straße".to_uppercase();
    println!("{up} {}", up.len());
    let e1 = "\u{e9}"; let e2 = "e\u{301}";
    println!("{} {} {} {} eq={}", e1, e2, e1.chars().count(), e2.chars().count(), e1 == e2);
    println!("{:02x?} {:02x?}", e1.as_bytes(), e2.as_bytes());
    let mut u16s: Vec<u8> = vec![];
    for u in "Zoë👍".encode_utf16() { u16s.extend_from_slice(&u.to_le_bytes()); }
    println!("utf16-le {:02x?}", u16s);
}
