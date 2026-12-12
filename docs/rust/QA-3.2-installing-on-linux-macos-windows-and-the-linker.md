# 3.2 Installing on Linux, macOS, and Windows; the Linker Requirement

The ingest team's CI runs in a container built from a minimal Ubuntu image. A platform engineer adds the `rustup` install line to the image's build, runs it, and sees "Rust is installed now. Great!" In the next step the job runs `cargo build`, and it fails with an error that has nothing to do with the team's code: `linker 'cc' not found`. The compiler installed correctly and the program is fine. What is missing is a different program that Rust relies on and does not ship.

This section explains that dependency. It also lists what each of the three main operating systems needs before `rustup` is useful, and says honestly which of them I could test. The experiments ran on Ubuntu 24.04 with `rustc` 1.100.1 from the scratch install of [section 3.1](QA-3.1-rustup-the-installer-and-toolchain-manager.md). I did not have a macOS or Windows machine, so everything below about those two systems comes from the official documentation and is not something I ran.

## 3.2.1 What each system needs

The command for Linux and macOS is the one from section 3.1.2: `curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh`, which the Rust Book describes as downloading "a script" that starts installing `rustup`, "which installs the latest stable version of Rust". It adds a second requirement on the same page:

> "You will also need a linker, which is a program that Rust uses to join its compiled outputs into one file. It is likely you already have one. If you get linker errors, you should install a C compiler, which will typically include a linker."

The Book also says why a C compiler is worth having even if a linker is already present: "some common Rust packages depend on C code and will need a C compiler." For each system it gives the route. On macOS, run `xcode-select --install`. On Linux, "install GCC or Clang, according to their distribution's documentation", and on Ubuntu the `build-essential` package does it.

Windows is different. The Book says that on Windows you go to the project's install page, and "at some point in the installation, you'll be prompted to install Visual Studio. This provides a linker and the native libraries needed to compile programs." The rustup book's page on this explains it: "To compile programs into an exe file, Rust requires a linker, libraries and Windows API import libraries. For msvc targets these can be acquired through Visual Studio." On Windows the default build of `rustup` is `rustup-init.exe` for the `x86_64-pc-windows-msvc` or `aarch64-pc-windows-msvc` target, the triples of section 2.6. The page also notes a licensing detail worth passing to the team: the automatic install uses the Visual Studio Community edition, which "is free for individuals, academic and open source use, but not for other uses, such as in proprietary enterprise software", and it suggests asking your organization which edition applies. The same page offers a `winget` command for installing the needed components, and it says Visual Studio 2017 and later are supported.

All three share the shape that matters: `rustup` brings the Rust parts, and the machine must supply a linker. The next two sections show why, and what happens without one.

## 3.2.2 Why Rust needs somebody else's linker

[Section 2.5.2](QA-2.5.2-linking-static-and-dynamic.md) showed that compiling produces object files with holes in them, and that a linker fills the holes and writes the executable. `rustc` does the compiling itself. For linking it calls a program already on the system. I asked `rustc` to print what it runs, with `--print link-args`. The output is one long line; these are the arguments that matter:

```text
"cc"
"hello.hello.7b3d00984777dab-cgu.0.rcgu.o"
"hello.amg78tty455kmy5tao0hd2rad.rcgu.o"
"-Wl,--as-needed"
"-lgcc_s"
"-lc"
"-o"
"hello"
```

The first word is `cc`, the C compiler. `rustc` is using it as the linker driver: it hands over its two object files (the `.o` names), asks the C library and a support library to be linked (`-lc`, `-lgcc_s`; a library named `foo` is requested as `-lfoo`), and names the output `hello` with `-o`. That is the dynamic linking of section 2.5.2 in action: `libc.so.6` and `libgcc_s.so.1` were the needed libraries of our hello-world. The `-Wl,--as-needed` argument passes an option on to the real linker, `ld`, which `cc` invokes in turn. So `cc` is a middleman, and Rust's choice to use it means any machine with a working C toolchain already has what Rust needs.

## 3.2.3 What it looks like when the linker is missing

To reproduce the CI failure without a second machine, I made a shell in which `rustc` was available but `cc` was not, by giving it a `PATH` containing only a link to `rustc`. On my machine `which cc` printed `/usr/bin/cc`, so the experiment had to hide it. The same program, `hello.rs`, compiled normally with the full `PATH` and failed with the hidden one:

```text
error: linker `cc` not found
  |
  = note: No such file or directory (os error 2)

error: aborting due to 1 previous error
```

That is the container's error, and the message is accurate. It names the program that was not found, `cc`, and the reason, "No such file or directory" from the operating system, which is the same `os error 2` we saw for a missing file in section 2.7. The remedy is to install a C toolchain in the image, such as the `build-essential` package on Ubuntu or a package that provides `cc`. For a Docker-style image build, that means adding the package to the same step that installs `rustup`.

The linker is also a setting, not only a fact about the machine. The `rustc` codegen option `-C linker=` names the program to use. I tried it with `gcc`, which worked and produced a running program, and with a name that does not exist:

