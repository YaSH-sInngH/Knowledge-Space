# 3.5 Components: `rustc`, `cargo`, `rustfmt`, `clippy`, `rust-analyzer`, `rust-src`, Miri

The ingest team wants four automatic checks before any change merges. The code must be formatted the same way for everyone, so that diffs show only real changes. A linter should flag common mistakes that compile but are probably wrong. The editor should understand Rust well enough to offer completions and jump to definitions. And, for the few places where the code uses `unsafe`, something should check that the program does not commit the undefined behavior of [section 1.1](QA-1.1-the-three-goals-safety-speed-concurrency.md) and [section 2.1.3](QA-2.1.3-alignment-and-padding.md). Each of these is a separate program, and `rustup` ships each one as a **component** of a toolchain.

[Section 3.1](QA-3.1-rustup-the-installer-and-toolchain-manager.md) already met one case: the `rustfmt` proxy that existed while the component was missing. This section lists the components, shows how to add them, and runs each of the four checks above on a small program. The experiments used the scratch install of `rustup` 1.29.3 on Ubuntu 24.04, with stable 1.100.1 and a nightly dated 2026-12-11.

## 3.5.1 What a component is

The rustup book defines it plainly: "Each toolchain has several 'components', some of which are required (like `rustc`) and some that are optional (like `clippy`)." Its overview lists the ones this roadmap uses:

| Component | What it is | In the minimal profile? |
|---|---|---|
| `rustc` | The compiler, and `rustdoc` | yes |
| `cargo` | The package manager and build tool | yes |
| `rust-std` | The standard library, one per target (section 2.6) | yes, for the host |
| `rustfmt` | An automatic code formatter | no |
| `clippy` | A lint tool: "extra checks for common mistakes and stylistic choices" | no |
| `rust-analyzer` | A language server for editors and IDEs | no |
| `rust-src` | A local copy of the standard library's source code | no |
| `rust-docs` | A local copy of the documentation (section 3.6) | no |
| `miri` | "An experimental Rust interpreter, which can be used for checking for undefined-behavior" | no |
| `llvm-tools` | A collection of LLVM tools; the book says it "has not been stabilized and may change" | no |

The last column comes from the profile page in section 3.1.4 and from my own installs: the minimal profile gave me `rustc`, `rust-std` and `cargo` and nothing else. The set of components also varies by channel. I asked `rustup` for the components available for each toolchain, and `miri` appeared in the nightly list but not in the stable list on the day I checked. The rustup book says the same in general terms, "not all components are available for all toolchains," and points to a status page for nightlies.

## 3.5.2 Adding them

There are two ways. To add components to a toolchain that is already installed, use `rustup component add`. To add them when installing, use `--component`. I added three to stable in one command:

```text
$ rustup component add clippy rust-src rust-analyzer
info: downloading 3 components
```

It took about 12 seconds on my connection. `rustup component list` shows what is available and what is installed, with `(installed)` next to the latter. On stable 1.100.1 it printed 162 lines, and most are `rust-std` entries, one per target, which is the list behind the cross-compilation of section 2.6. The default profile, which is what a normal install uses, already includes `rustfmt`, `clippy` and `rust-docs`, so on a developer laptop you usually need to add only `rust-analyzer`, `rust-src` and, for nightly work, `miri`.

## 3.5.3 `rustfmt`: one format for everyone

To see the formatter work, I wrote a small function with irregular spacing and ran `cargo fmt --check`, which reports differences without changing any file:

```text
$ cargo fmt --check
Diff in .../src/main.rs:1:
-fn count_hosts(lines:&Vec<String>)->usize{
-    let mut n=0;
-    for l in lines { if l.starts_with("host: ") {n+=1;} }
+fn count_hosts(lines: &Vec<String>) -> usize {
+    let mut n = 0;
+    for l in lines {
+        if l.starts_with("host: ") {
+            n += 1;
+        }
+    }
     n
 }
```

