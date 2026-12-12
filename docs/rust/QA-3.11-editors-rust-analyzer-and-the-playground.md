# 3.11 Editors: VS Code with `rust-analyzer`, Other Editors, and the Rust Playground

Two engineers on the ingest team review the same function. One of them uses VS Code and the other uses Neovim. A third, who is evaluating whether Rust is worth learning, would rather not install anything yet. Each wants the same few things while reading code: click a function call and land on its definition, hover over a variable and see its type, get a squiggle under a mistake before running the compiler. In a language where types carry as much information as Rust's, those answers are a large part of how you read code.

All three can have them, and the mechanism is the same for the first two. This section explains where the editor's understanding of Rust comes from, shows the conversation between an editor and `rust-analyzer` as it actually happens, and then covers the Playground, which needs no installation. The experiments used `rust-analyzer` 1.100.1, installed as a component in the scratch `rustup` install of [section 3.1](QA-3.1-rustup-the-installer-and-toolchain-manager.md), on Ubuntu 24.04. I could not run a graphical editor, so everything about VS Code and other editors comes from their documentation.

## 3.11.1 Why editors need a server

Teaching an editor to understand a language is a lot of work, and without a shared design it would have to be repeated for each editor. The Language Server Protocol overview states the problem and the solution: "Implementing support for features like autocomplete, goto definition, or documentation on hover for a programming language is a significant effort. Traditionally this work must be repeated for each development tool." The idea of a **language server** is "to provide the language-specific smarts inside a server that can communicate with development tooling over a protocol". The editor becomes a thin client; the server understands the language.

For Rust, the server is `rust-analyzer`, the component from [section 3.5](QA-3.5-components.md). Its manual describes it as "a language server that provides IDE functionality for writing Rust programs", usable "with any editor that supports the Language Server Protocol (VS Code, Vim, Emacs, Zed, etc)", with features that include "go-to-definition, find-all-references, refactorings and code completion", "integrated formatting (with rustfmt) and integrated diagnostics (with rustc and clippy)". That last phrase connects to the other components: the editor's squiggles come from the same compiler and linter you run on the command line. The manual's configuration page says the default command for diagnostics is `check`, so the editor runs `cargo check` in the background.

## 3.11.2 The conversation, seen directly

To make the protocol concrete, I played the editor's part with a short Python script. I started `rust-analyzer` as a child process in the small `ingest-check`-like project from section 3.5, sent it the opening message, `initialize`, and printed what it said about itself. Messages are JSON, each preceded by a `Content-Length` header, sent over the process's standard input and output, which is why section 2.7's streams are the right picture: the editor and the server talk through a pipe. The reply:

```text
serverInfo: {'name': 'rust-analyzer', 'version': '1.100.1 (20ddd01 2026-11-25)'}
completionProvider           yes
definitionProvider           yes
referencesProvider           yes
hoverProvider                yes
renameProvider               yes
documentFormattingProvider   yes
codeActionProvider           yes
number of capability entries: 27
```

The server reports its version, which equals the compiler's release, and a list of **capabilities**: the requests it can answer. Each name is a feature the editor can switch on. Then I did what an editor does when you hover or press F12. I sent the file's text with a `textDocument/didOpen` notification, and asked two questions about the call `count_hosts(&lines)` on line 17: where is that function defined, and what is it? The first reply, shortened:

```text
cursor at line 17 column 27 ->
  [{"uri": "file:///.../comp/src/main.rs",
    "range": {"start": {"line": 0, "character": 3},
              "end":   {"line": 0, "character": 14}}}]
```

That is "go to definition": a file, and a range that starts at line 0, character 3 and ends at character 14. Counting from zero as the protocol does, that is line 1, columns 4 to 14, the name `count_hosts` in `fn count_hosts(...)`. The second reply, to the hover request:

```text
hover: {"kind": "plaintext",
        "value": "comp\n\nfn count_hosts(lines: &Vec<String>) -> usize"}
```

The text is what a tooltip shows: the crate name, `comp`, and the function's signature. No part of this is specific to VS Code. Any editor that speaks the protocol sends the same requests, which is the point of it. The first definition request came back empty while the server was still loading the project, so my script retried until it got an answer; a real editor shows a "loading" indicator for the same reason.

## 3.11.3 VS Code and the others

For VS Code, the manual says: "This is the best supported editor at the moment," and the plugin "is maintained in tree", meaning in the `rust-analyzer` repository. The extension, `rust-lang.rust-analyzer` on the Marketplace, "bundles a copy of the `rust-analyzer` binary" for VS Code users, as the installation page puts it, and updates itself. The manual warns about one conflict: "the plugin may cause conflicts with the previous official Rust plugin", which is no longer maintained and "should be uninstalled". For other editors you install the binary and configure the editor. The manual's "other editors" page covers them, starting with Emacs (through the LSP clients Eglot or LSP Mode) and Vim and Neovim (through client plugins such as `coc-rust-analyzer`), and it says plainly that "`rust-analyzer` works with any editor that supports the Language Server Protocol." My own run supports that claim in the narrow sense: a plain Python script was enough of an editor to get definitions and hover text.

