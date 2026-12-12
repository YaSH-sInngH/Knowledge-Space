# Chapter 3: Installing the Toolchain

Chapter 2 ended before the first Rust program, with a promise that the next chapter would put Rust on a machine. It does, and it also goes further than most installation guides. The ingest team needs more than "run this command." Each engineer needs the same compiler, the team's CI needs a different one, a library promises to work on an older one, and a container image has to be built without anyone logging in to fix it. So this chapter treats the toolchain as something a team manages, and explains each tool by what goes wrong without it.

The chapter follows the same team and the same ingest service. Every section starts from a concrete failure: a system package two years behind, a container with no linker, a build that is green on one laptop and red on another, a laptop on a train with no network. The experiments ran in a scratch `rustup` installation so that the machine's own toolchain stayed untouched, which also means they could be repeated freely, including the install, the uninstall and the failures.

## The pages, in reading order

Each page is a complete lesson, and the scenario carries from one to the next. They are numbered as in the [roadmap](README.md).

| Page | What it settles |
|---|---|
| [3.1 `rustup`: the installer and toolchain manager](QA-3.1-rustup-the-installer-and-toolchain-manager.md) | Why a system package does not fit, what the installer does, and why `rustc` is a link to `rustup` |
| [3.2 Installing on Linux, macOS, Windows; the linker requirement](QA-3.2-installing-on-linux-macos-windows-and-the-linker.md) | What each system must provide, and what a missing linker looks like |
| [3.3 Updating and switching channels](QA-3.3-updating-and-switching-channels.md) | Installing several toolchains and choosing one per command, per shell, or per machine |
| [3.4 Updating, uninstalling, and troubleshooting](QA-3.4-updating-uninstalling-and-troubleshooting.md) | What the installer changes, what uninstalling removes, and four causes of most trouble |
| [3.5 Components](QA-3.5-components.md) | The formatter, linter, language server, standard library source and Miri, each run on a small program |
| [3.6 Local documentation](QA-3.6-local-documentation.md) | Offline documentation, how to find a page, and what it costs on disk |
| [3.7 Targets and cross-compilation](QA-3.7-targets-and-cross-compilation.md) | What `rustup target add` installs, an ARM64 build from an x86-64 laptop, and custom targets |
| [3.8 Platform tiers and the target tier policy](QA-3.8-platform-tiers-and-the-target-tier-policy.md) | What each tier promises, and how the tiers line up with what `rustup` offers |
| [3.9 Pinning a toolchain with `rust-toolchain.toml`](QA-3.9-pinning-a-toolchain-with-rust-toolchain-toml.md) | Making the repository name its compiler, and how the pin ranks against overrides |
| [3.10 Minimum supported Rust version](QA-3.10-minimum-supported-rust-version.md) | `rust-version`, its limits, and the resolver that respects it |
| [3.11 Editors, `rust-analyzer`, and the Playground](QA-3.11-editors-rust-analyzer-and-the-playground.md) | The conversation between an editor and the language server, and the browser alternative |

## How the pages connect

The chapter has three movements.

The first, sections 3.1 to 3.4, is about getting Rust onto a machine and keeping it there. The installer is a switchboard that stands in front of the compilers, the linker comes from the operating system, channels can sit side by side, and most trouble comes down to the `PATH`, a missing default, a second `rustc` in front, or a missing component.

The second, sections 3.5 to 3.8, is about what a toolchain contains and what it can build for. Components are optional programs inside a toolchain. A target needs its own standard library and, usually, a linker. And the tiers say how much the Rust project promises about each target. A check that ties them together: the 119 targets that `rustup` offers are exactly the tier 1 and tier 2 targets, less one.

The third, sections 3.9 to 3.11, is about making the toolchain a team's shared property: a pin in the repository, a stated oldest supported compiler, and an editor that speaks to the same compiler through a protocol.

## What carries forward

| Idea from this chapter | Where it matters later |
|---|---|
| `rustup` proxies and the `+toolchain` syntax (3.1, 3.3) | Every chapter that runs `cargo`; CI setup in Chapter 82 |
| The linker requirement (3.2) | Linkage and linker output in Chapter 69; build scripts in Chapter 88 |
| Components: rustfmt, clippy, Miri (3.5) | Code quality in Chapter 31; unsafe code and Miri in Chapter 59 |
| Targets and tiers (3.7, 3.8) | WebAssembly and embedded work in Chapters 104 and 105 |
| `rust-toolchain.toml` and `rust-version` (3.9, 3.10) | Cargo, the manifest and the resolver in Chapters 82 to 90 (the manifest and `rust-version` in Chapter 83, the resolver in Chapter 84) |
| Editors and `rust-analyzer` (3.11) | Reading compiler diagnostics in Chapter 6 |

## Prerequisites and conventions

The chapter assumes Chapter 2, in particular the sections on compiling and linking (2.5), target triples (2.6) and the terminal (2.7), and it refers to them often. It needs no Rust syntax: the few programs are tiny and are explained where they appear.

Every page ends with a Sources section and a verification date. The experiments ran on one Ubuntu 24.04 x86-64 machine, with `rustup` 1.29.3 and Rust 1.100.1 as stable on 2026-12-12, plus beta 1.101.0-beta.5, nightly 1.102.0 (2026-12-11) and 1.84.0. I could not test macOS or Windows, and the pages say which statements about them come only from documentation. Several results depend on the day: the versions, the target counts, the tier tables, the component lists, the dependency versions. A page that quotes such a figure says so, and the figures should be checked again before relying on them. The ingest service and its team are a hypothetical scenario, and each page notes which events were reproduced.

The programs and small configuration files behind the experiments are collected in [code/ch3](code/ch3/README.md).

## Where to go next

Chapter 4 uses the toolchain to write, compile and run a first program, first with `rustc` alone and then with Cargo.

## Sources

- [The Rust Programming Language, 1.1 Installation](https://doc.rust-lang.org/book/ch01-01-installation.html): the chapter's anchor for installation and the linker requirement.
- [The rustup book](https://rust-lang.github.io/rustup/index.html): the reference for most of the chapter's commands.
- [The rustc book, Platform Support and Targets](https://doc.rust-lang.org/rustc/platform-support.html): the anchor for sections 3.7 and 3.8.
- The individual pages above, each of which carries its own sources.

This index summarizes the pages linked above and was written after they were. It makes no new factual claims beyond what they establish.

Verified on: 2026-12-12
