fn count_host(line: &str) -> usize {
    line.len()
}

fn main() {
    let a = count_hosts("host: a.example");
    let b = count_hosts("host: b.example");
    println!("{a} {b}");
}
