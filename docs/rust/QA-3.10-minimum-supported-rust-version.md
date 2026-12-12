# 3.10 Minimum Supported Rust Version: `rust-version` in `Cargo.toml`

The ingest team's parser crate is no longer private. Two other teams depend on it, and one of them builds on a base image that is stuck on an older compiler for a few more months. The parser's authors want to say, in a form that tools can read and not only in a README, "this crate builds with Rust 1.74 or newer." If a user tries an older compiler, they should get a clear message, not a screen of cryptic syntax errors from a feature that did not exist yet. And the authors need to know that adding a dependency will not quietly raise that floor.

The mechanism is a single line in `Cargo.toml`, `rust-version`. This section looks at what Cargo does with it, what it does not do, and how it interacts with the dependency resolver. [Section 3.9](QA-3.9-pinning-a-toolchain-with-rust-toolchain-toml.md) pinned the compiler a project is built with, which is a different question from the oldest compiler it supports, and the two are easy to confuse. The experiments used Cargo 1.100.1 and 1.84.0 from the scratch `rustup` install of section 3.1, on Ubuntu 24.04, with packages created by `cargo new`.

## 3.10.1 What the field says

The Cargo Book describes `rust-version` as "an optional key that tells cargo what version of the Rust toolchain you support for your package", written as a bare version number, as in `rust-version = "1.56"`. The abbreviation for the idea is **MSRV**, the minimum supported Rust version. The field is optional, and `cargo new` does not write it: the manifest it generated for me had only `name`, `version` and `edition`. I added `rust-version = "1.99"` to a fresh package, built it with the new compiler and the old one, and the result is what the book promises:

```text
$ cargo build                       (Rust 1.100.1)
   Compiling msrv v0.1.0 (...)
    Finished `dev` profile [unoptimized + debuginfo] target(s) in 0.10s

$ cargo +1.84.0 build
error: rustc 1.84.0 is not supported by the following package:
  msrv@0.1.0 requires rustc 1.99
```

The book explains the purpose: "When your package is compiled on an unsupported toolchain, Cargo will report that as an error to the user. This makes the support expectations clear and avoids reporting a less direct diagnostic like invalid syntax or missing functionality in the standard library." That is the clear message the parser's users needed. The same package under `cargo +1.84.0 check` gave the same error, since the book says it "affects all Cargo targets in the package".

Two details limit what the field means. First, it is a declaration and not a measurement. Cargo compares the number in the file with the compiler's version and does nothing else. It does not examine the code to see which features the program uses. The book offers an escape hatch for users, `--ignore-rust-version`, and the package built and ran under 1.84.0 when I used it:

```text
$ cargo +1.84.0 build --ignore-rust-version
   Compiling msrv v0.1.0 (...)
    Finished `dev` profile ...
$ ./target/debug/msrv
Hello, world!
```

My program was a "hello world", which works on any compiler, so the declaration was wrong in the pessimistic direction and nothing broke. If I had declared 1.74 and used a feature added in 1.80, Cargo would have trusted me and the build would have failed on 1.74 with the ordinary compiler error the declaration was meant to prevent. Whether the declaration is true is the maintainers' job to verify, which section 3.10.4 returns to. Second, the book notes that other tools use it too: "the resolver may take Rust version into account when picking dependencies", and "other tools may also take advantage of it, like `cargo clippy`'s `incompatible_msrv` lint". I did not run that lint.

## 3.10.2 A floor that the edition sets

Before Cargo gets as far as checking `rust-version`, it has to read the manifest, and old Cargo versions cannot read a newer edition at all. My first attempt used the edition `cargo new` chose, 2024, with Cargo 1.84.0, and the error was different:

```text
error: failed to parse manifest at `.../Cargo.toml`

Caused by:
  feature `edition2024` is required

  The package requires the Cargo feature called `edition2024`, but that
  feature is not stabilized in this version of Cargo (1.84.0 (66221abde 2024-11-19)).
```

