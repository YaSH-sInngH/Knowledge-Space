# 3.9 Pinning a Project's Toolchain with `rust-toolchain.toml`

On Monday, `ingest-check` builds cleanly on every machine on the ingest team. On Wednesday, one engineer updates their stable toolchain, as [section 3.3](QA-3.3-updating-and-switching-channels.md) recommended, and the new release adds a lint that fires on an old line of the team's code. The build is now red for that engineer and green for everyone else, and the CI job, which has its own compiler, is green. Nobody changed the code. The compiler differed.

The team needs the project itself to say which compiler it is built with, so that the answer travels with the repository and not with each person's machine. Rust's tool for this is a small file, `rust-toolchain.toml`. This section writes one, shows what happens the first time someone uses it, and works out how it interacts with the other ways of choosing a toolchain from section 3.3. All commands ran in a scratch install of `rustup` 1.29.3 on Ubuntu 24.04, with stable 1.100.1, beta, nightly and, as the pin, 1.84.0.

## 3.9.1 The file

Put a file named `rust-toolchain.toml` at the top of the project. The rustup book describes it as the way a project is "pinned to a specific release of Rust" and has "this information reflected in their source repository". Here is the one I used:

```text
[toolchain]
channel = "1.84.0"
components = ["rustfmt", "clippy"]
targets = ["wasm32-unknown-unknown"]
profile = "minimal"
```

The file is in TOML, a plain text format with sections in square brackets, and the `[toolchain]` section is the only one. Its keys, from the book:

| Key | Meaning |
|---|---|
| `channel` | The toolchain: a channel such as `stable`, `beta` or `nightly`, a version such as `1.84.0`, or a channel with a date such as `nightly-2020-07-10`. |
| `components` | Extra components to install (section 3.5). |
| `targets` | Extra targets whose standard library to install (section 3.7). |
| `profile` | The profile to install with (section 3.1.4): `minimal`, `default` or `complete`. |
| `path` | A path to a custom local toolchain; the book says `channel` and `path` are mutually exclusive. |

The book says the `[toolchain]` section "is mandatory, and at least one property must be specified." Its advice on where to keep it: "the `rust-toolchain.toml` / `rust-toolchain` files are suitable to check in to source control. If that's done, `Cargo.lock` should probably be tracked too if the toolchain is pinned to a specific release, to avoid potential compatibility issues with dependencies." That is the pair from section 2.8.2: a pinned compiler and a locked set of dependencies together make a build repeatable.

## 3.9.2 What happens the first time

On the engineer's machine, only stable, beta and nightly were installed; 1.84.0 was not. I changed into the project folder and ran the first command that needs a compiler:

```text
$ rustc --version
info: syncing channel updates for 1.84.0-x86_64-unknown-linux-gnu
info: latest update on 2025-01-09 for version 1.84.0 (9fc6b4312 2025-01-07)
info: downloading 6 components
warn: the missing active toolchain `1.84.0-x86_64-unknown-linux-gnu` has been auto-installed
warn: auto-installation is deprecated for most `rustup` commands
warn: scripts relying on this behavior in `rustup` may stop working in the future
warn: to install the active toolchain, use `rustup install` instead
warn: see https://github.com/rust-lang/rustup/issues/4836 for more info
rustc 1.84.0 (9fc6b4312 2025-01-07)
```

(Six components were downloaded: the compiler, the standard library for the host, Cargo, rustfmt, Clippy, and the standard library for WebAssembly, matching the file.) The compiler was fetched and installed automatically, and the command then ran with it. Read the warnings closely, because they describe the current direction of the tool. In this version, `rustup` installs the pinned toolchain on first use but calls the behavior "deprecated for most `rustup` commands", warns that scripts relying on it "may stop working in the future", and names the command to use instead: `rustup install`. The linked issue is titled "Auto-installation of the active toolchain gets triggered too eagerly". I saw the effect of that eagerness myself: the install happened during `rustup toolchain list`, the first `rustup` command I ran in the folder, before my `rustc` call.

The lesson for a team is to not depend on the automatic behavior in scripts. A new engineer who runs `rustup install` in the project, or the CI job whose first step does, gets the same result without the warnings and without relying on a deprecated path. The help text for the command says it will "install or update the given toolchains, or by default the active toolchain", and with the file in place, the active toolchain is the pinned one.

## 3.9.3 Which toolchain is active, and why

`rustup show` says which toolchain wins and names the file. I ran it in a subfolder two levels below the project root, `crates/inner`, where there is no file of its own:

```text
$ rustup show
active toolchain
----------------
name: 1.84.0-x86_64-unknown-linux-gnu
active because: overridden by '.../pin/rust-toolchain.toml'
installed targets:
  wasm32-unknown-unknown
  x86_64-unknown-linux-gnu
```

The pin applied in the subfolder because `rustup` looks up the directory tree. The rustup book says directory overrides and toolchain files "are discovered by walking up the directory tree toward the filesystem root". The installed targets list shows the WebAssembly target that the file requested, so a cross-compile that works for one engineer works for all of them. `cargo fmt --version` and `cargo clippy --version` answered with the 1.84-era versions (`rustfmt 1.8.0-stable`, `clippy 0.1.84`), which confirms that the components came with the pinned toolchain and not with stable. Outside the project, in `/tmp`, `rustc --version` printed the default, 1.100.1. The pin governs only the folder that holds it.

