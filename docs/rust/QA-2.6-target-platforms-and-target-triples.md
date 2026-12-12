# 2.6 Target Platforms and Target Triples

The ingest team's laptops are a mix: some developers have Apple silicon Macs, some have Linux machines with Intel-compatible processors. Continuous integration runs on Linux with an Intel-compatible processor. Production is moving to cheaper ARM-based cloud instances. One engineer builds the Rust service on a Mac, copies the executable to a production host, and gets a terse refusal from the shell: `cannot execute binary file: Exec format error`. The code is correct. The file simply was not built for the machine it was copied to.

Section 2.5 explained that a compiler produces machine code and that linking joins the pieces. This page asks the question that comes next: machine code for which machine? The answer is a **target**, the combination of processor and operating system that an executable is built for, and Rust names targets with a short string called a **target triple**. We will read triples, compile one function for several of them, and run into what cross-compiling needs. The outputs below came from `rustc` 1.100.1 (edition 2024), installed in a scratch location with the extra targets so that the machine's own 1.99.1 toolchain was left untouched, on an x86-64 Linux host.

## 2.6.1 One function, three machines

Take the same `add3` function from [section 2.5.1](QA-2.5.1-interpreting-and-compiling.md) and ask `rustc` for its assembly on three different targets, selected with `--target`:

```text
x86_64-unknown-linux-gnu        aarch64-unknown-linux-gnu
  leal  3(%rdi), %eax             add   w0, w0, #3
  retq                            ret

wasm32-unknown-unknown
  local.get  0
  i32.const  3
  i32.add
  end_function
```

The source is identical, and the output is three different instruction sets. The first is the x86-64 processor family used so far. The second is AArch64, the 64-bit ARM family: it names its registers `w0` and adds with `add`. The third is WebAssembly, a portable instruction set that is run by a WebAssembly host, and its instructions here work on a stack of values instead of named registers. A processor of one family cannot execute the bytes of another. That is the answer to the "Exec format error": the Mac's AArch64 executable has the wrong instructions for an x86-64 server, or the other way round.

The processor family is only half of a target. The executable also has to agree with the operating system about how it is packaged and how it asks for services. On Linux an executable is an ELF file, as the `file` command reports for the programs in section 2.5, and other operating systems use other file formats; each system also has its own way of making a system call (asking the kernel to do something, such as write to a socket), and its own C library. The same processor under two operating systems is therefore two different targets.

## 2.6.2 Reading a triple

A target triple packs these choices into a string. The Rust Reference describes the pieces through the configuration values that code can test. For the machine I used, `rustc --print cfg` printed:

```text
target_arch="x86_64"
target_vendor="unknown"
target_os="linux"
target_env="gnu"
```

Joined with hyphens, that is `x86_64-unknown-linux-gnu`: **architecture**, **vendor**, **operating system**, and **environment**, which the Reference describes as "information about the ABI or libc used". The Reference says `target_os` is "similar to the second and third element of the platform's target triple" and that `target_env` is similar to the fourth. The name "triple" is historical, since many have four parts and some have three. I printed the configuration for several targets and read their names back:

| Triple | `target_arch` | `target_vendor` | `target_os` | `target_env` |
|---|---|---|---|---|
| `x86_64-unknown-linux-gnu` | `x86_64` | `unknown` | `linux` | `gnu` |
| `x86_64-unknown-linux-musl` | `x86_64` | `unknown` | `linux` | `musl` |
| `aarch64-unknown-linux-gnu` | `aarch64` | `unknown` | `linux` | `gnu` |
| `aarch64-apple-darwin` | `aarch64` | `apple` | `macos` | (empty) |
| `x86_64-pc-windows-msvc` | `x86_64` | `pc` | `windows` | `msvc` |
| `wasm32-unknown-unknown` | `wasm32` | `unknown` | `unknown` | (empty) |

Three patterns appear. A vendor of `unknown` means nobody in particular, so there are many Linux targets with no vendor to name. The macOS triple has three parts because its environment is empty, and the operating-system field of the triple reads `darwin` while the `cfg` value is `macos`: the two do not always use the same word. The Reference notes the empty case: for historical reasons `target_env` is only non-empty "when actually needed for disambiguation", as with `gnu` against `musl`, two different C libraries on the same processor and OS. The Reference's example says the value is empty "on many GNU platforms", yet `rustc --print cfg` on this toolchain printed `target_env="gnu"` for the GNU Linux target, so for that target the documentation's example and the compiler's output disagree, and the compiler's output is what a program sees. That difference is exactly the static-or-dynamic C runtime choice of [section 2.5.2](QA-2.5.2-linking-static-and-dynamic.md).

You can ask your own toolchain which target it runs on. `rustc -vV` prints, among other lines, `host: x86_64-unknown-linux-gnu`, and `rustc --print target-list` lists every target the compiler knows how to build for. On 1.100.1 that list had 332 entries.

## 2.6.3 Cross-compiling, and what it needs

