# 3.7 Targets and Cross-Compilation; Built-in vs Custom Targets

The ingest team wants `ingest-check` to ship in three forms. Production servers are Linux machines of two kinds, an Intel-compatible x86-64 fleet and a newer ARM64 fleet, and the team would like one static executable for each, so that the missing-library failure of [section 2.5.2](QA-2.5.2-linking-static-and-dynamic.md) cannot happen. A product demo also needs the same logic as a WebAssembly module in a browser. Every build machine is an x86-64 Linux laptop. [Section 2.6](QA-2.6-target-platforms-and-target-triples.md) explained what targets and triples are; this section asks what `rustup` and `rustc` need in order to build for them, and what happens at each step.

The experiments used the scratch `rustup` 1.29.3 install of section 3.1, with stable 1.100.1 and a nightly dated 2026-12-11, on x86-64 Ubuntu 24.04. I did not have an ARM machine, so I built an ARM64 program and could not run it.

## 3.7.1 Only the host comes installed

The rustup book states the starting point: "When you first install a toolchain, `rustup` installs only the standard library for your host platform ... To compile to other platforms you must install other target platforms. This is done with the `rustup target add` command." I asked what the installation knew about:

```text
$ rustup target list --installed
x86_64-unknown-linux-gnu
$ rustup target list | wc -l
119
```

`rustup` offered 119 targets whose prebuilt standard library it can download, and one was installed. The compiler itself knows far more: `rustc --print target-list` printed 332 entries on 1.100.1 in section 2.6. The two numbers differ because a target is built in to the compiler without anyone having built the standard library for it. A target in the first list has a ready-made `rust-std` component, and a target in the second may need one built from source, as the custom-target part of this section shows.

I added the three targets the team needs:

```text
$ rustup target add aarch64-unknown-linux-musl \
    x86_64-unknown-linux-musl wasm32-unknown-unknown
info: downloading 3 components
```

It took about 12 seconds. What arrived is the `rust-std` component for each, which section 3.5 listed. It sits in the toolchain's folder, beside the host's, in `lib/rustlib/<target>`. The ARM64 one measured 154 MB, and the host's own 179 MB. Each target you add makes the toolchain bigger.

## 3.7.2 Building for each target

The compile flag is `--target`, as in `rustc --target=wasm32-unknown-unknown`, from the rustc book's targets page; with Cargo it is `cargo build --target ...`. The three targets behaved differently.

**x86-64 Linux, static.** The `-musl` target, which section 2.6.3 showed is static by default, built with the plain host linker and ran:

```text
$ rustc --target x86_64-unknown-linux-musl hello.rs -o h_musl
$ ./h_musl
host: a.example
$ ldd h_musl
        statically linked
```

That is the first of the three forms done, with no extra tools.

**WebAssembly.** `rustc --target wasm32-unknown-unknown --crate-type=cdylib hello.rs -o h.wasm` produced a file that `file` identified as `WebAssembly (wasm) binary module version 0x1 (MVP)`. (It also warned that `main` was never used, since a library module has no entry point. I did not run the module, because that needs a WebAssembly host.)

**ARM64 Linux.** This is the interesting one. With only the standard library added, the default link step failed, as it did in section 2.6.3:

```text
error: linking with `cc` failed: exit status: 1
  = note: /usr/bin/ld: unrecognized option '--fix-cortex-a53-843419'
          collect2: error: ld returned 1 exit status
```

The rustup book anticipates it: "`rustup target add` only installs the Rust standard library for a given target. There are typically other tools necessary to cross-compile, particularly a linker." The host's `cc` and `ld` produce x86-64 executables and reject an AArch64-only option. Section 2.6 suggested a cross-compiling GCC as the usual fix, and there is a second option that needs no extra install. The Rust toolchain ships its own linker, `rust-lld`, and the `-musl` targets carry their own C runtime objects, so nothing has to come from the host. I pointed `rustc` at it with two codegen options, `-C linker=rust-lld` and `-C linker-flavor=ld.lld`, which name the linker program and tell `rustc` how to talk to it:

```text
$ rustc --target aarch64-unknown-linux-musl \
    -C linker=rust-lld -C linker-flavor=ld.lld hello.rs -o h_arm2
$ file h_arm2
h_arm2: ELF 64-bit LSB executable, ARM aarch64, version 1 (SYSV), statically linked, ...
$ ./h_arm2
bash: ./h_arm2: cannot execute binary file: Exec format error
```

The build succeeded and `file` confirms an ARM64, statically linked executable. Running it here fails with the "Exec format error" of section 2.6, exit status 126, because this machine's processor cannot run ARM64 instructions. I looked for an emulator, `qemu-aarch64`, and did not find one, so I could not run it; the ARM fleet would be the place to try it. For a GNU-libc ARM target, `aarch64-unknown-linux-gnu`, the target's C library and headers would have to come from somewhere, which is why a cross GCC, or a build inside an ARM container, is the usual answer there, and I did not test that route.

For a project, you rarely type these flags. The Cargo Book documents `build.target`, the "default target platform tuples to compile to", and a per-target `target.<tuple>.linker` setting, "the linker which is passed to `rustc` (via `-C linker`)", in a configuration file, so that `cargo build` does the right thing without options. Section 3.2 mentioned the linker setting. Cargo configuration is a later chapter's subject.

## 3.7.3 Built-in and custom targets

Every target above is **built in**. The rustc book defines the term: "`rustc` ships with the ability to compile to many targets automatically, we call these 'built-in' targets, and they generally correspond to targets that the team is supporting directly." Section 2.6.5's tiers say how well each is supported.

