fn main() {
    println!("cwd = {}", std::env::current_dir().unwrap().display());
    for (i, a) in std::env::args().enumerate() {
        println!("arg[{i}] = {a:?}");
    }
    match std::env::var("INGEST_BACKEND") {
        Ok(v) => println!("INGEST_BACKEND = {v}"),
        Err(e) => println!("INGEST_BACKEND: {e:?}"),
    }
}
