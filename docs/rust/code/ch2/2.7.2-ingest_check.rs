use std::io::Read;
use std::process::ExitCode;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().collect();

    let mut text = String::new();
    match args.get(1) {
        Some(path) => match std::fs::read_to_string(path) {
            Ok(contents) => text = contents,
            Err(e) => {
                eprintln!("ingest-check: cannot read {path}: {e}");
                return ExitCode::from(2);
            }
        },
        None => {
            std::io::stdin().read_to_string(&mut text).unwrap();
        }
    }

    let mut hosts = 0;
    for line in text.lines() {
        if let Some(host) = line.strip_prefix("host: ") {
            hosts += 1;
            println!("{host}");
        }
    }

    if hosts == 0 {
        eprintln!("ingest-check: no host header found");
        return ExitCode::from(1);
    }
    ExitCode::SUCCESS
}
