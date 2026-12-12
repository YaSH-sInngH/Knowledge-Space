# Chapter 2: Prerequisites: The Computer Under Your Code

Chapter 1 ended with a promise: Rust's rules about ownership and borrowing are the answer to the 3 a.m. crash of the ingest service. The rules are stated in terms of things a Python programmer has never had to name, such as where a value lives, what a pointer is, who frees a block of memory, and what "copy" means when the value owns a buffer elsewhere. A reader who meets "ownership" without those ideas can recite the rules and still not see what they protect.

This chapter supplies the ideas. It follows the same small team and the same ingest service, and each section answers a question the service raises: what the number in the crash report was, why a 10-byte record occupies 24, why a customer named Zoë appears as `ZoÃ«`, how a worker can wait on a slow backend without stopping everything, why a binary built on one machine fails on another, and why a CI job misreads its inputs. There is no Rust syntax to learn first. Where a program is shown, it is explained at first use, and the experiments are there to make the machine visible.

## The pages, in reading order

Each page is a complete lesson, and the scenario carries from one to the next. They are numbered as in the [roadmap](README.md).

| Page | What it settles |
|---|---|
| [2.1 Memory: stack vs heap, addresses, pointers, alignment](QA-2.1-memory-stack-vs-heap-addresses-pointers-alignment.md) | What the number in a crash report is, where a value's memory comes from, and why a record's size is not the sum of its fields (three sub-pages, below) |
| [2.2 Value vs reference; copying vs sharing](QA-2.2-value-vs-reference-copying-vs-sharing.md) | Why one worker's edit changed everyone's list in Python, and how Rust makes the same choice explicit |
| [2.3 Text: bytes, ASCII, Unicode, UTF-8](QA-2.3-text-bytes-ascii-unicode-utf-8.md) | Why a name garbles, what "length" can mean, and how to cut a string without cutting a character (four sub-pages, below) |
| [2.4 Processes, threads, blocking vs non-blocking I/O](QA-2.4-processes-threads-blocking-vs-non-blocking-io.md) | What a worker does while it waits, and what each way of overlapping waits costs (three sub-pages, below) |
| [2.5 Compiling vs interpreting; ahead-of-time compilation; linking](QA-2.5-compiling-vs-interpreting-linking.md) | What it means that Rust is compiled, and why a finished executable can still be missing something (two sub-pages, below) |
| [2.6 Target platforms and target triples](QA-2.6-target-platforms-and-target-triples.md) | Why an executable built on one machine will not run on another, and how Rust names machines |
| [2.7 The terminal: paths, environment variables, exit codes, streams](QA-2.7-the-terminal-paths-environment-exit-codes-streams.md) | What a program is handed when it starts and what it returns, with a small command-line tool built along the way (two sub-pages, below) |
| [2.8 Version control basics with Git](QA-2.8-version-control-basics-with-git.md) | What Git records, how branches and merges work, and how Cargo uses commit hashes (two sub-pages, below) |
| [2.9 How to learn Rust: read errors slowly, type the code, let the compiler teach](QA-2.9-how-to-learn-rust.md) | How to read a compiler error as a document, and how errors point at what to study next |

Five sections are large enough that each is split under the roadmap's rule against compressing a long section. The parent page of each gives the map, and the sub-pages carry the full explanations:

- 2.1: [2.1.1 bytes, addresses, pointers](QA-2.1.1-bytes-addresses-and-pointers.md), [2.1.2 the stack and the heap](QA-2.1.2-the-stack-and-the-heap.md), [2.1.3 alignment and padding](QA-2.1.3-alignment-and-padding.md).
- 2.3: [2.3.1 bytes, ASCII and the encoding problem](QA-2.3.1-bytes-ascii-and-the-encoding-problem.md), [2.3.2 Unicode and encoding forms](QA-2.3.2-unicode-code-points-and-encoding-forms.md), [2.3.3 UTF-8, byte by byte](QA-2.3.3-utf-8-byte-by-byte.md), [2.3.4 strings in Python and Rust](QA-2.3.4-strings-in-python-and-rust-length-indexing-truncation.md).
- 2.4: [2.4.1 processes and threads](QA-2.4.1-processes-and-threads.md), [2.4.2 blocking I/O](QA-2.4.2-blocking-io-and-the-cost-of-waiting.md), [2.4.3 non-blocking I/O](QA-2.4.3-non-blocking-io-and-readiness.md).
- 2.5: [2.5.1 interpreting and compiling](QA-2.5.1-interpreting-and-compiling.md), [2.5.2 linking](QA-2.5.2-linking-static-and-dynamic.md).
- 2.7: [2.7.1 paths, arguments, environment](QA-2.7.1-paths-arguments-and-environment-variables.md), [2.7.2 streams and exit codes](QA-2.7.2-standard-streams-and-exit-codes.md).
- 2.8: [2.8.1 snapshots and history](QA-2.8.1-git-commits-the-index-and-history.md), [2.8.2 branches, merging, remotes and Cargo](QA-2.8.2-git-branches-merging-remotes-and-cargo.md).

