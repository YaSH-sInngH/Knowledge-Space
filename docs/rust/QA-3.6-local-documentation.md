# 3.6 Local Documentation: `rustup doc` and `rustup doc --book`

An ingest-team engineer is on a six-hour train ride with a laptop and no reliable network, three days before a deadline. A question comes up that the engineer has asked before: what does `HashMap::entry` return, and is there an example? Online it is one search away. On the train it is not. The documentation the team keeps open in browser tabs lives on a website, and the website is unreachable.

The toolchain can carry the documentation with it. This section shows how to install it, how to find a page from the command line, and what the local copy contains and leaves out. The experiments ran on the scratch `rustup` 1.29.3 install of [section 3.1](QA-3.1-rustup-the-installer-and-toolchain-manager.md) on Ubuntu 24.04, with stable 1.100.1.

## 3.6.1 Installing the documentation

The documentation is the `rust-docs` component from [section 3.5](QA-3.5-components.md). The minimal profile leaves it out; the rustup book says the default profile includes it, so a normal install already has it. When it is missing, `rustup doc` says so and gives the fix:

```text
$ rustup doc --path
info: `rust-docs` not installed in toolchain `stable-x86_64-unknown-linux-gnu`
help: run `rustup component add --toolchain stable-x86_64-unknown-linux-gnu rust-docs` to install it
```

I added it, which took about six seconds, and then measured. The toolchain's documentation folder was 913 MB, bigger than the 607 MB of the whole minimal toolchain from section 3.3. That is the price of having every book and the API documentation of the standard library offline. On a machine with limited disk, or in CI where nobody reads documentation, it is a good reason to use the minimal profile, which is exactly what the rustup book recommends for CI and for Windows machines where "the large number of files can cause issues with some Antivirus systems".

## 3.6.2 Opening a page, and finding where it lives

`rustup doc` opens the documentation's front page in your browser. Options choose a book or a reference. The ones in `rustup doc --help` on this version include `--book` (the Rust Programming Language), `--std` (the standard library API), `--reference`, `--cargo`, `--rustc`, `--rustdoc`, `--edition-guide`, `--nomicon`, `--embedded-book`, `--rust-by-example`, `--error-codes`, `--unstable-book`, `--style-guide`, `--clippy` and `--releases`. Each is the book from the [section 1.11](QA-1.11-a-map-of-the-official-documentation.md) map, matched to your compiler.

On a machine with no browser, such as a server or a CI container, add `--path` to print the file's location and read it yourself, or use `--serve`, which the help describes as serving "the documentation over a local HTTP server instead of opening it directly as a `file://` URL". Here is `--path` for three places:

```text
$ rustup doc --path
.../share/doc/rust/html/index.html
$ rustup doc --book --path
.../share/doc/rust/html/book/index.html
$ rustup doc --std --path
.../share/doc/rust/html/std/index.html
```

These are ordinary HTML files in a folder, which is why they work with no network. The command also takes a **topic**, to open a specific page. The help gives examples such as `std::fs`, `usize`, and `eprintln!`. What works as a topic depends on the kind of item. Primitive types, keywords and macros such as `usize` and `eprintln!` resolve by their bare names, as the help text's own examples show, while a type or function needs its module path, so a bare name is not enough for those:

```text
$ rustup doc --path Vec
error: No document for 'Vec'
$ rustup doc --path std::vec::Vec
.../html/std/vec/struct.Vec.html
$ rustup doc --path 'eprintln!'
.../html/std/macro.eprintln!.html
$ rustup doc --path std::collections::HashMap
.../html/std/collections/struct.HashMap.html
```