```text
$ rustc -C linker=gcc hello.rs -o h2 && ./h2
host: a.example
$ rustc -C linker=no-such-linker hello.rs -o h3
error: linker `no-such-linker` not found
  |
  = note: No such file or directory (os error 2)
```

A team that wants faster links or a cross-compilation linker (the missing piece in section 2.6.3) sets this option, normally through Cargo configuration (the Cargo Book documents a `target.<tuple>.linker` setting), which later chapters cover. For installation, the point is that Rust asks for "a linker" and the name `cc` is only the default on this platform.

## 3.2.4 Other ways to install, and checking that it worked

`rustup` is the recommended route, and it is not the only one. The rustup book's page on other methods says that on Unix you run the `curl ... | sh` command, and shows how to pass arguments through the script, such as `sh -s -- --no-modify-path` or `sh -s -- --default-toolchain none`. It also covers using a package manager, with a caution: "the rustup project is not maintaining any package mentioned in this section", so problems go to the package's maintainers. We saw a system package for the compiler itself in section 3.1.1 and why it did not fit.

To check an install, the Book says to open a shell and enter `rustc --version`, and promises output in the form `rustc x.y.z (abcabcabc yyyy-mm-dd)`. My scratch install printed `rustc 1.100.1 (20ddd0171 2026-11-25)`. If the command is not found, the Book's troubleshooting advice is to "check that Rust is in your `%PATH%` system variable" (on Linux and macOS, `$PATH`). The rustup book says that the tools go in `$HOME/.cargo/bin` and that this directory "will be in your `$PATH`", so after a fresh install you may need to open a new terminal. My run used `--no-modify-path`, so `rustc` was not found until I added the scratch `bin` directory to `PATH` by hand, the same fix.

For CI images, the rustup book recommends a two-step form: first install `rustup` with no toolchain, `curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- --default-toolchain none -y`, and then install exactly the toolchain and components the job needs with `rustup toolchain install`, which is the pattern section 3.9 develops for pinning.

## 3.2.5 Try it yourself

1. On Linux with no C compiler installed, predict the first error from `cargo build` or `rustc hello.rs`. Which package would you install on Ubuntu?
2. What does `rustc hello.rs --print link-args` tell you, and which word in the output names the program that does the linking?
3. A teammate on Windows installs `rustup-init.exe`, accepts the automatic Visual Studio install, and later asks whether the company must buy something. What does the rustup book say about this, and what is the safe first step?
4. You want to use `gcc` instead of `cc` as the linker for one build. Give the command.

**Solutions.**

1. `error: linker `cc` not found`, with the note `No such file or directory (os error 2)`. Install `build-essential`, as the Rust Book suggests for Ubuntu, or any package that provides `cc`. I reproduced the error by hiding `cc` from the `PATH`, and I did not remove the package.
2. It prints the command line `rustc` hands to the linker, including the object files, the libraries and the output name. The first word, `"cc"`, names the program doing the linking.
3. The rustup book says the Community edition "is free for individuals, academic and open source use, but not for other uses, such as in proprietary enterprise software", and that users should ask their organisation which edition is right. The safe first step is to ask the organization before installing the Community edition on a work machine, or to use a Visual Studio license the company already has.
4. `rustc -C linker=gcc hello.rs -o h2`, which I ran and which printed the program's output. With Cargo, the same setting is made in configuration files, a topic for a later chapter.

## Closing thought

`rustup` supplies the Rust compiler and its standard libraries, and the operating system supplies the linker. When an installation "succeeds" and the first build fails with a missing `cc`, nothing is broken: the two halves of the toolchain have simply not met yet.

Next, keeping the compiler current and moving between channels.

## Sources

- [The Rust Programming Language, 1.1 Installation](https://doc.rust-lang.org/book/ch01-01-installation.html): the install command, the linker explanation, the macOS and Linux instructions, Windows and Visual Studio, and the `rustc --version` check with its troubleshooting advice.
- [The rustup book, MSVC prerequisites](https://rust-lang.github.io/rustup/installation/windows-msvc.html): what Rust needs to link on Windows, the automatic install, the licensing note and `winget`.
- [The rustup book, Other installation methods](https://rust-lang.github.io/rustup/installation/other.html): the Unix script and its arguments, the Windows installers, and the note about unmaintained package-manager packages.
- [The rustup book, Installation](https://rust-lang.github.io/rustup/installation/index.html): where the proxies are installed, `PATH`, and the two-phase CI install.
- [The rustc book, Codegen options: `linker`](https://doc.rust-lang.org/rustc/codegen-options/index.html): the `-C linker` option.
- [The Cargo Book, Configuration](https://doc.rust-lang.org/cargo/reference/config.html): the `target.<tuple>.linker` setting.

All commands and outputs ran on Ubuntu 24.04 with Rust 1.100.1, with `cc` hidden by an altered `PATH` for the failure case. The macOS and Windows statements come from the Rust Book and the rustup book as read on the verification date and were not run by me. The platform engineer and the CI container are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
