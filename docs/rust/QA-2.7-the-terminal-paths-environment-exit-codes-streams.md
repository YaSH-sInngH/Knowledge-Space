# 2.7 The Terminal: Paths, Environment Variables, Exit Codes, stdin / stdout / stderr

The ingest team's first Rust tool, `ingest-check`, works on a laptop and misbehaves in three different ways everywhere else. In CI it cannot find a file that is in the repository. Given a glob, it sees one file instead of three. A variable set in the shell seems not to exist. Its complaints are printed, yet the CI step stays green, and another team's `wc -l` counts its error messages as data.

Every one of those is the terminal doing something before or around the program, so this section teaches the terminal's side of the contract: what a process is handed when it starts, and what it hands back when it ends. It is split into two pages, because each half has its own experiments and the second builds the tool.

## The two pages

| Page | The question | What it covers |
|---|---|---|
| [2.7.1](QA-2.7.1-paths-arguments-and-environment-variables.md) | "What was the program given?" | Working directory and relative paths, how the shell turns a command line into arguments (globs, quotes, tilde), the environment table and `export`, `PATH` and the "command not found" status |
| [2.7.2](QA-2.7.2-standard-streams-and-exit-codes.md) | "What did the program say, and did it work?" | The three streams, building `ingest-check` in pieces, exit codes and their conventions (0, 1, 2, 101, 126, 127, 128+N), redirection, pipes, and the broken-pipe failure |

## How they connect

The first page is the input half and the second page is the output half of one picture. A process starts with a working directory, a list of arguments, an environment, and three open streams. It ends with an exit status.

```text
   shell --starts--> process
     cwd, argv, environment, stdin
                        |
                        +--> stdout   (results)
                        +--> stderr   (messages)
                        +--> exit status  (0 = success)
```

Earlier sections supply the underlying facts. Arguments and environment values are bytes that may not be valid text, which is the boundary of section 2.3. A child process receives a copy of its parent's environment and cannot change the parent's, which is the separate-address-space rule of section 2.4. Several of the exit statuses in the table on the second page came from experiments in sections 2.1 to 2.6, including the 134 of a stack overflow and the 127 of a missing shared library.

## What the pages assume

A shell with bash-style syntax on Linux, and Rust syntax explained at first use: `match`, `Result` and `Option` appear in small amounts on the second page and are developed properly in Chapters 16, 17 and 22. All outputs came from `rustc` 1.99.1 and bash on one Linux machine.

Section 2.8 covers the last tool in this chapter that is not Rust: Git, which Cargo uses to fetch some dependencies.

## Sources

- [stdin(3), Linux manual page](https://man7.org/linux/man-pages/man3/stdin.3.html): the three standard streams.
- [The Bash Reference Manual, Exit Status](https://www.gnu.org/software/bash/manual/html_node/Exit-Status.html): the conventions for exit statuses.

The two pages carry their own sources and verification dates. The CI job and the tool's reported problems are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