Building for a different target than the one you are running on is **cross-compiling**. The rustc book says the compiler does it by default: "`rustc` is a cross-compiler by default. This means that you can use any compiler to build for any architecture." Two things stand between the claim and a working executable, and both showed up in my experiments.

The first is the target's standard library. The standard library has to exist compiled for the target, and `rustup` installs it with `rustup target add`. I added four targets to the scratch toolchain. Without it, `rustc` stops. I tried a target I had not installed, `riscv64gc-unknown-linux-gnu`, and got `error[E0463]: can't find crate for `std``, with the note that the target "may not be installed" and the help "consider downloading the target with `rustup target add riscv64gc-unknown-linux-gnu`".

The second is a linker for the target. Compiling a program is something `rustc` can do for any target on its own, which is why the assembly above came without extra setup. Producing a final executable means linking, and the linker on the host knows only the host's format. I tried to build the whole program for AArch64 Linux from my x86-64 host:

```text
error: linking with `cc` failed: exit status: 1
  = note: ... (long linker command trimmed) ...
  = note: rust-lld: error: --fix-cortex-a53-843419 is only supported on AArch64
          collect2: error: ld returned 1 exit status
```

The host's `cc`, the C compiler used as the linker driver, was handed AArch64 object files and a linker option it could not honor. The fix is to supply a linker built for the target, typically a cross-compiling GCC for AArch64, or to build inside the target's own system. `which aarch64-linux-gnu-gcc` printed nothing on this machine, so I did not take that route.

Some targets come with what they need. The `x86_64-unknown-linux-musl` target uses the musl C library, and the Rust Reference's list of targets with a static C runtime by default includes it (section 2.5.2). It built with the plain host linker, and the result was:

```text
$ file hello_musl
hello_musl: ELF 64-bit LSB pie executable, x86-64,
  ... static-pie linked ...
$ ldd hello_musl
        statically linked
$ ./hello_musl
host: a.example
```

That is a Linux executable with no shared-library requirements, which would have avoided the missing-library failure from the last section. It ran here, since the machine is Linux on x86-64. The `-musl` suffix changes the C library and the default linking, and leaves the architecture and operating system alone.

WebAssembly built too: `rustc --target wasm32-unknown-unknown --crate-type=cdylib` produced a file that `file` identified as `WebAssembly (wasm) binary module version 0x1 (MVP)`. I did not run it, since running it needs a WebAssembly host.

## 2.6.4 A target also changes facts you already know

Section 2.1 stated several measurements as facts: a pointer is 8 bytes, a `u64` has an alignment of 8, and the byte order is little-endian. Each of these is a property of the target, not of the language. `rustc --print cfg` for `i686-unknown-linux-gnu`, the 32-bit Intel-compatible target, printed `target_pointer_width="32"`, and for `wasm32-unknown-unknown` also `"32"`. The Reference had warned in section 2.1.3 that "on many 32-bit platforms, `i64`, `u64`, and `f64` are only aligned to 4 bytes, not 8", and I tested that without running anything, by asking the compiler to check the claim as it compiles:

```rust
const _: () = assert!(core::mem::align_of::<u64>() == 4);
const _: () = assert!(core::mem::size_of::<usize>() == 4);
```

A `const` item is evaluated while compiling, so a failed `assert!` is a compile error. Compiled with `--target i686-unknown-linux-gnu`, the file built without complaint: on that target `u64` has alignment 4 and a pointer-sized integer has 4 bytes. Compiled for the host, the same file failed:

```text
error[E0080]: evaluation panicked: assertion failed:
              core::mem::align_of::<u64>() == 4
```

So the 24-byte `RouteC` of section 2.1.3 is not 24 bytes everywhere. Code that cares can ask what it is being built for. The Reference defines configuration options, including `target_arch`, `target_os`, `target_pointer_width` and `target_endian`, which can be tested with `cfg!(...)` or the `#[cfg(...)]` attribute. At run time, `std::env::consts` reports the same facts of the build. I ran a small program natively:

```text
ARCH=x86_64 OS=linux FAMILY=unix
pointer width = 64 bits, usize = 8 bytes
little-endian
```

A wire format, like the 10-byte record in section 2.1.3.7, is the safe way across these differences. The record layout in memory moves with the target, so the code that reads bytes by position and byte order is the portable part.

## 2.6.5 How well does Rust support each target?

The Rust project does not promise the same level of support for all of its 332 targets, and the platform support page defines three tiers. Tier 1 targets "can be thought of as 'guaranteed to work'": the project builds official binaries, and automated testing runs after each change. Tier 2 targets are "guaranteed to build": the project builds the standard library for them, but "automated tests are not always run so it's not guaranteed to produce a working build". Tier 3 targets are those "the Rust codebase has support for, but which the Rust project does not build or test automatically, so they may or may not work".

I looked up where the targets in this page sit. `x86_64-unknown-linux-gnu`, `aarch64-unknown-linux-gnu`, `aarch64-apple-darwin`, `x86_64-pc-windows-msvc` and `i686-unknown-linux-gnu` are tier 1 with host tools. `x86_64-unknown-linux-musl` is tier 2 with host tools, and `wasm32-unknown-unknown` is tier 2 without host tools. For the ingest service, both the Mac and the ARM cloud instance are on the tier 1 list, which is the strongest assurance the project gives, and the static Linux build is on tier 2, which means the build is guaranteed and the testing is less complete.