This is the edition floor of [section 1.8](QA-1.8-editions.md) made concrete. The 2024 edition was stabilized in Rust 1.85.0, so a package that says `edition = "2024"` cannot be built by 1.84.0, whatever its `rust-version` says. So the lowest `rust-version` that makes sense for an edition 2024 crate is 1.85, and a crate that must support older compilers uses an older edition. (I switched my test package to edition 2021 to see the `rust-version` message above.)

## 3.10.3 What the resolver does with it

The more consequential use is in picking dependencies. A package depends on other packages, and each of those has versions with their own `rust-version`. If the parser crate promises 1.74, and its dependency's newest release needs 1.85, a plain "pick the newest" resolver would silently raise the parser's real floor to 1.85. I tested this with the popular `clap` crate, adding to a 2021-edition package with `rust-version = "1.74"`. With the default resolver for that edition:

```text
$ cargo generate-lockfile
     Locking 15 packages to highest compatible versions
```

and `Cargo.lock` recorded `clap` 4.6.10, which, I learned in the next experiment, requires Rust 1.85. The lock file named a dependency version that the package's own `rust-version` says it cannot build. Then I set `resolver = "3"` in the manifest and generated the lock file again:

```text
$ cargo generate-lockfile
     Locking 15 packages to highest Rust 1.74 compatible versions
      Adding clap v4.5.61 (available: v4.6.10, requires Rust 1.85)
      Adding clap_builder v4.5.61 (available: v4.6.10, requires Rust 1.85)
      Adding clap_lex v1.0.1 (available: v1.1.2, requires Rust 1.85)
```

Now Cargo chose 4.5.61, an older release that fits, and said so, including what it gave up and why. The Edition Guide describes this resolver: it is "a Rust-version aware dependency resolver", it applies by setting `resolver.incompatible-rust-versions = "fallback"` in the configuration, and "starting in Rust 2024, this will be the default. That is, writing `edition = "2024"` in `Cargo.toml` will imply `resolver = "3"`." The Cargo configuration reference defines the two values: `allow` treats "rust-version-incompatible versions like any other version", and `fallback` will "only consider rust-version-incompatible versions if no other version matched". So the awareness is automatic for a 2024 crate and has to be switched on for an older edition. The guide adds that the setting "is ignored in dependencies" and is "only honored for the top-level package of the workspace".

The `cargo add` command applies the same idea at the moment you add a dependency. I ran `cargo add clap` in the 1.74 package:

```text
$ cargo add clap
warning: ignoring clap@4.6.10 (which requires rustc 1.85) to maintain msrv2's rust-version of 1.74
      Adding clap v4.5.61 to dependencies
```

and the manifest got `clap = "4.5.61"`. The book says that `cargo add` "will auto-select the dependency's version requirement to be the latest version compatible with your `rust-version`", and "will inform users so they can make the choice". The warning above is that notification. Note what the resolver cannot do. If every version of a dependency needs a newer compiler than yours, there is nothing to fall back to, and the book's expectation is that "each dependency's version-requirement supports at least one version compatible with your `rust-version`".

## 3.10.4 Choosing an MSRV, and keeping it true

Choosing the number is a policy decision. The Cargo Book frames it as a trade-off between costs for the maintainer, "in not using newer features of the Rust toolchain or their dependencies", costs to users, who "would benefit from a package using newer features", and the availability of a package "to users supporting older Rust versions". It also says to choose a policy and publish it, so users can compare it with their own, and that "changing `rust-version` is assumed to be a minor incompatibility", meaning raising the floor does not count as a breaking release by itself.

A declared floor is only trustworthy if something checks it. The book's list of support expectations includes "Verified: a package's functionality is verified on its supported Rust versions, including automated testing". The mechanical way is a CI job that builds and tests with exactly the oldest supported toolchain, which section 3.3 made easy:

```text
$ rustup toolchain install 1.74.0 --profile minimal
$ cargo +1.74.0 test
```

Such a job fails the day someone uses a newer feature or lets the lock file move a dependency past the floor. This is where the pin of section 3.9 and the MSRV differ, and the table keeps them apart:

