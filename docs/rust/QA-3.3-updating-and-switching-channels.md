# 3.3 `rustup update stable`; Switching Channels with `rustup default beta` and `nightly`

Three engineers on the ingest team need three different compilers by the end of the week. One wants the newest stable, which is what the service ships with. One owns the CI job that builds with beta, to catch regressions before they reach stable ([section 1.6](QA-1.6-release-channels-stable-beta-nightly.md)). One wants to try a nightly-only feature on a branch. And the legacy parser crate still builds only on Rust 1.84.0. They share one laptop image, and nobody wants to reinstall anything each time they switch.

[Section 3.1](QA-3.1-rustup-the-installer-and-toolchain-manager.md) showed that `rustup` sits in front of the compilers. This section uses it: installing several toolchains side by side, updating them, and choosing between them, three different ways, each for a different job. All commands ran in the scratch install from section 3.1, with `rustup` 1.29.3, on Ubuntu 24.04. I installed three more toolchains beside stable, all with the minimal profile: beta, nightly, and the old 1.84.0.

## 3.3.1 Updating stable

Stable is the channel `rustup` installs unless you say otherwise. The rustup book states it: "`rustup` uses the stable channel by default, which represents the latest release of Rust. Stable publishes new releases every six weeks. When a new version of Rust is released, simply type `rustup update`." That one command updates every installed toolchain that follows a channel, and, by default, `rustup` itself. I ran it on a machine that was already current, and it reports that nothing changed:

```text
$ rustup update
  stable-x86_64-unknown-linux-gnu unchanged - rustc 1.100.1 (20ddd0171 2026-11-25)
   beta-x86_64-unknown-linux-gnu unchanged - rustc 1.101.0-beta.5 (a9eafdc71 2026-12-04)
nightly-x86_64-unknown-linux-gnu unchanged - rustc 1.102.0-nightly (cb1dc3302 2026-12-11)

info: checking for self-update (current version: 1.29.3)
```

(A line about cleaning up downloads is omitted, and I have shortened the padding.) Because nothing newer existed, I never saw the "updated" form of the message, which the rustup book shows as `stable updated: rustc 1.7.0 ...` with the old and new version, so what follows about its wording comes from the book and not from my run. To update only one channel, name it: `rustup update stable`. To look without changing anything, there is a separate command:

```text
$ rustup check
stable-x86_64-unknown-linux-gnu - up to date: 1.100.1 (20ddd0171 2026-11-25)
beta-x86_64-unknown-linux-gnu - up to date: 1.101.0-beta.5 (a9eafdc71 2026-12-04)
nightly-x86_64-unknown-linux-gnu - up to date: 1.102.0-nightly (cb1dc3302 2026-12-11)
rustup - up to date : 1.29.3
```

Notice that `rustup` appears as its own line. The tool that manages toolchains is itself versioned and updates itself unless disabled; the book describes an `auto-self-update` setting with the values `enable`, `disable` and `check-only`.

## 3.3.2 Installing the others beside it

Adding a toolchain does not switch to it. I installed three at once:

```text
$ rustup toolchain install beta nightly 1.84.0 --profile minimal
```

and listed what I had:

```text
$ rustup toolchain list
stable-x86_64-unknown-linux-gnu (active, default)
beta-x86_64-unknown-linux-gnu
nightly-x86_64-unknown-linux-gnu
1.84.0-x86_64-unknown-linux-gnu
```

Each toolchain is a separate folder under `RUSTUP_HOME/toolchains`, and a toolchain name has the form the rustup book gives: a channel or version, then optionally a date and a host. `beta` and `nightly` are moving names that point at whatever is current; `1.84.0` is a frozen version. The disk cost is real, because nothing is shared between toolchains. With the minimal profile, the four folders measured:

| Toolchain | What `rustc --version` printed | Size on disk |
|---|---|---:|
| stable | `rustc 1.100.1 (20ddd0171 2026-11-25)` | 607 MB |
| beta | `rustc 1.101.0-beta.5 (a9eafdc71 2026-12-04)` | 582 MB |
| nightly | `rustc 1.102.0-nightly (cb1dc3302 2026-12-11)` | 582 MB |
| 1.84.0 | `rustc 1.84.0 (9fc6b4312 2025-01-07)` | 503 MB |

That is about 2.3 GB for four compilers, and with the default profile, which adds documentation and tools, it would be more. Remove one you no longer need with `rustup toolchain uninstall`.

## 3.3.3 Three ways to choose

The rustup book lists the ways to pick a toolchain, in the order they are consulted: a command-line shorthand such as `cargo +beta`, the `RUSTUP_TOOLCHAIN` environment variable, a directory override set with `rustup override`, a `rust-toolchain.toml` file, and finally the default toolchain, with the rule that "the toolchain is chosen in the order listed above, using the first one that is specified." Section 3.9 covers the directory and file forms. The three that need no project files are all in this section, and each is right for one of our engineers.

**One command, one toolchain.** If the first argument to a proxy begins with `+`, `rustup` reads it as a toolchain name. The person who wants to try nightly for a moment does not need to change anything:

```text
$ rustc --version
rustc 1.100.1 (20ddd0171 2026-11-25)
$ rustc +beta --version
rustc 1.101.0-beta.5 (a9eafdc71 2026-12-04)
$ rustc +nightly --version
rustc 1.102.0-nightly (cb1dc3302 2026-12-11)
$ cargo +1.84.0 --version
cargo 1.84.0 (66221abde 2024-11-19)
```

The plain command still ran stable, because the default was unchanged. The `+` form changes one invocation and leaves no state behind, which makes it the safest way to try something. `rustup run nightly rustc --version` does the same job with a longer spelling, and it also works for programs that are not `rustc` or `cargo`, since it sets up the environment for whatever command follows.

