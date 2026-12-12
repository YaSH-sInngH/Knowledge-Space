# 3.1 `rustup`: The Recommended Installer and Toolchain Manager

A new engineer joins the ingest team on Monday and is told to "get Rust installed." On a laptop running Ubuntu 24.04, the quickest route looks like `sudo apt install rustc cargo`. It works, and it installs a compiler. Then the engineer opens the team's `README` and finds three requirements: the code needs a feature from a recent release, CI builds with the beta channel to catch problems early (section 1.6), and one library is pinned to an older compiler until a migration finishes. A system package gives them one compiler, chosen by the distribution, and no way to switch between the three.

This section looks at the tool the Rust project recommends instead, `rustup`. We install it, look at what it puts on disk, and find out why the programs it installs are not quite what they appear to be. Everything below was run with `rustup` installed into a scratch directory so that the machine's own toolchain stayed untouched; the install used the official script, with options described in section 3.1.2.

## 3.1.1 Why not the system package?

I asked the package manager what it would install, without installing anything:

```text
$ apt-cache policy rustc
rustc:
  Installed: (none)
  Candidate: 1.75.0+dfsg0ubuntu1-0ubuntu7.4
```

The machine runs Ubuntu 24.04.2 LTS, and the distribution's compiler is Rust 1.75.0. The current stable release at the time of this verification was 1.100.1 ([section 1.7](QA-1.7-the-release-train.md) explains the six-week rhythm that produces a new minor version that often). The package manager offers that one version, and I did not look into how often the distribution updates it. A language that adds features every six weeks and expects projects to follow it is easier to use from a tool that tracks the release train directly. The package also provides no way to pick beta or nightly, to install a second version beside it, or to add the standard library for another target (section 2.6).

The Rust Book's installation page makes the project's position plain: "We'll download Rust through `rustup`, a command line tool for managing Rust versions and associated tools." The rustup book describes what it is for: it "installs The Rust Programming Language from the official release channels, enabling you to easily switch between stable, beta, and nightly compilers and keep them updated."

## 3.1.2 What the installer does

The Book gives the command for Linux and macOS:

```text
$ curl --proto '=https' --tlsv1.2 https://sh.rustup.rs -sSf | sh
```

Read it from left to right. `curl` downloads a web page. `--proto '=https'` restricts curl to the HTTPS protocol, and `--tlsv1.2` requires TLS 1.2 or newer, so the script cannot be fetched over a plain, unencrypted connection. `-sSf` means silent, but show errors, and fail on server errors. The `|` hands the downloaded text to `sh`, which runs it. That last step deserves caution, because it runs code from the internet; the project's own page recommends it, and you can instead save the script and read it before running it. I did that. The script is about 930 lines long and describes itself in a comment as "just a little script that can be downloaded from the internet to install rustup. It just does platform detection, downloads the installer and runs it." The installer proper is a separate program, `rustup-init`, that the script downloads for your platform.

I ran the script with options that kept everything inside a scratch folder. Two environment variables decide where `rustup` puts things. The rustup book says that `RUSTUP_HOME` "sets the root rustup folder, which is used for storing installed toolchains and configuration options", and that `CARGO_HOME` "contains cache files used by cargo". The defaults are `~/.rustup` and `~/.cargo`. The options after the script's name are passed on to `rustup-init`: `-y` skips the interactive questions, `--no-modify-path` stops it from editing your shell's startup files, `--profile minimal` chooses a small set of components (section 3.1.4), and `--default-toolchain stable` names the toolchain to install:

```text
$ RUSTUP_HOME=$PWD/rh CARGO_HOME=$PWD/ch \
    sh rustup-init.sh -y --no-modify-path --profile minimal --default-toolchain stable
info: downloading installer
info: profile set to minimal
info: default host tuple is x86_64-unknown-linux-gnu
info: syncing channel updates for stable-x86_64-unknown-linux-gnu
info: latest update on 2026-11-27 for version 1.100.1 (20ddd0171 2026-11-25)
info: downloading 3 components
info: default toolchain set to stable-x86_64-unknown-linux-gnu

  stable-x86_64-unknown-linux-gnu installed - rustc 1.100.1 (20ddd0171 2026-11-25)

Rust is installed now. Great!
```

(The command was one line in my run; it is wrapped here, and I removed some output lines about shell setup.) Read the messages as the installer's plan. It detected the **host**, the platform it runs on, as `x86_64-unknown-linux-gnu`, a target triple from section 2.6. It asked the Rust servers for the latest stable release, found 1.100.1, and downloaded three components, which are the three the minimal profile names. Then it set that toolchain as the default. The final message notes that it did not change `PATH`, because of `--no-modify-path`, and says how to do it by hand. An ordinary install without that option edits your shell's startup file so that new terminals find the tools.

## 3.1.3 What is on disk, and why the tools are proxies

Two folders appeared. `RUSTUP_HOME` holds the real compilers, one folder per installed toolchain, plus a small settings file. `settings.toml` recorded the choices just made:

```text
version = "12"
default_toolchain = "stable-x86_64-unknown-linux-gnu"
profile = "minimal"
```

The stable toolchain's folder took 600 MB on disk, with the usual `bin`, `lib`, `libexec`, `share` and `etc` directories inside, and its `bin` held only `cargo`, `rustc`, `rustdoc` and the three debugger wrappers `rust-gdb`, `rust-gdbgui` and `rust-lldb`. `CARGO_HOME/bin` holds the commands you type. Listing it showed something unexpected:

```text
$ ls -l ch/bin
cargo -> rustup
cargo-clippy -> rustup
rustc -> rustup
rustdoc -> rustup
rustfmt -> rustup
rustup
...
```