A **custom target** is for a platform that is not on the list. The rustc book says you describe it in a JSON file: "If you'd like to build for a target that is not yet supported by `rustc`, you can use a 'custom target specification' to define a target." You do not have to write one from nothing: nightly can print the specification of any built-in target. I printed the WebAssembly one:

```text
$ rustc +nightly -Z unstable-options --target=wasm32-unknown-unknown \
    --print target-spec-json
{
  "arch": "wasm32",
  "binary-format": "wasm",
  "dll-suffix": ".wasm",
  "linker": "rust-lld",
  "linker-flavor": "wasm-lld",
  "llvm-target": "wasm32-unknown-unknown",
  ...
}
```

(The real output has several dozen lines, and I kept six that stand out.) A target is a bundle of facts: the processor family, the file format, the file name suffix, and which linker to use and how. It says `"linker": "rust-lld"` for WebAssembly, the same linker I chose by hand for ARM64. The built-in targets are such files compiled into `rustc`.

To use a custom file, you pass its path as `--target`. The rustc book gives the lookup order: a built-in name wins, then a path to a file, then a search of the directories in the `RUST_TARGET_PATH` environment variable for `TARGET.json`. No prebuilt standard library exists for a custom target, so it must be compiled from source, using Cargo's unstable `build-std` feature, which needs nightly and the `rust-src` component of section 3.5. I saved the WebAssembly specification as `ingest-wasm.json` and built a small `#![no_std]` library, one that uses only the core of the standard library, for it:

```text
$ cargo +nightly build -Zbuild-std=core -Zjson-target-spec \
    --target ingest-wasm.json
   Compiling compiler_builtins v0.1.160 (.../library/compiler-builtins/...)
   Compiling core v0.0.0 (.../library/core)
   Compiling cust v0.1.0 (...)
    Finished `dev` profile [unoptimized + partial debuginfo] target(s) in 8.28s
```

`core` was compiled from the source in `rust-src`, which is the part that took the time, and then the crate compiled against it. Cargo insisted on the flag `-Zjson-target-spec` before it would accept a `.json` target, a requirement that I met by reading the error message it printed the first time. That detail is exactly the kind the rustc book warns about: "The target JSON properties are not stable and subject to change. Always pin your compiler version when using custom targets!" Custom targets are mainly for operating-system and embedded work, which Part 14 returns to; for web services and command-line tools, a built-in target is almost always the answer.

## 3.7.4 Try it yourself

1. Run `rustup target list --installed`, then add `x86_64-unknown-linux-musl` and build a hello-world for it. What does `ldd` say, and what in section 2.5.2 does that connect to?
2. `rustup target add aarch64-unknown-linux-gnu` succeeds, and `cargo build --target aarch64-unknown-linux-gnu` fails at the link step on your x86-64 laptop. Which component did `rustup target add` install, and what is still missing?
3. A coworker says "there are 332 targets, so `rustup target add` can install 332." Correct them with the numbers from this page.
4. Why did the custom-target build need nightly, `rust-src`, and two `-Z` flags?

**Solutions.**

1. `ldd` printed `statically linked`. This is the static linking of section 2.5.2: the `-musl` target links its C library into the executable, so no shared library is needed at startup, the failure of the missing `libgreet.so`.
2. It installed the `rust-std` component for that target, which has the compiled standard library and nothing else. A linker that can produce ARM64 executables is still missing, and, for a GNU-libc target, the target's C library as well. I saw the same link error for the musl target before switching to `rust-lld`, and I did not test the GNU case.
3. `rustc --print target-list` lists 332 built-in targets, and `rustup target list` offered 119 with a prebuilt standard library. So at most 119 could be installed on that day from `rustup`; the rest would need `build-std` or a different distribution.
4. No prebuilt standard library exists for a custom target, so Cargo must build `core` from source, which is the unstable `-Zbuild-std` feature, available only on nightly, and the source comes from the `rust-src` component. Cargo also requires `-Zjson-target-spec` to accept a `.json` target in this version, so it is a second unstable flag.

## Closing thought

`rustup target add` installs one thing, the standard library for another platform. The compiler can already generate the code. What turns it into a running program is a linker for that platform, and where the platform is not on the list, a description of it and a standard library you build yourself.

Next, how much the project promises about each target: the tiers.

## Sources

- [The rustup book, Cross-compilation](https://rust-lang.github.io/rustup/cross-compilation.html): that only the host's standard library is installed, `rustup target add` and `list` and `remove`, and the linker caveat.
- [The rustc book, Targets](https://doc.rust-lang.org/rustc/targets/index.html), [Built-in Targets](https://doc.rust-lang.org/rustc/targets/built-in.html) and [Custom Targets](https://doc.rust-lang.org/rustc/targets/custom.html): `--target`, the definition of built-in targets, the JSON specification, the lookup order and the warning about pinning the compiler.
- [The Cargo Book, Configuration](https://doc.rust-lang.org/cargo/reference/config.html): `build.target` and `target.<tuple>.linker`.
- [The rustc book, Codegen options](https://doc.rust-lang.org/rustc/codegen-options/index.html): `-C linker` and `-C linker-flavor`.

All commands ran with stable 1.100.1 and a nightly (1.102.0-nightly, 2026-12-11) on Ubuntu 24.04. The target count of 119 and the 332 built-in targets are those of that day. Lines of compiler output are at their original width, except where I removed the long linker command (shown with `...`), and the target specification is shortened as noted. The ARM64 executable was built and inspected with `file` but not run. The three deliverables are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