**A shell session or script.** The `RUSTUP_TOOLCHAIN` environment variable applies to everything run in that environment, which suits a CI job. I set it for one command and asked what was active:

```text
$ RUSTUP_TOOLCHAIN=nightly rustup show
active toolchain
----------------
name: nightly-x86_64-unknown-linux-gnu
active because: overridden by environment variable RUSTUP_TOOLCHAIN
```

The "active because" line is how you find out who made the decision. Section 2.7.1 showed that environment variables are inherited by child processes, so a variable set in a CI job's configuration reaches every `cargo` the job runs.

**The machine's default.** `rustup default` changes what runs when nothing else says otherwise. I switched to beta:

```text
$ rustup default beta
info: default toolchain set to beta-x86_64-unknown-linux-gnu

  beta-x86_64-unknown-linux-gnu unchanged - rustc 1.101.0-beta.5 (a9eafdc71 2026-12-04)

$ rustc --version
rustc 1.101.0-beta.5 (a9eafdc71 2026-12-04)
```

Now a plain `rustc` and `cargo` run beta everywhere, until `rustup default stable` switches back. The state is stored in `settings.toml` from section 3.1.3, so it survives new terminals. The CI engineer's job sets this, or the environment variable, on its build machine and nothing else.

## 3.3.4 Care with nightly

Nightly is built every night, and the rustup book warns that the pipeline is not perfect: "Nightly toolchains may fail to build, so for any given date and target platform there may not be a toolchain available. Furthermore, nightly builds may be published with missing non-default components (such as `clippy`)." When you ask for nightly, `rustup` checks whether a component you need is missing, and, the book says, "if it is missing, rustup will automatically search for an older release that contains the required components." The book also shows how to change that: `--force` installs the newest regardless, a different `--profile` avoids the missing component, and `--allow-downgrade`, with a named component such as `--component clippy`, makes the older-release search explicit. That last form is the book's recipe for CI: `rustup toolchain install nightly --allow-downgrade --profile minimal --component clippy`. I did not run it, since I did not need clippy from nightly.

Two practical conclusions follow. For ordinary work, keep stable as the default and use `+nightly` for the one command that needs it, because a nightly default means your whole machine moves with a daily build. And when a feature must come from nightly (section 1.7 followed one), pin the exact date as the book describes with names like `nightly-2014-12-18`, so that the compiler does not change under you from day to day. The pinning mechanism is the subject of section 3.9.

## 3.3.5 Try it yourself

1. After `rustup default beta`, what do `rustc --version`, `rustc +stable --version` and `rustup show` print? Predict, then run.
2. You export `RUSTUP_TOOLCHAIN=1.84.0` in a terminal that has beta as its default, and run `cargo +nightly --version`. Which toolchain answers, and why?
3. Four toolchains take about 2.3 GB. Name two ways to lower that, and one thing that does not help.
4. `rustup update` prints `unchanged` for stable. What does that tell you about the time since the last release, and what does it not tell you?

**Solutions.**

1. `rustc --version` printed `rustc 1.101.0-beta.5 ...`, because the default is now beta. `rustc +stable --version` should print the stable compiler, 1.100.1 in my install, because the `+` form outranks the default; I ran the `+beta` and `+nightly` forms against a stable default but not this exact pair. `rustup show active-toolchain` printed `beta-x86_64-unknown-linux-gnu (default)` for the active toolchain.
2. The nightly one answers. The command-line `+` shorthand is first in the order the rustup book lists, so it beats the environment variable, which beats the default. I demonstrated the environment variable against the default and the `+` form against the default, and I did not run this combination, which relies on the book's stated order.
3. Use the `minimal` profile, which is what these folders used, and uninstall toolchains you do not need with `rustup toolchain uninstall`. Updating does not help, since each toolchain is complete by itself and nothing is shared between them.
4. It tells you that the channel has no newer release than the one installed, so you are current. It does not tell you that the version is recent: the message looked the same in my run for stable 1.100.1, beta 1.101.0-beta.5 and a nightly dated the day before.

## Closing thought

Installing a toolchain and choosing a toolchain are separate acts. `rustup` lets you install as many as the disk allows and decide per command, per shell, or per machine which one answers, and its `show` command tells you which rule made the decision.

Next, keeping the whole installation healthy: updating `rustup` itself, uninstalling, and what to do when it misbehaves.

## Sources

- [The rustup book, Basic usage: Keeping Rust up to date](https://rust-lang.github.io/rustup/basics.html): `rustup update`, the stable default and six-week cadence, and keeping `rustup` itself up to date, including `auto-self-update`.
- [The rustup book, Channels](https://rust-lang.github.io/rustup/concepts/channels.html): installing and switching to beta and nightly, nightly availability, `--force`, `--profile`, `--allow-downgrade`.
- [The rustup book, Overrides](https://rust-lang.github.io/rustup/overrides.html): the `+toolchain` shorthand, `RUSTUP_TOOLCHAIN`, and the order in which the ways of choosing a toolchain are consulted.
- [The rustup book, Toolchains](https://rust-lang.github.io/rustup/concepts/toolchains.html): the toolchain name format, including dates and host.

All commands ran with `rustup` 1.29.3 on Ubuntu 24.04 in a scratch install, on 2026-12-12, so the versions shown (stable 1.100.1, beta 1.101.0-beta.5, nightly 1.102.0-nightly dated 2026-12-11) are those of that day. The `rustup update` example that updates something is from the rustup book and was not run by me. Lines of `rustup` output are shown at their original width, so a few exceed the usual diagram limit. The three engineers and the legacy parser crate are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