The paths show the structure of the documentation: a module path maps to folders, and the file name starts with the kind of item, `struct.`, `macro.`, and so on. The macro `eprintln!` has the exclamation mark in its file name. In this layout, the engineer's question about `HashMap::entry` is one command away, `rustup doc std::collections::HashMap`, and the page's method list includes `entry`; on the train, that is the answer. (I could not open a browser from my environment, so I confirmed the files and paths, and read the pages' text from the files instead of viewing them rendered.)

## 3.6.3 The local copy matches your compiler

A web search can lead you to documentation for a different version than the one you are running. The documentation on disk cannot, because it was installed together with the compiler. I checked by reading the page for `Vec` from the installed files: its text contains the version badge `std1.100.1`, the same release that `rustc --version` reported. The release notes are there too, as `releases.md`, which begins with "Version 1.100.1 (2026-11-27)". When you are on a pinned older toolchain (section 3.9), `rustup doc --toolchain 1.84.0` documents that version, provided `rust-docs` is installed for it. For the nightly toolchain, which I had installed with the minimal profile, the same command printed the "not installed" message above.

This matters for features that arrived recently. A page that lacks a method may belong to an older release, and a method you read about online may not exist in your compiler. Section 1.11.2 showed that the standard library pages carry "since" badges, and the local copy lets you check them against the compiler you actually have.

## 3.6.4 What is not in the box

The local copy holds the books that ship with the toolchain, and not all of the official ones. Listing the folder gave: `book`, `cargo`, `clippy`, `core` and `alloc`, `edition-guide`, `embedded-book`, `error_codes`, `nomicon`, `reference`, `rust-by-example`, `rustc`, `rustdoc`, `std`, `std_detect`, `style-guide`, `test` and `unstable-book`, plus pages such as `releases.md` and `version_info.html`. There was nothing for the Async Book, the Performance Book or the API Guidelines, which matches what section 1.11 reported for the 1.99.1 toolchain: those three are read online. If the train ride matters, download them before you leave. Documentation for your own project's dependencies is a separate matter: `cargo doc --open` builds it from the code you have, and Chapter 6.3 covers it.

## 3.6.5 Try it yourself

1. Find the on-disk path of the standard library documentation for `std::fs::read_to_string`, and open it or read it. What is the file's name, and what does that tell you about the item's kind?
2. What does `rustup doc --path HashMap` print, and what should you type instead?
3. Install `rust-docs` for a second toolchain, `rustup toolchain install 1.84.0 --profile minimal --component rust-docs`, and compare the version badges of the two `Vec` pages. What do you expect?
4. Your CI image uses the minimal profile. A developer tries `rustup doc` in a CI debugging session. What happens, and should you add `rust-docs` to the image?

**Solutions.**

1. Run `rustup doc --path std::fs::read_to_string`. It printed `.../html/std/fs/fn.read_to_string.html`: the `fn.` prefix marks a function, as `struct.` marked `Vec` and `HashMap` and `macro.` marked `eprintln!`.
2. It printed `error: No document for 'HashMap'` for the bare name; I ran the same check with `Vec`, which failed the same way. The full path, `std::collections::HashMap`, printed `.../html/std/collections/struct.HashMap.html`.
3. The older toolchain's `Vec` page should carry a badge of `std1.84.0` and the newer one `std1.100.1`, because each copy was installed with its compiler. I did not run this comparison; the 1.100.1 badge is what I read.
4. It prints the `rust-docs not installed` message and exits without opening anything. Adding the component would add about 0.9 GB to the image for a feature nobody uses in an automated job, so leave it out and read the documentation on the web or on a developer machine.

## Closing thought

A toolchain can carry its own library, with every page matching the compiler that came with it. The cost is most of a gigabyte, and the benefit is a reference that cannot disagree with your compiler and works on a train.

Next, building for something other than the machine you are on: targets and cross-compilation.

## Sources

- [The rustup book, Components](https://rust-lang.github.io/rustup/concepts/components.html): `rust-docs` and the `rustup doc` command.
- [The rustup book, Profiles](https://rust-lang.github.io/rustup/concepts/profiles.html): that the default profile includes `rust-docs`, and the reasons for using the minimal profile.
- The output of `rustup doc --help` from the installed `rustup` 1.29.3 binary: the documentation options, the topic argument, and `--path` and `--serve`.
- [The Rust Programming Language, 1.1 Installation](https://doc.rust-lang.org/book/ch01-01-installation.html): the page used to check that the local book is readable offline.

All outputs came from the scratch install named above. The 913 MB figure is the size of `share/doc/rust/html` for stable 1.100.1 and will change with each release. Lines of tool output are at their original width, with long path prefixes replaced by `...`. The train ride and the engineer are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
