# 3.4 Updating, Uninstalling, and Troubleshooting

Three months after the ingest team's laptops were set up, two things go wrong in the same week. One engineer types `rustc --version` and gets `1.75.0`, while the engineer at the next desk gets `1.100.1`, on the same operating system image. Another engineer leaves the project and wants to give back a loaner laptop with the toolchain gone, and nobody is sure what "gone" should include. Both problems have the same cause: a toolchain installation is a set of files and a few lines in shell startup files, and the team never learned what they were.

This section covers the three maintenance jobs: updating the installation, removing it cleanly, and diagnosing the handful of problems that account for most trouble. The experiments used a scratch install of `rustup` 1.29.3 on Ubuntu 24.04. For the install-and-uninstall pair I gave the installer a pretend home directory, containing a few small dotfiles, so that the real shell configuration on the machine was never at risk, and I checked afterwards that the real `.profile` and `.bashrc` still had their old modification dates.

## 3.4.1 Updating

[Section 3.3](QA-3.3-updating-and-switching-channels.md) covered `rustup update` and `rustup check`. Two details matter for maintenance. First, `rustup` updates itself as well: running `rustup update` prints `info: checking for self-update`, and the command `rustup self update` does that step alone. In my run it reported `rustup unchanged - 1.29.3`. Second, the book says automatic self-update can be controlled: the `auto-self-update` setting takes `enable`, `disable` or `check-only`. A team that wants a pinned `rustup` in its CI images, as it pins the compiler, sets `disable`.

Updating never changes which toolchain is the default. If `rustup update` finds a newer stable, it replaces the stable toolchain's files and stable stays the default. An engineer who finds an old version after an update should check the next two subsections before assuming the update failed.

## 3.4.2 What the installer changed, and what uninstalling removes

Before we can say what "gone" means, we need to know what was added. A normal install, run without `--no-modify-path`, does three things. It creates two folders, `~/.rustup` and `~/.cargo`, whose roles section 3.1 explained. It puts the proxies in `~/.cargo/bin`. And it edits shell startup files, so that new terminals have that directory on the `PATH`. I watched the third step with a pretend home folder containing three files: `.profile`, `.bashrc`, and `.zshenv`, each with one comment line. I ran the installer with `HOME` pointing at that folder, and then looked at the files:

```text
## .profile                         ## .bashrc
# my profile                        # my bashrc
. "$HOME/.cargo/env"                . "$HOME/.cargo/env"

## .zshenv
# my zshenv
```

The installer appended one line, `. "$HOME/.cargo/env"`, to `.profile` and `.bashrc` and left `.zshenv` alone, presumably because that machine's setup did not use zsh; I did not investigate how it picks files. The line runs a small script, which section 3.1 showed adds the `bin` directory to the front of `PATH` if it is not there already. (The installer also complained that `$HOME` differed from the home directory the operating system reports, `you may be using sudo`. That message came from my pretend-home trick, and it is also what you would see if you really ran the installer with `sudo`.)

The way to remove the install is the one command the rustup book names: "you can completely remove it from your system by running `rustup self uninstall`." I ran it with `-y` to skip the confirmation question:

```text
$ rustup self uninstall -y
info: removing toolchains
info: removing rustup home
info: removing cargo home
info: removing rustup binaries
info: rustup is uninstalled
```

Afterwards, the pretend home contained only `.bashrc`, `.profile` and `.zshenv`: the `.rustup` and `.cargo` folders were gone, and the added line had been removed from `.profile` and `.bashrc`, which were back to their one comment line each. So "gone" means three things, all handled by one command: the toolchains, the tool itself, and the shell configuration lines. The caveat is that it removes only what `rustup` installed. Projects' `target/` build folders and any `cargo install`ed programs sit beside your code or in `~/.cargo/bin`, which the uninstall removes, so programs you installed with `cargo install` are removed too, which is worth knowing before you run it. (The rustup book says `cargo install` puts programs in the same `bin` directory as the proxies, and my uninstall run printed `removing cargo home`.)

To remove only one toolchain and keep the rest, use `rustup toolchain uninstall`. I removed `1.84.0` that way:

```text
$ rustup toolchain uninstall 1.84.0
info: uninstalling toolchain 1.84.0-x86_64-unknown-linux-gnu
info: toolchain 1.84.0-x86_64-unknown-linux-gnu uninstalled
```

and `rustup toolchain list` then showed the other three.

## 3.4.3 A short list of problems, with their causes

Most installation trouble comes from four causes. Each can be reproduced and each tells you what to look at.

**`rustc` is "not found" after a successful install.** The shell does not have `~/.cargo/bin` on its `PATH`. The Rust Book says to check that Rust is in your `PATH` variable, and the rustup book adds that you may need a new shell, since the startup file runs only when a shell starts. In the pretend-home install, the new line was in `.profile`, but a terminal that was already open had not read it. Fix: open a new terminal, or run the line the installer prints, `. "$HOME/.cargo/env"`.

**Rustup is installed, but no toolchain is chosen.** In a fresh scratch install with no default toolchain, the proxies exist and refuse to guess:

