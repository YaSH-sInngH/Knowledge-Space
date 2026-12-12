fn drop_b(cfg: &mut Vec<String>) {
    cfg.retain(|h| h != "b.example");
}
fn main() {
    let backends = vec!["a.example".to_string(), "b.example".to_string(), "c.example".to_string()];

    let mut private = backends.clone();
    drop_b(&mut private);
    println!("private: {private:?}");
    println!("backends: {backends:?}");

    let mut shared = backends;
    drop_b(&mut shared);
    println!("shared after in-place edit: {shared:?}");
}
