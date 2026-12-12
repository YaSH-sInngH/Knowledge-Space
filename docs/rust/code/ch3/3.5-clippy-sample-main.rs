fn count_hosts(lines: &Vec<String>) -> usize {
    let mut n = 0;
    for l in lines {
        if l.starts_with("host: ") {
            n += 1;
        }
    }
    n
}

fn main() {
    let lines = vec!["host: a.example".to_string(), "body 1".to_string()];
    if lines.len() == 0 {
        println!("empty");
    }
    let first = lines.iter().nth(0);
    println!("{} {:?}", count_hosts(&lines), first);
}