Lines starting with `-` are what the file has and `+` is what the formatter wants. (In a terminal the two kinds are colored red and green; I removed the color codes.) The command exited with status 1, which matches the `rustfmt --help` text for check mode: it "exits with 0 if input is formatted correctly" and "exits with 1 and prints a diff if formatting is required". After `cargo fmt` rewrote the file, `cargo fmt --check` printed nothing and exited 0. That exit code is the useful part, because section 2.7 showed that a CI step is green or red by exit status: a job that runs `cargo fmt --check` fails whenever someone commits unformatted code, and `cargo fmt` is what the developer runs to fix it.

## 3.5.4 `clippy`: code that compiles and is probably wrong

`rustc` accepts a program that is legal. Clippy asks whether it is good. I wrote a version of the function that is legal, built it, and the build was silent:

```text
$ cargo build
   Compiling comp v0.1.0 (...)
    Finished `dev` profile [unoptimized + debuginfo] target(s) in 0.19s
```

Then `cargo clippy` on the same code (abridged: I removed the lines that link to each lint's documentation):

```text
warning: length comparison to zero
  --> src/main.rs:13:8
   |
13 |     if lines.len() == 0 {
   |        ^^^^^^^^^^^^^^^^ help: using `is_empty` is clearer and more explicit: `lines.is_empty()`
   |
   = note: `#[warn(clippy::len_zero)]` on by default

warning: called `.iter().nth()` on a `Vec`
  --> src/main.rs:16:17
   |
16 |     let first = lines.iter().nth(0);
   |                 ^^^^^^^^^^^^^^^^^^^
   = note: `#[warn(clippy::iter_nth)]` on by default
help: `get` is equivalent but more concise
   |
16 -     let first = lines.iter().nth(0);
16 +     let first = lines.get(0);
```

These two warnings are style and clarity findings, not bugs, and each names its lint, such as `clippy::len_zero`, which is how you silence or tighten one. Chapter 6.5 covers lint levels and groups, and Chapter 31 covers Clippy in depth. Not every plausible suspicion triggers a warning: I had also written the function with a `&Vec<String>` parameter, which Clippy sometimes suggests replacing with a slice, and on this version it said nothing about it. A linter reports what its rules cover and is not a proof that the code is clean.

## 3.5.5 `rust-analyzer` and `rust-src`: what the editor needs

`rust-analyzer` is the program an editor talks to. The rustup book describes it as "a language server that provides support for editors and IDEs". It is installed as a command, and after adding the component it printed its version, `rust-analyzer 1.100.1 (20ddd01 2026-11-25)`, the same release as the compiler. Section 3.11 returns to editors.

`rust-src` is what it reads. After adding it, the standard library's source appeared under the toolchain, in `lib/rustlib/src`, with `library` and `src` folders, taking 83 MB. The book says what uses it: "some tools, such as `rust-analyzer`, to provide auto-completion for functions within the standard library; Miri ...; and Cargo's experimental `build-std` feature, which allows you to rebuild the standard library locally." Without it, an editor can show you the signature of `Vec::push` but cannot open its source.

## 3.5.6 Miri: running `unsafe` code on an interpreter that checks it

The last check is the one that connects back to earlier chapters. Miri interprets a program one MIR step at a time and checks each memory operation against Rust's rules. Here is the dangling pointer of section 1.1 written as a program: a pointer to a variable that has gone out of scope, then a read through it.

```rust
fn main() {
    let p: *const u32;
    {
        let x: u32 = 7;
        p = &x;
    }
    let v = unsafe { *p };
    println!("{v}");
}
```

(The `unsafe` block marks code the compiler does not check; Chapter 59 covers it.) Compiled and run normally, it printed `7`. The program has undefined behavior, as section 1.1 said, and the nastiest outcome is that it appears to work. Under Miri, on the nightly toolchain, it stopped:

```text
$ cargo +nightly miri run
error: Undefined Behavior: memory access failed: alloc212 has been freed,
       so this pointer is dangling
 --> src/main.rs:7:22
  |
7 |     let v = unsafe { *p };
  |                      ^^ Undefined Behavior occurred here
help: alloc212 was allocated here:
4 |         let x: u32 = 7;
help: alloc212 was deallocated here:
6 |     }
```

Read it the way section 2.9 taught. The header names the rule that was broken. The labels give the whole story in order: the allocation was made at line 4, released at the closing brace on line 6, and read through a dangling pointer on line 7. (I have shortened the output slightly; it also contains links to the Reference and a note about backtraces.) The first run took about 25 seconds, because Miri first builds its own copy of the standard library, which needs `rust-src`, and printed `Preparing a sysroot for Miri` before it ran.

Miri also catches the alignment problem from section 2.1.3. I wrote the misaligned `u32` read, `*p` on an address one byte past a 16-byte array. A plain debug build panicked with `misaligned pointer dereference: address must be a multiple of 0x4`, and Miri reported `Undefined Behavior: accessing memory based on pointer with alignment 1, but alignment 4 is required`. A release build of that program, as section 2.1.3 showed, ran silently. Miri is what finds the bug in every build mode. Its limit is that it checks only the paths the program actually takes on the input you give it, and it is documented as experimental, so it supplements tests and review instead of replacing them. Chapter 59.8 returns to it.

## 3.5.7 Try it yourself

1. Install `clippy` and `rustfmt` on a minimal toolchain, then run `cargo fmt --check` and `cargo clippy` on a program of your own. What exit status does `cargo fmt --check` give on unformatted code, and why does it matter?
2. Run `rustup component list --toolchain stable` and `--toolchain nightly` and search for `miri`. What do you find, and what does it mean for a CI job that wants to run Miri?
3. Why did Miri need `rust-src`, and when did it ask for it?
4. In the dangling-pointer program, the normal build printed `7`. A teammate says "it works, so it's fine." What is your reply, using what Miri printed?

**Solutions.**

1. `cargo fmt --check` exits with status 1 when it finds differences and 0 when there are none, as I saw before and after running `cargo fmt`. CI treats a non-zero exit as failure, so the command makes unformatted code fail the build without changing any file.
2. On the day I ran it, `miri` appeared in the nightly list and not in the stable list. A CI job that runs Miri therefore installs a nightly toolchain with the `miri` component, not stable. Because nightly can lack components on a given day (section 3.3.4), the job should use the rustup book's `--allow-downgrade` form.
3. Miri builds a standard library for itself, which needs the library's source, and that source is the `rust-src` component. The first `cargo miri run` printed `Preparing a sysroot for Miri` and took about 25 seconds.
4. The program has undefined behavior: Miri reported that the memory had been freed, so the pointer was dangling. "Works" means that today, on this machine, the freed stack slot still held `7`. Undefined behavior allows that outcome, and it allows a different one tomorrow, which is the lesson of sections 1.1 and 2.1.3.

## Closing thought

A bare `rustc` and `cargo` are enough to build a program, and the rest of the toolchain is a set of separate checkers: one for layout, one for habits, one for the editor, and one that runs your unsafe code under a microscope. Each is a component you add when you need its answer.

Next, the documentation that arrives with the toolchain and works offline.

## Sources

- [The rustup book, Components](https://rust-lang.github.io/rustup/concepts/components.html): the definition of a component, the overview of each component, availability, and `rustup component add` and `list`.
- [The rustup book, Profiles](https://rust-lang.github.io/rustup/concepts/profiles.html): which components each profile includes.
- [The rustup book, Proxies](https://rust-lang.github.io/rustup/concepts/proxies.html): `rust-analyzer`, `cargo-clippy` and `cargo-miri` as proxies.
- [rustfmt](https://github.com/rust-lang/rustfmt) and the [Clippy lint list](https://rust-lang.github.io/rust-clippy/rust-1.100.0/index.html): the formatter and the lints named in the output (`len_zero`, `iter_nth`).
- [The Reference, Behavior considered undefined](https://doc.rust-lang.org/reference/behavior-considered-undefined.html): the rules Miri checks, linked from its own error messages.

All outputs came from `rustup` 1.29.3, stable `rustc` 1.100.1 and nightly 1.102.0-nightly (2026-12-11) on Ubuntu 24.04, in a scratch install. Component availability changes with each release and each nightly, so the `miri` finding is a statement about that day. Lint names and wording can differ in other Clippy versions. Miri's output is shortened as noted, and `rustfmt`'s diff is shown without terminal colors. Lines of tool output are at their original width. The team's four checks are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
