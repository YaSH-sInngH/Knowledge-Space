# 2.5 Compiling vs Interpreting; Ahead-of-Time Compilation; Linking (Static vs Dynamic)

The ingest team will ship its first Rust service next month. The platform engineer who runs deployments asks two questions. "For Python I copy the source and the interpreter runs it. What do I copy for Rust?" And, after a first test: "I copied the executable into a minimal container and it says it can't find a shared library. You said it was compiled."

Both questions point at the same gap, which is the path from a line of source to an operation the processor performs, and from several compiled pieces to one file you can run. This section covers that path in two pages. It is split because each half has its own experiments and its own failure mode, and the rules of this roadmap forbid compressing a long section.

## The two pages

| Page | The question | What it shows |
|---|---|---|
| [2.5.1](QA-2.5.1-interpreting-and-compiling.md) | "What does it mean for Rust to be compiled and Python interpreted?" | Machine code as bytes, CPython bytecode with `dis`, the Rust compiler's stages from MIR to object code for one four-byte function, and what each approach trades |
| [2.5.2](QA-2.5.2-linking-static-and-dynamic.md) | "Why does a finished executable still say it is missing something?" | Symbols and relocations, static and dynamic linking in C, Python's shared-object extension modules, Rust's defaults and `crt-static`, file sizes, and glibc versions |

## How they connect

The first page ends with an object file, four bytes of machine code that cannot run by itself. The second begins there: the object file has a hole where it calls other code, and linking is how the hole gets filled. Between them they explain what a Rust build produces and what it needs on the machine where it runs.

```text
   source --(rustc)--> object files --(linker)--> executable
                                                     |
                          static: library code copied in
                          dynamic: found at startup, by name
```

The previous sections supply the vocabulary. The addresses that relocations fill in are the addresses of section 2.1.1. The C extension that crashed in section 1.1 is the same kind of shared object that the second page loads from Python, and the cost of the interpreter that the first page measures is the same gap that section 1.3 measured for the stats job.

## What the pages assume

Nothing about Rust beyond what earlier sections of this chapter explained. The C snippets are a few lines and are explained as they appear. All outputs came from a single x86-64 Linux machine with `rustc` 1.99.1, `gcc` 13.3.0 and CPython 3.12.3; file sizes and generated code vary with the toolchain, which each page says where it matters.

Section 2.6 asks what the "x86-64 Linux" in those sentences means: the target platform an executable is built for, and the names the toolchain gives to targets.

## Sources

- [The Rust Reference, Linkage](https://doc.rust-lang.org/reference/linkage.html): the linking model used by `rustc`, developed on page 2.5.2.
- [The Rust Compiler Development Guide, The MIR](https://rustc-dev-guide.rust-lang.org/mir/index.html): the intermediate form on page 2.5.1.

The two pages carry their own sources and verification dates. The deployment questions are a hypothetical scenario that continues the ingest service of section 1.1.

Verified on: 2026-12-12