## How the pages connect

The chapter has three movements.

The first, sections 2.1 and 2.2, is the memory model. It builds from bytes and addresses to the stack and the heap, shows why a value's size includes padding the programmer never wrote, and then asks what it means to copy a value versus share it. Two ideas from these pages come back repeatedly later: a `String` is a small value on the stack that points at a block on the heap, and a pointer to a block must not outlive the block.

The second, sections 2.3 and 2.4, is about two things programs do all day: handle text and wait. Text is bytes plus an agreement, and the agreement has layers that are easy to confuse. Waiting costs a thread, or a design that avoids one, and an event loop must never block. Neither topic is specific to Rust, and both are the source of problems that Rust's types and async model are built to handle.

The third, sections 2.5 to 2.9, is about the environment around the code: how source becomes an executable and what that executable needs, which machine it was built for, what the terminal hands a program and what it expects back, how history is recorded, and how to read the compiler's feedback. These pages are the setting for the next chapters, where you install the toolchain and start using Cargo.

## What carries forward

The chapter is meant to be used, so here is where its ideas return.

| Idea from this chapter | Where it matters later |
|---|---|
| Stack, heap, and the `String` as pointer, length and capacity (2.1) | Ownership and borrowing, Chapters 12 and 13; `Box`, Chapter 34 |
| A pointer must not outlive its block (2.1.1, 2.1.2) | References and lifetimes, Chapters 13 and 25 |
| Copy vs move vs share (2.2) | Ownership, Chapter 12; `Rc` and `Arc`, Chapter 36 |
| Bytes, code points, UTF-8 (2.3) | Strings in depth, Chapter 21 |
| Threads, GIL contrast, shared memory (2.4.1) | Concurrency and `Send`/`Sync`, Chapters 40 to 46 |
| Blocking vs non-blocking, event loops (2.4.2, 2.4.3) | Async Rust, Chapters 47 to 56 |
| Compiling, linking, targets (2.5, 2.6) | Installing the toolchain and Cargo, Chapters 3 and 4 |
| Exit codes and streams (2.7) | Command-line tools, Chapters 5 and 33 |
| Git and lock files (2.8) | Cargo dependencies and reproducible builds |
| Reading compiler errors (2.9) | Diagnostics in depth, Chapter 6 |

## Prerequisites and conventions

The chapter assumes you have written code before, and it uses Python as the reference point for comparisons, since the roadmap is written for Python backend and GenAI engineers. No Rust knowledge is assumed. A few constructs appear in small amounts before their chapters, such as `match`, `Option` and `Result` in the command-line tool of 2.7.2, and each is explained where it first appears.

Every page ends with a Sources section and a verification date. The experiments were run on one x86-64 Linux machine, with Rust 1.99.1 or 1.100.1 (edition 2024), CPython 3.12.3, `gcc` 13.3.0, Git 2.43.0 and bash, and each page says which tool produced which output. Most pages ran on 1.99.1, the toolchain installed on that machine, although the current stable release at verification time was 1.100.1; sections 2.6 and 2.8.2 used 1.100.1 in a scratch toolchain, and compiler messages can differ slightly between the two. Many results are properties of that machine, such as the direction the stack grows, the exact addresses, the timings and the file sizes, and the pages say so where it matters. Measurements are reported as found, including a corrected one: the thread experiment of 2.4.2 was first run in a way that never held all threads alive at once, and the page says so. The ingest service, its team and its failures are a hypothetical scenario, and each page marks which events were reproduced with a real program.

The programs behind the experiments are collected in [code/ch2](code/ch2/README.md), with the commands needed to rerun them. Several pages show only the key lines of a program, and the companion files hold the complete versions.

The numbers in the roadmap are permanent identifiers, so the page for section 2.4 stays 2.4 even if material moves around it, and links between pages use them.

## Where to go next

Chapter 3 installs the toolchain: `rustup`, the compiler, Cargo, and the targets from section 2.6, with the channels of section 1.6 in mind. Chapters 1 and 2 need nothing installed and can be followed by reading; from Chapter 3 on, you will want a terminal open.

## Sources

- [The Rust Programming Language, 4.1 What Is Ownership?](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html): the chapter's anchor, that ownership exists mainly to manage heap data.
- [The Rust Reference, Type layout](https://doc.rust-lang.org/reference/type-layout.html): the layout rules behind section 2.1.3.
- The individual pages above, each of which carries its own sources.

This index summarizes the pages linked above and was written after they were. It makes no new factual claims beyond what they establish.

Verified on: 2026-12-12