## 2.6.6 Back to the service

The engineer who copied a Mac executable to a production host now has the vocabulary to say what happened: the file was `aarch64-apple-darwin`, and the host is `x86_64-unknown-linux-gnu` or `aarch64-unknown-linux-gnu`. Neither matches on the operating system, and one also fails on the processor. There are two ways to fix the process. Build on the target, for example in CI on a machine that matches production, or cross-compile with the target's standard library and a linker for it. Either way, the build is labelled with its triple, so a mismatch is a labelling error that can be checked, not a mystery.

## 2.6.7 Try it yourself

1. Name the four fields of `x86_64-pc-windows-msvc` and say which of them an `x86_64-unknown-linux-gnu` build and an `x86_64-unknown-linux-musl` build differ in.
2. Compile `f(x: u32) -> u32 { x.wrapping_mul(2).wrapping_add(1) }` to assembly for the host and for `aarch64-unknown-linux-gnu`. Do both targets use a multiply instruction?
3. Predict whether `size_of::<usize>()` is 4 or 8 for `wasm32-unknown-unknown`, then confirm it with `rustc --print cfg --target wasm32-unknown-unknown`.
4. Your build for `aarch64-unknown-linux-gnu` on an x86-64 laptop fails at the linking step but compiles successfully with `--emit=asm`. What is missing, and where in the compile-and-link process does the difference come from?

**Solutions.**

1. Architecture `x86_64`, vendor `pc`, operating system `windows`, environment `msvc`. The GNU and musl Linux builds differ only in the environment field, `gnu` against `musl`, which names the C library: a different C runtime and a different default for linking it statically or dynamically.
2. Neither does. The host version printed `leal 1(,%rdi,2), %eax` and `retq`, an address calculation that computes `2 * x + 1` in one instruction. The AArch64 version printed `mov w8, #1`, `orr w0, w8, w0, lsl #1` and `ret`: it shifts `x` left by one, which doubles it, and combines the result with 1 using a bitwise or. The same source compiles to different instructions on each architecture, and neither one multiplies.
3. 4 bytes. `rustc --print cfg --target wasm32-unknown-unknown` printed `target_pointer_width="32"`, and `usize` has the width of a pointer.
4. A linker for the target is missing. Compiling to assembly needs only `rustc`, which can generate code for any target it knows. Linking needs a program that understands the target's object format and libraries, and the host's linker understands only the host's. I got exactly that failure, with `cc` rejecting an AArch64 linker option.

## Closing thought

A compiled program is written for a specific machine, and the machine is named by a short string: processor, vendor, operating system, and sometimes the C library. When "it runs here and not there" happens, the first check is whether the two sides share a triple.

Next, the tools you use to work with all of this from the command line: paths, environment variables, exit codes and the three standard streams.

## Sources

- [The rustc book, Targets](https://doc.rust-lang.org/rustc/targets/index.html): that `rustc` is a cross-compiler by default and the `--target` flag.
- [The rustc book, Platform Support](https://doc.rust-lang.org/rustc/platform-support.html): the definitions of tier 1, tier 2 and tier 3, and the tier of each target named in this page.
- [The Rust Reference, Conditional compilation](https://doc.rust-lang.org/reference/conditional-compilation.html): `target_arch`, `target_os`, `target_env`, `target_vendor`, `target_endian` and `target_pointer_width`, and how `target_os` and `target_env` relate to the triple.
- [The Rust Reference, Type layout](https://doc.rust-lang.org/reference/type-layout.html): that primitive alignment is platform-specific, including `u64` being aligned to 4 on many 32-bit platforms.
- [The Rust Reference, Linkage](https://doc.rust-lang.org/reference/linkage.html): the static and dynamic C runtime defaults by target, including `x86_64-unknown-linux-musl`.
- [std::env::consts](https://doc.rust-lang.org/std/env/consts/index.html): the constants `ARCH`, `OS` and `FAMILY` printed by the native program.

All cross-target outputs came from `rustc` 1.100.1 in a scratch toolchain at the stated host, `x86_64-unknown-linux-gnu`, with targets `aarch64-unknown-linux-gnu`, `wasm32-unknown-unknown`, `i686-unknown-linux-gnu` and `x86_64-unknown-linux-musl` added there. The 332-entry count and tier placements are from that version and the platform support page as fetched on the verification date, and both change between releases. The musl executable was run here; the AArch64 and WebAssembly outputs were compiled but not executed. The Mac-to-server mix-up is a hypothetical scenario that continues the ingest service; I confirmed the wording of the `Exec format error` message by running a WebAssembly file marked executable, since I had no AArch64 executable to run. The error message for the failed AArch64 link has the long linker command removed, and the assertion error is wrapped onto two lines.

Verified on: 2026-12-12
