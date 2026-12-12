fn truncate_utf8(s: &str, max_bytes: usize) -> &str {
    if s.len() <= max_bytes {
        return s;
    }
    let mut end = max_bytes;
    while !s.is_char_boundary(end) {
        end -= 1;
    }
    &s[..end]
}

fn main() {
    let cases = [("Zoë", 16, "Zoë"), ("山田太郎", 10, "山田太"), ("山田太郎", 9, "山田太"),
                 ("👍👍👍", 5, "👍"), ("host", 2, "ho"), ("山", 2, ""), ("", 0, "")];
    for (s, max, want) in cases {
        assert_eq!(truncate_utf8(s, max), want, "{s:?} max {max}");
    }
    println!("all {} cases pass", cases.len());

    let name = "山田太郎".repeat(4);
    println!("name: {} chars, {} bytes", name.chars().count(), name.len());
    let cut = &name.as_bytes()[..10];
    println!("{:?}", String::from_utf8(cut.to_vec()).map_err(|e| e.utf8_error()));

    let v = vec![0x5au8, 0x6f];
    let p = v.as_ptr();
    let s = String::from_utf8(v).unwrap();
    println!("from_utf8 kept the heap block: {}", s.as_ptr() == p);
    println!("as_bytes is a view: {}", s.as_ptr() == s.as_bytes().as_ptr());
    for s in ["caf\u{e9}", "cafe\u{301}"] {
        println!("{s} len={} chars={}", s.len(), s.chars().count());
    }
}
