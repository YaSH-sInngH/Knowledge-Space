# Chapter 2 companion code

These are the programs behind the measurements and outputs in Chapter 2, copied from the scratch directory where they were run. The file names begin with the section that uses them. They are small and meant to be read next to the page.

How they were run: Rust files with `rustc --edition 2024 -O file.rs` (a few experiments, such as `2.1.3-misaligned-read.rs`, are described on their pages as debug builds, built without `-O`), Python files with CPython 3.12.3, C files with `gcc` 13.3.0, all on one x86-64 Linux machine. Output and timings on your machine will differ, and addresses differ on every run.

Notes for the experiments that need more than one command:

- **2.4.2 and 2.4.3 (threads and `asyncio`).** Start the server in one terminal, `python3 2.4.2-slow-backend-server.py 18770 4.0` (port, then the seconds to wait before replying), and run the client in another, `python3 2.4.2-threads-vs-asyncio-client.py threads 1000` or `... asyncio 1000`. The 4-second delay keeps every request waiting while the last thread starts. The client's port is set at the top of the file. The earlier 0.2-second runs used the same server with a delay of `0.2`.
- **2.4.2 thread pool.** `2.4.2-thread-pool-timing.py` starts its own copy of a server through a file named `srv.py`, which is included here as `srv.py` (it waits a fixed 0.2 seconds).
- **2.5.2 linking.** `gcc -c 2.5.2-main.c 2.5.2-greet.c`, then `nm`, `objdump -dr`, `ar rcs libgreet.a greet.o`, `gcc -shared -fPIC`, and `ldd`, as shown on the page. Rename the C files to `main.c` and `greet.c` first if you want the exact commands on the page to work.
- **2.6 targets.** Needs `rustup target add` for each target on a toolchain you can modify. The pages used a scratch toolchain so that the machine's own toolchain stayed untouched.
- **2.7 command-line tool.** Build `2.7.2-ingest_check.rs`, then use a folder `batches/` with the small files described on the pages (`one.txt` holding `host: a.example` and `body 1`, `two.txt` holding `host: b.example`, an empty file named `my batch.txt`, and `bad.txt` holding `body only`).
- **2.8 Git and Cargo.** No code files: the commands are on the pages. The Cargo experiment used `cargo new --lib ingest-core`, a `host_of` function that returns `line.strip_prefix("host: ")`, a commit, and `cargo new app` with `ingest-core = { git = "file:///path/to/ingest-core" }`.