| | `rust-toolchain.toml` | `rust-version` |
|---|---|---|
| Says | which compiler this repository builds with | the oldest compiler users may use |
| Read by | `rustup` | Cargo (and some other tools) |
| Effect | installs and selects that exact toolchain | errors out on older compilers; guides the resolver |
| Typical value | one exact version or a dated nightly | the oldest version CI still verifies |

A team may reasonably pin its day-to-day toolchain at a recent version and declare an MSRV several releases older, then test both.

## 3.10.5 Try it yourself

1. Add `rust-version = "1.99"` to a package and build it with a toolchain older than 1.99. What does Cargo print? Then add `--ignore-rust-version` and say what that proves about the field.
2. A crate declares `edition = "2024"` and `rust-version = "1.70"`. Why is that combination wrong, and what would an engineer on 1.70 see?
3. You maintain a library with `rust-version = "1.74"` and edition 2021. A dependency's newest release needs 1.85. What do you set so that `cargo update` does not pick it, and how would you notice that it was skipped?
4. What is the difference between pinning a toolchain and declaring an MSRV, and which of them does `rustup` read?

**Solutions.**

1. Cargo prints `error: rustc 1.84.0 is not supported by the following package:` and names the package and its requirement (my run used 1.99 and 1.84.0). With `--ignore-rust-version` the build went ahead and the program ran, which shows the field is a declaration that Cargo compares with the compiler's version; it does not test whether the code really needs the newer compiler.
2. The edition needs Rust 1.85, so the declared 1.70 cannot be true. On a 1.70 toolchain the failure happens earlier and differently: Cargo cannot parse the manifest and reports that the `edition2024` feature "is not stabilized in this version of Cargo". I saw that exact message with 1.84.0. I did not run 1.70 itself, since 1.84.0 shows the same mechanism.
3. Set `resolver = "3"` in the manifest, or `resolver.incompatible-rust-versions = "fallback"` in `.cargo/config.toml`. Cargo then prints `Adding <crate> <version> (available: <newer>, requires Rust 1.85)` for each skipped upgrade; I saw those lines for `clap`. (Edition 2024 implies the resolver without any setting.)
4. Pinning, in `rust-toolchain.toml`, selects the compiler a repository is built with, and `rustup` reads it. An MSRV, `rust-version` in `Cargo.toml`, states the oldest compiler users may build with, and Cargo reads it. They can differ, and CI should test the MSRV with its own job.

## Closing thought

A pin says which compiler we use. An MSRV says which compilers we promise to work on. The promise is only a sentence until a CI job on the oldest supported compiler holds the project to it, and a resolver that knows the number keeps dependencies from breaking it quietly.

Next, the last tool in the chapter: the editor, and the language server it talks to.

## Sources

- [The Cargo Book, Rust Version](https://doc.rust-lang.org/cargo/reference/rust-version.html): the `rust-version` field, its diagnostics, `--ignore-rust-version`, `cargo add`, the resolver, support expectations, and how to choose a policy.
- [The Cargo Book, Configuration: `resolver.incompatible-rust-versions`](https://doc.rust-lang.org/cargo/reference/config.html): the `allow` and `fallback` values.
- [The Rust Edition Guide, Rust 2024: Cargo: Rust-version aware resolver](https://doc.rust-lang.org/edition-guide/rust-2024/cargo-resolver.html): that edition 2024 implies resolver 3 and the fallback behavior.
- [The Cargo Book, The Manifest Format](https://doc.rust-lang.org/cargo/reference/manifest.html) and [`cargo new`](https://doc.rust-lang.org/cargo/commands/cargo-new.html): the manifest fields used.

Commands ran with Cargo 1.100.1 and 1.84.0 on Ubuntu 24.04. The `clap` versions (4.6.10 and 4.5.61) and their requirements were those on crates.io on 2026-12-12 and will change. The statement that edition 2024 needs Rust 1.85 comes from the Edition Guide figure of 1.85.0 that the pages of this roadmap already cited, and the 1.84.0 error message matches it. The parser crate and its downstream teams are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