```text
error: rustup could not choose a version of rustc to run, because one wasn't
specified explicitly, and no default is configured.
help: run 'rustup default stable' to download the latest stable release of
Rust and set it as your default toolchain.
```

That is what an install with `--default-toolchain none` produces until you install and select something, which is the intended state for a CI image that installs a specific toolchain in a later step.

**A different `rustc` answers.** This is the first engineer's `1.75.0`. Two programs both called `rustc` can be on the `PATH`, and the shell runs the first one it finds. A distribution package, from section 3.1.1, installs one in `/usr/bin`, and `rustup` installs another in `~/.cargo/bin`. I simulated it with a stand-in script named `rustc` that prints an old version, and put it in different positions on the `PATH`. `which -a rustc` lists every match, in the order the shell would try them:

```text
$ PATH=old:ch/bin:...    $ rustc --version
rustc 1.75.0 (stand-in for a distro package)
$ which -a rustc
.../old/rustc
.../ch/bin/rustc

$ PATH=ch/bin:old:...    $ rustc --version
rustc 1.100.1 (20ddd0171 2026-11-25)
```

Same two programs, opposite order, different answers. The fix is to put `~/.cargo/bin` first, which is what the installed `env` script does: its comment reads "Prepending path in case a system-installed rustc needs to be overridden". If a shell startup file adds something later, the order can flip. The command `which -a rustc` finds it, and `rustup which rustc` tells you where `rustup`'s own `rustc` is, for comparison.

**A tool exists but says its component is missing.** Section 3.1.3 showed `error: 'rustfmt' is not installed for the toolchain ...`, with the fix `rustup component add rustfmt`. The proxy list is fixed and the components are optional, so a minimal install produces this message for any tool beyond `rustc`, `cargo` and `rustdoc`.

When none of these explains the problem, `rustup show` gives the state in one screen: the home folder, the installed toolchains, which is active and why, and the installed targets. Include its output in any question you ask a colleague.

## 3.4.4 Try it yourself

1. You install `rustup` with the default options in a terminal and immediately type `rustc --version` in the same terminal. It says "command not found". Give the likely reason and two fixes.
2. Run `which -a rustc` on your machine. What would it show if a distribution package and `rustup` were both installed, and what decides which one runs?
3. After `rustup self uninstall`, what is left on disk that the command did not create? Name one place to look.
4. Your CI image uses `--default-toolchain none`. What is the first error a job gets if its first step is `cargo build`, and what is the fix?

**Solutions.**

1. The terminal started before the install changed the `PATH`, so it has not read the startup file that now contains `. "$HOME/.cargo/env"`. Fix: open a new terminal, or run that line in the current one. The installer prints the same instruction when it finishes (the "To configure your current shell" text in section 3.1.2).
2. It prints every `rustc` on the `PATH`, in order, for example `/usr/bin/rustc` and `~/.cargo/bin/rustc`. The shell runs the first, so the order of directories in the `PATH` decides. I showed this with a stand-in script in two orders and got `1.75.0` and `1.100.1`.
3. Your own project folders, with their `target/` build directories, are untouched, since `rustup` did not create them. In the pretend home, the uninstall removed the two home folders and the one line the installer had added to each startup file, and left the comment lines I had written; I did not test files edited by other tools.
4. The `rustup could not choose a version of rustc to run` error shown above, from the `cargo` proxy. The fix is a step that installs a toolchain first, for example `rustup toolchain install stable --profile minimal`, and sets it as the default or names it with `+stable`.

## Closing thought

Almost everything that goes wrong with a Rust install is one of four things: the `PATH`, the missing default, a second `rustc` in front, or an optional component that was never added. `rustup show` and `which -a rustc` answer most of those in seconds.

Next, the components that live inside a toolchain, the formatter, the linter, the language server and a few more, and how to add them.

## Sources

- [The rustup book, Installation](https://rust-lang.github.io/rustup/installation/index.html): where the tools go and `PATH`, `rustup self uninstall`, and `CARGO_HOME` and `RUSTUP_HOME`.
- [The rustup book, Basic usage: Keeping Rust up to date](https://rust-lang.github.io/rustup/basics.html): `rustup update`, `rustup self update` and the `auto-self-update` setting.
- [The rustup book, Concepts: Proxies](https://rust-lang.github.io/rustup/concepts/proxies.html): the fixed proxy list behind the "not installed for the toolchain" message.
- [The Rust Programming Language, 1.1 Installation: Troubleshooting](https://doc.rust-lang.org/book/ch01-01-installation.html): checking `rustc --version` and the `PATH`.

The install, uninstall and update commands ran with `rustup` 1.29.3 on Ubuntu 24.04 in scratch folders, with a pretend home directory for the shell-file experiment. The `rustc 1.75.0` conflict was simulated with a script I wrote, because I did not install a distribution package. The "no default is configured" message was captured earlier in this session from an empty scratch install. Which startup files the installer edits can depend on the shell setup and `rustup` version, and I only observed the result on this machine. Lines of `rustup` output are shown at their original width, so a few exceed the usual diagram limit. The two-line `rustup` error was wrapped by me; the real message is a single long line. The engineers and the loaner laptop are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