Every name, except `rustup` itself, is a symbolic link to the one file `rustup`, which was about 21 MB. When you type `rustc`, you are running `rustup`, and it works out which real compiler you meant. The rustup book calls these wrappers **proxies**: "These are called proxies and represent commands which are provided by the various components." Its concepts page explains the idea: "`rustup` is a toolchain multiplexer. It installs and manages many Rust toolchains and presents them all through a single set of tools", and "this is similar to Ruby's `rbenv`, Python's `pyenv`, or Node's `nvm`." If you have used `pyenv`, you have seen this design: the `python3` on your `PATH` is a shim that picks an interpreter according to settings.

`rustup` can tell you which real file a proxy would run:

```text
$ rustup which rustc
.../rh/toolchains/stable-x86_64-unknown-linux-gnu/bin/rustc
$ rustc --version
rustc 1.100.1 (20ddd0171 2026-11-25)
```

and `rustup show` summarizes the state, naming the installed toolchains and why one is active: here, "active because: it's the default toolchain". The reason line matters because there are other reasons a toolchain can be active, such as a directory override or a file in the project, which sections 3.3 and 3.9 cover. The proxy asks the same question each time it runs, "which toolchain applies here?", and then runs that toolchain's tool.

That mechanism also explains an error message you will meet. In the minimal profile, `rustfmt` is a proxy that exists but whose component is missing:

```text
$ rustfmt --version
error: 'rustfmt' is not installed for the toolchain 'stable-x86_64-unknown-linux-gnu'.
help: run `rustup component add rustfmt` to install it
```

The proxy is there, because the list of proxies is fixed, and the real `rustfmt` is not. I ran the suggested command, which took under three seconds, and `rustfmt --version` then printed `rustfmt 1.11.0-stable (20ddd01716 2026-11-25)`. Components get a full page in section 3.5.

## 3.1.4 Profiles in one paragraph

The option `--profile minimal` chose a **profile**, a named group of components. The rustup book lists three. The `minimal` profile includes "as few components as possible to get a working compiler (`rustc`, `rust-std`, and `cargo`)", and the book recommends it "in CI". The `default` profile adds `rust-docs`, `rustfmt` and `clippy`, and is what you get when you do not ask for anything else, so it is the right choice on a developer laptop. The `complete` profile has everything, and the book says it "should never be used". I used `minimal` only because the experiments needed a small download; a normal install would take `default`.

## 3.1.5 Try it yourself

1. After installing, list your `CARGO_HOME/bin`. Which entry is the real program, and what is every other entry? How would you confirm it?
2. Where does the compiler that `rustc` runs actually live? Give the command that prints it.
3. With the minimal profile, predict what `cargo fmt` and `cargo clippy` print. Then run them.
4. You want to install on a shared CI image without touching anyone's shell configuration, and keep the install in a folder you can delete. Which two environment variables and which option do you use?

**Solutions.**

1. The real program is `rustup`, about 21 MB in my run. Every other entry is a symbolic link to it; `ls -l` printed `cargo -> rustup` and so on, and the symlink size column shows six bytes, the length of the name `rustup`.
2. Inside `RUSTUP_HOME/toolchains/<toolchain name>/bin`. `rustup which rustc` prints the exact path; mine ended in `toolchains/stable-x86_64-unknown-linux-gnu/bin/rustc`.
3. Each fails with a message that the component is not installed for the toolchain, naming `rustup component add` as the fix. I ran the equivalent for `rustfmt` and saw exactly that message. For `cargo clippy` I did not run it; the same proxy mechanism applies, since `cargo-clippy` appeared in the proxy list.
4. Set `RUSTUP_HOME` and `CARGO_HOME` to folders you own, and pass `--no-modify-path` to the installer, as in the run above. Deleting the two folders then removes everything. (The installer also offers `rustup self uninstall` for a normal install, which the rustup book names as the way to remove it completely.)

## Closing thought

`rustup` is not the compiler; it is a switchboard in front of many compilers, and the `rustc` you type is a link to it. That single indirection is what lets one machine run stable, beta and a pinned older version without conflict, which is what the next sections exploit.

Next, the practical details of installing on each operating system, and the C linker that Rust still needs.

## Sources

- [The Rust Programming Language, 1.1 Installation](https://doc.rust-lang.org/book/ch01-01-installation.html): the `curl ... | sh` command, that `rustup` is recommended, and the linker requirement.
- [The rustup book, Introduction](https://rust-lang.github.io/rustup/index.html): what `rustup` is for.
- [The rustup book, Installation](https://rust-lang.github.io/rustup/installation/index.html): the install location of the proxies, `CARGO_HOME` and `RUSTUP_HOME`, and `rustup self uninstall`.
- [The rustup book, Concepts](https://rust-lang.github.io/rustup/concepts/index.html), [Proxies](https://rust-lang.github.io/rustup/concepts/proxies.html) and [Profiles](https://rust-lang.github.io/rustup/concepts/profiles.html): the multiplexer idea and the `pyenv` comparison, the fixed list of proxies, and the three profiles.

The installer script and all outputs came from a run on Ubuntu 24.04.2 on x86-64, installing rustup into a scratch directory with the stable toolchain, Rust 1.100.1; `apt-cache policy` was read on the same machine. The 600 MB figure is the size of that one toolchain folder with the minimal profile. The new engineer and the ingest team's three requirements are a hypothetical scenario that continues from section 1.1. The installer prints more lines than shown, including instructions for your shell, which I left out. Lines of `rustup` output are shown at their original width, so a few exceed the usual diagram limit.

Verified on: 2026-12-12