## 3.9.4 How the pin compares with the other ways

Section 3.3.3 gave the order in which `rustup` consults its sources: the `+toolchain` shorthand, then the `RUSTUP_TOOLCHAIN` variable, then a directory override, then the toolchain file, then the default. I tested the two cases that matter for a team.

A `+` on the command line beats the file. Inside the pinned folder, `rustc +nightly --version` printed the nightly compiler. That is how an engineer tries something else for one command, as in section 3.3, without editing the file.

A directory override, set with `rustup override set`, beats a file in the same folder. I set `beta` as an override in the pinned folder:

```text
$ rustup override set beta
info: override toolchain for '.../pin' set to beta-x86_64-unknown-linux-gnu
$ rustup show active-toolchain
beta-x86_64-unknown-linux-gnu (directory override for '.../pin')
$ rustup override unset
$ rustup show active-toolchain
1.84.0-x86_64-unknown-linux-gnu (overridden by '.../pin/rust-toolchain.toml')
```

The override won, and removing it restored the file's choice. Overrides live in `RUSTUP_HOME/settings.toml`, outside the repository, so they are personal; the file is shared. That difference explains the usual advice: use the file for what the team agrees on, and use overrides only for private experiments.

When the two are in different folders, the closer one wins. The book says "a `rust-toolchain.toml` file that is closer to the current directory will be preferred over a directory override that is further away", and I checked with an override on an outer folder (`nightly`) and a file in its subfolder (`1.84.0`): in the outer folder `rustup` chose nightly, and in the subfolder it chose 1.84.0.

## 3.9.5 Mistakes in the file

The file is parsed whenever `rustup` runs in the folder, so mistakes show up at once. I tried three:

```text
channel = "1.84.0"                       (no [toolchain] header)
error: could not parse override file: '.../rust-toolchain.toml': error parsing
override file: TOML parse error at line 1, column 1
  |
1 | channel = "1.84.0"
  | ^
```

```text
[toolchain]
channel = "no-such-channel"
error: custom toolchain 'no-such-channel' specified in override file '...' is not installed
```

The first fails because the book's mandatory `[toolchain]` section is missing. In the second, a name that is not a channel or version is treated as the name of a custom toolchain, which does not exist. The third case surprised me: a file with only `components = ["rustfmt"]` and no `channel` was accepted without complaint, and `rustc --version` printed the default stable compiler. The book requires at least one property and does not require `channel`; a file like that does not pin anything, so it is probably a mistake. Include `channel`.

There is also an older file name, `rust-toolchain`, with no extension. The book says if both are present "the latter is used for backwards compatibility", and that a legacy format containing only a toolchain name is supported in the extensionless file and not in `rust-toolchain.toml`. New projects should use the `.toml` file.

## 3.9.6 Try it yourself

1. Write a `rust-toolchain.toml` that pins `stable` with `clippy` and `rustfmt`. What does that pin, and what does it fail to pin?
2. In a pinned project, `cargo +beta build` is run by a teammate. Which compiler builds it, and why?
3. A CI job runs `cargo build` as its first step on a clean image that has `rustup` but no toolchains, in a folder with the 1.84.0 pin. What happens, and what would you do differently?
4. Why should `Cargo.lock` be committed alongside the toolchain file, according to the rustup book?

**Solutions.**

1. `channel = "stable"` pins the channel, which moves every six weeks, so it ensures everyone has the same components and a stable compiler, and does not ensure everyone has the same version. For a repeatable build you pin a version, `channel = "1.84.0"`, or a dated nightly. A moving channel is useful when the point is only to guarantee the components or targets.
2. The beta compiler. The `+beta` shorthand is first in the order and beats the file, as `+nightly` did in my run.
3. With this `rustup`, the first command auto-installs the pinned toolchain and prints the deprecation warnings, as in section 3.9.2, so the job would work today and rely on a behavior flagged as likely to change. Add an explicit `rustup install` step first, or `rustup toolchain install 1.84.0 --profile minimal`, so the job's behavior does not depend on auto-installation.
4. A pinned compiler fixes one half of what a build depends on, and the lock file fixes the other half, the exact versions of the dependencies. The book says this avoids "potential compatibility issues with dependencies".

## Closing thought

A repository that says which compiler it needs makes "it builds on my machine" mean something. The pin is shared, the overrides are private, and `rustup show` tells you which one won.

Next, a related promise a library makes to its users: the oldest compiler it will still build with.

## Sources

- [The rustup book, Overrides](https://rust-lang.github.io/rustup/overrides.html): the toolchain file, its format and keys, the lookup order, directory overrides, and the advice to check the file in with `Cargo.lock`.
- [The rustup book, Toolchains](https://rust-lang.github.io/rustup/concepts/toolchains.html): the form of toolchain names and channel dates.
- [rust-lang/rustup issue 4836](https://github.com/rust-lang/rustup/issues/4836): "Auto-installation of the active toolchain gets triggered too eagerly", the issue named in the warning (title read; I did not read the discussion).

All commands ran with `rustup` 1.29.3 on Ubuntu 24.04 in a scratch install. The auto-installation warnings are the exact text of that version and may change in later releases, since the warning itself says the behavior is deprecated. Paths in the output are shortened with `...`. The "no `[toolchain]` header" error is shortened to its first lines. The new compiler lint and the team's red build are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