Two requirements from the installation page are worth knowing. First, `rust-analyzer` needs the standard library's source, and "will attempt to install the standard library source code automatically", or you add it yourself with `rustup component add rust-src`, which is the `rust-src` of section 3.5. Second, the manual warns about toolchain overrides: "Only the latest stable standard library source is officially supported for use with `rust-analyzer`. If you are using an older toolchain or have an override set, `rust-analyzer` may fail to understand the Rust source." For a project pinned to an old toolchain, as in section 3.9, it suggests setting `RUSTUP_TOOLCHAIN` to `stable` for the server only, through the editor's `rust-analyzer.server.extraEnv` setting. This is a reminder that the editor's compiler and your project's compiler need not be the same, and the editor may disagree with `cargo build` for reasons in this list.

## 3.11.4 The Rust Playground

The third engineer needs none of this. The Rust Playground is a web page where you type Rust and run it. Its repository describes what it offers: it "allows you to experiment with Rust before you install it locally, or in any other case where you might not have the compiler available." It can compile "in debug or release mode against the current stable, beta, or nightly version of Rust", which are the channels of section 3.3. The "top 100 popular crates (ranked by all-time downloads)" and the crates of the Rust Cookbook are available. It runs `rustfmt` and Clippy on your code, and shows "the LLVM IR, assembly, or Rust MIR" for it, the stages of section 2.5.1. Code can be saved to a GitHub Gist and shared by link. That makes it the standard way to put a minimal example in a bug report or a question.

Its limits are stated in the same README. The compiler runs in a container with "no network connection between the compiler container and the outside world", and the memory and the total time are limited. A program that makes a web request, or that needs a crate outside the list, cannot run there. And since sharing means saving to a Gist, anything you paste is stored on a third-party service: do not paste secrets or proprietary code, and cut an example down to the smallest program that shows the problem before sharing it. I did not run a program on the Playground, since that would have sent code to a public service, and I took its behavior from its README.

## 3.11.5 Try it yourself

1. Which component must be installed for `rust-analyzer` to understand calls into the standard library, and which `rustup` command adds it?
2. In my JSON reply, go-to-definition returned `line: 0, character: 3`. Which line and column would an editor display, and why?
3. A teammate says the editor shows an error that `cargo build` does not. Give two reasons from this section.
4. When should a snippet go to the Playground, and when should it not?

**Solutions.**

1. `rust-src`, added with `rustup component add rust-src`. The installation page says `rust-analyzer` tries to install it automatically, and the section 3.5 experiment showed it takes 83 MB.
2. Line 1, column 4. The protocol counts lines and characters from zero, and editors show them from one. The characters 3 to 14 are the eleven letters of `count_hosts` after `fn ` (three characters).
3. The editor's server may use a different toolchain than the project: the manual warns that an override or an older toolchain can make it misread the standard library source. And its diagnostics come from running `cargo check` with its own settings, which can differ from the command you run (`rust-analyzer.check.command` is configurable, default `check`).
4. Use it for a small, self-contained example with only the standard library or a popular crate, to test an idea or share it. Do not use it for code that makes network calls, needs a crate outside the list, or contains private or proprietary material.

## Closing thought

An editor that understands Rust is a program you can talk to, and the conversation is a short exchange of JSON over a pipe. The same server serves any editor that can send it a message, and the Playground serves anyone with a browser.

That finishes the chapter's tour of the toolchain. Chapter 4 uses it to write, build and run a first program.

## Sources

- [rust-analyzer manual: Introduction, Installation, VS Code, Other Editors and Configuration](https://rust-analyzer.github.io/book/): what the server does, the `rust-src` requirement and the toolchain-override warning, the VS Code extension, other editors, and the default `check` command.
- [Language Server Protocol overview](https://microsoft.github.io/language-server-protocol/overviews/lsp/overview/): the reason a language server exists.
- [rust-lang/rust-playground README](https://github.com/rust-lang/rust-playground): the Playground's features and resource limits.
- [The rustup book, Components](https://rust-lang.github.io/rustup/concepts/components.html): `rust-analyzer` and `rust-src` as components.

The protocol exchange was run by me with `rust-analyzer` 1.100.1 from the scratch install, using a short Python script (included in this chapter's companion code) that spoke the protocol over the server's standard input and output. The server's capability list and the results are shortened as shown. VS Code and other editors were not run; their descriptions come from the manual as read on the verification date, and Playground behavior comes from its README. The three engineers are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
