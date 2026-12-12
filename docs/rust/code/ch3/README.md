# Chapter 3 companion code

Small files behind the experiments in Chapter 3. Rust files were compiled with the toolchains named on each page (mostly stable 1.100.1), the Python files ran on CPython 3.12.3, and everything ran in a scratch `rustup` install so that the machine's own toolchain was untouched.

- `3.2-hello.rs`: the hello-world used for the linker experiments (`rustc hello.rs`, with `cc` hidden from the `PATH`, `-C linker=gcc`, and `-C linker=no-such-linker`).
- `3.5-clippy-sample-main.rs`: the program used for `cargo build` (silent) against `cargo clippy` (two warnings). Put it in `src/main.rs` of a `cargo new` project. The unformatted version used for `cargo fmt --check` is the same code with the spaces removed around `:`, `->`, `=` and `+=` and the `if` body on one line.
- `3.5-miri-dangling-pointer.rs` and `3.5-miri-misaligned-read.rs`: put each in `src/main.rs` of a `cargo new` project and run `cargo +nightly miri run` (needs `rustup component add miri rust-src --toolchain nightly`).
- `3.9-rust-toolchain.toml`: the pin used in section 3.9. Put it in a project folder and run `rustup install`.
- `3.10-msrv-Cargo.toml`: the manifest used for the dependency-resolution experiment in section 3.10 (edition 2021, `rust-version = "1.74"`; the experiments added `resolver = "3"` and `clap = "4"`).
- `3.11-lsp-initialize.py` and `3.11-lsp-definition-and-hover.py`: a minimal "editor" that starts `rust-analyzer` and speaks the Language Server Protocol to it. They expect the 3.5 clippy sample as a project folder named `comp` in the current directory, and `rust-analyzer` on the `PATH`.

The installation, uninstall and PATH experiments of sections 3.1 to 3.4 used only commands that are shown on the pages.
