use std::process::ExitCode;

fn main() -> ExitCode {
    let mut status = 0u8;
    for path in std::env::args().skip(1) {
        let text = match std::fs::read_to_string(&path) {
            Ok(t) => t,
            Err(e) => {
                eprintln!("ingest-check: cannot read {path}: {e}");
                status = status.max(2);
                continue;
            }
        };
        let mut hosts = 0;
        for line in text.lines() {
            if let Some(host) = line.strip_prefix("host: ") {
                hosts += 1;
                println!("{path}: {host}");
            }
        }
        if hosts == 0 {
            eprintln!("ingest-check: {path}: no host header found");
            status = status.max(1);
        }
    }
    ExitCode::from(status)
}
