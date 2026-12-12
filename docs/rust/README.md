# Rust: The Complete Learning Roadmap

# Table of Contents (Basic to Advanced)

---

Rust has a reputation for being hard, and the reputation is half earned. The syntax is not the hard part. The hard part is learning to think in terms of ownership, and nearly everything else in the language leans on that one idea. This roadmap is ordered so that each chapter earns the next one: you meet a problem, you meet the feature that solves it, and only then do you meet the feature built on top of that.

Nothing was cut for being "too advanced" or "too easy." Chapter contents follow the official books' own tables of contents (each chapter carries an **Anchor** line naming the source so you can cross-check), and everything that changed in the language up to the current stable release is folded into the chapter where it belongs.

## Snapshot (verified 2026-12-10)

| Item | Value |
|---|---|
| Latest stable release | Rust 1.100.1 (2026-11-27); 1.100.0 shipped 2026-11-12 |
| Current edition | Rust 2024 (stabilized in 1.85.0, 2025-02-20) |
| Editions that exist | 2015, 2018, 2021, 2024 |
| Release rhythm | A new minor version roughly every six weeks, with occasional `.1` patch releases |
| First stable release | Rust 1.0, 2015-05-15 |

## The Learning Path

```text
0 Orient -> 1 Basics -> 2 Data -> 3 Abstraction -> 4 Quality
                                                      |
   +--------------------------------------------------+
   v
5 Memory -> 6 Threads -> 7 Async -> 8 Dyn/Design -> 9 Advanced
                                                      |
   +--------------------------------------------------+
   v
10 Nomicon -> 11 Cargo/Ecosystem -> 12 Compiler/Editions
                                          |
   +--------------------------------------+
   v
13 Performance -> 14 Domains -> 15 Capstones -> 16 Q-Banks
```

---

## PART 0: Orientation and Tooling

*Level: Foundation. Goal: a working toolchain, a first program, and the habit of reading compiler messages.*

### [Chapter 1: What Rust Is, and Why It Exists](QA-1-what-rust-is-and-why-it-exists.md)

*Anchor: The Rust Programming Language, Foreword and Introduction; Edition Guide, "What are editions?"*

- [1.1 The three goals: safety, speed, concurrency](QA-1.1-the-three-goals-safety-speed-concurrency.md)
- [1.2 No garbage collector, and what that buys and costs](QA-1.2-no-garbage-collector-what-it-buys-and-costs.md)
- [1.3 Zero-cost abstractions: high-level code, low-level control](QA-1.3-zero-cost-abstractions.md)
- [1.4 Who Rust is for, and who this roadmap is for](QA-1.4-who-rust-is-for-and-who-this-roadmap-is-for.md)
- [1.5 Stability without stagnation: the promise made at Rust 1.0](QA-1.5-stability-without-stagnation.md)
- [1.6 Release channels: stable, beta, nightly](QA-1.6-release-channels-stable-beta-nightly.md)
- [1.7 The release train: how a feature travels from nightly to stable](QA-1.7-the-release-train.md)
- [1.8 Editions: opt-in changes that would otherwise break old code](QA-1.8-editions.md)
- [1.9 How crates from different editions interoperate](QA-1.9-how-crates-from-different-editions-interoperate.md)
- [1.10 The Rust Project: teams, RFCs, annual project goals, code of conduct](QA-1.10-the-rust-project.md)
- [1.11 A map of the official documentation (Book, Reference, standard library docs, Cargo Book, rustc Book, rustdoc Book, Edition Guide, Rustonomicon, Async Book, Embedded Book, Rust by Example, Performance Book, API Guidelines) and what question each one answers](QA-1.11-a-map-of-the-official-documentation.md)
  - [1.11.1 Documents for learning: the book, Rust by Example, Rustlings](QA-1.11.1-learning-resources.md)
  - [1.11.2 Documents for exact answers: the Reference, standard library docs, Edition Guide, compiler error index](QA-1.11.2-lookup-resources.md)
  - [1.11.3 Documents for the tools: Cargo Book, rustc Book, rustdoc Book](QA-1.11.3-tool-manuals.md)
  - [1.11.4 Documents for going deeper: Rustonomicon, Async Book, Embedded Book, Performance Book, API Guidelines, Unstable Book](QA-1.11.4-deep-dive-guides.md)

### [Chapter 2: Prerequisites: The Computer Under Your Code](QA-2-prerequisites-the-computer-under-your-code.md)

*Anchor: language-agnostic groundwork this roadmap adds, because ownership makes no sense without it.*

- [2.1 Memory: stack vs heap, addresses, pointers, alignment](QA-2.1-memory-stack-vs-heap-addresses-pointers-alignment.md)
  - [2.1.1 Bytes, addresses, and pointers](QA-2.1.1-bytes-addresses-and-pointers.md)
  - [2.1.2 The stack and the heap](QA-2.1.2-the-stack-and-the-heap.md)
  - [2.1.3 Alignment and padding](QA-2.1.3-alignment-and-padding.md)
- [2.2 Value vs reference; copying vs sharing](QA-2.2-value-vs-reference-copying-vs-sharing.md)
- [2.3 Text: bytes, ASCII, Unicode, UTF-8](QA-2.3-text-bytes-ascii-unicode-utf-8.md)
  - [2.3.1 Bytes, ASCII, and the encoding problem](QA-2.3.1-bytes-ascii-and-the-encoding-problem.md)
  - [2.3.2 Unicode: code points, characters, and encoding forms](QA-2.3.2-unicode-code-points-and-encoding-forms.md)
  - [2.3.3 UTF-8, byte by byte](QA-2.3.3-utf-8-byte-by-byte.md)
  - [2.3.4 Strings in Python and Rust: length, indexing, truncation](QA-2.3.4-strings-in-python-and-rust-length-indexing-truncation.md)
- [2.4 Processes, threads, blocking vs non-blocking I/O](QA-2.4-processes-threads-blocking-vs-non-blocking-io.md)
  - [2.4.1 Processes and threads](QA-2.4.1-processes-and-threads.md)
  - [2.4.2 Blocking I/O and the cost of waiting](QA-2.4.2-blocking-io-and-the-cost-of-waiting.md)
  - [2.4.3 Non-blocking I/O and readiness](QA-2.4.3-non-blocking-io-and-readiness.md)
- [2.5 Compiling vs interpreting; ahead-of-time compilation; linking (static vs dynamic)](QA-2.5-compiling-vs-interpreting-linking.md)
  - [2.5.1 Interpreting and compiling: from source to instructions](QA-2.5.1-interpreting-and-compiling.md)
  - [2.5.2 Linking: static and dynamic](QA-2.5.2-linking-static-and-dynamic.md)
- [2.6 Target platforms and target triples](QA-2.6-target-platforms-and-target-triples.md)
- [2.7 The terminal: paths, environment variables, exit codes, stdin / stdout / stderr](QA-2.7-the-terminal-paths-environment-exit-codes-streams.md)
  - [2.7.1 Paths, arguments, and environment variables](QA-2.7.1-paths-arguments-and-environment-variables.md)
  - [2.7.2 Standard streams and exit codes](QA-2.7.2-standard-streams-and-exit-codes.md)
- [2.8 Version control basics with Git (Cargo fetches dependencies from Git hosts too)](QA-2.8-version-control-basics-with-git.md)
  - [2.8.1 Git, part one: snapshots, the index, and history](QA-2.8.1-git-commits-the-index-and-history.md)
  - [2.8.2 Git, part two: branches, merging, remotes, and Cargo](QA-2.8.2-git-branches-merging-remotes-and-cargo.md)
- [2.9 How to learn Rust: read errors slowly, type the code, let the compiler teach](QA-2.9-how-to-learn-rust.md)

### [Chapter 3: Installing the Toolchain](QA-3-installing-the-toolchain.md)

*Anchor: The Rust Programming Language, 1.1 Installation; rustc Book, Platform Support and Targets; Cargo Book, 1.1 Installation.*

- [3.1 `rustup`: the recommended installer and toolchain manager](QA-3.1-rustup-the-installer-and-toolchain-manager.md)
- [3.2 Installing on Linux, macOS, Windows; the linker / C toolchain requirement](QA-3.2-installing-on-linux-macos-windows-and-the-linker.md)
- [3.3 `rustup update stable`; switching channels with `rustup default beta` / `nightly`](QA-3.3-updating-and-switching-channels.md)
- [3.4 Updating, uninstalling, troubleshooting](QA-3.4-updating-uninstalling-and-troubleshooting.md)
- [3.5 Components: `rustc`, `cargo`, `rustfmt`, `clippy`, `rust-analyzer`, `rust-src`, Miri](QA-3.5-components.md)
- [3.6 Local documentation: `rustup doc`, `rustup doc --book`](QA-3.6-local-documentation.md)
- [3.7 Targets and cross-compilation; built-in vs custom targets](QA-3.7-targets-and-cross-compilation.md)
- [3.8 Platform tiers and the target tier policy](QA-3.8-platform-tiers-and-the-target-tier-policy.md)
- [3.9 Pinning a project's toolchain with `rust-toolchain.toml`](QA-3.9-pinning-a-toolchain-with-rust-toolchain-toml.md)
- [3.10 Minimum supported Rust version (`rust-version` in `Cargo.toml`)](QA-3.10-minimum-supported-rust-version.md)
- [3.11 Editors: VS Code with rust-analyzer, other rust-analyzer-capable editors; the Rust Playground](QA-3.11-editors-rust-analyzer-and-the-playground.md)

### Chapter 4: Hello, World! and Hello, Cargo!

*Anchor: The Rust Programming Language, 1.2 and 1.3; Cargo Book, 1.2 First Steps with Cargo.*

- 4.1 Project directory, `main.rs`, `fn main`
- 4.2 `println!` is a macro, not a function
- 4.3 Compiling and running with `rustc`; what ahead-of-time compilation means for the output
- 4.4 Formatting conventions and `rustfmt`
- 4.5 Creating a project with `cargo new`; the `--edition` flag; `edition = "2024"` in `Cargo.toml`
- 4.6 Anatomy of `Cargo.toml`: `[package]`, `[dependencies]`
- 4.7 `cargo build`, `cargo run`, `cargo check`
- 4.8 Debug vs release builds (`--release`) and where artifacts land (`target/`)
- 4.9 `Cargo.lock`: what it records and why
- 4.10 Cargo as convention: working on an existing project (`git clone`, `cargo build`)

### Chapter 5: Programming a Guessing Game

*Anchor: The Rust Programming Language, Chapter 2.*

- 5.1 Setting up a new project
- 5.2 Processing a guess: `let`, `mut`, `String::new`, `read_line`, references (`&mut`)
- 5.3 Handling potential failure with `Result` (first look at `expect`)
- 5.4 Printing values with placeholders
- 5.5 Adding a dependency: the `rand` crate, semantic-version ranges, `cargo update`
- 5.6 Generating a secret number
- 5.7 Comparing with `Ordering` and `match`
- 5.8 Shadowing and converting types with `parse`
- 5.9 Looping, `break`, and handling invalid input
- 5.10 The whole program, then what each concept will become in later chapters

### Chapter 6: Reading Documentation and the Compiler

*Anchor: standard library docs ("How to read this documentation"); rustdoc Book, 3 How to read rustdoc output; rustc Book, Lints; Rustlings; Rust by Example.*

- 6.1 Tour of the standard library docs: primitive types, modules, macros, the prelude
- 6.2 Reading a type page: methods, trait implementations, source links, in-doc settings and search
- 6.3 `docs.rs` for third-party crates; `cargo doc --open` for your own
- 6.4 Compiler diagnostics: errors vs warnings, error codes, suggested fixes
- 6.5 Lint levels (allow, warn, deny, forbid) and lint groups
- 6.6 The Playground for quick experiments
- 6.7 Practice companions: Rustlings (small fix-the-code exercises, recommended in parallel with the Book), Rust by Example (runnable examples), and the Brown University interactive edition of the Book (quizzes, highlighting, visualizations)

---

## PART 1: Fundamentals

*Level: Foundation. Goal: the core vocabulary of the language, ending with ownership, Rust's defining idea.*

### Chapter 7: Variables, Mutability, Constants, and Shadowing

*Anchor: The Rust Programming Language, 3.1; Rust by Example, Variable Bindings; Reference, Constant items and Static items.*

- 7.1 Immutable by default; `mut`
- 7.2 Constants (`const`): naming, type annotation, compile-time values
- 7.3 Statics (`static`) and why `static mut` is dangerous
- 7.4 Shadowing vs mutation; shadowing to change type
- 7.5 Declaring first, assigning later; freezing a binding
- 7.6 Scope of a binding
- 7.7 Naming conventions: `snake_case`, `SCREAMING_SNAKE_CASE`, `UpperCamelCase`

### Chapter 8: Scalar Data Types

*Anchor: The Rust Programming Language, 3.2; Reference, Boolean / Numeric / Textual / Never types; Rust by Example, Primitives.*

- 8.1 Static typing and type inference; when annotations are required
- 8.2 Integers: signed and unsigned, 8 to 128 bits, `isize` / `usize`
- 8.3 Integer literals: decimal, hex, octal, binary, byte, type suffixes, underscores
- 8.4 Integer overflow: panic in debug builds, wrapping in release; `wrapping_*`, `checked_*`, `overflowing_*`, `saturating_*`
- 8.5 Floating point: `f32`, `f64`, IEEE 754 behavior, NaN, comparison pitfalls; the experimental `f16` / `f128`; algebraic float methods
- 8.6 Numeric operations: arithmetic, remainder, integer division
- 8.7 Booleans and logical operators
- 8.8 `char`: a Unicode scalar value, not a byte
- 8.9 The unit type `()` and the never type `!` (stable since Rust 1.100)

### Chapter 9: Compound Types and Type Conversion

*Anchor: The Rust Programming Language, 3.2 (compound types); Rust by Example, Types and Conversion; Reference, Tuple types / Array types.*

- 9.1 Tuples: grouping, destructuring, index access, the unit tuple
- 9.2 Arrays `[T; N]`: fixed length, indexing, bounds-check panics
- 9.3 Initializing arrays with repeated values
- 9.4 Casting with `as`: truncation, sign changes, float-to-int saturation
- 9.5 `From` / `Into` and `TryFrom` / `TryInto`
- 9.6 Converting to and from strings: `to_string`, `parse`
- 9.7 Type aliases (`type`)
- 9.8 Type inference in practice and literal types

### Chapter 10: Functions, Comments, and Expressions

*Anchor: The Rust Programming Language, 3.3 and 3.4; Reference, Statements and expressions; Rust by Example, Expressions.*

- 10.1 Defining functions; parameters and required type annotations
- 10.2 Statements vs expressions; the block as an expression; the trailing expression without a semicolon
- 10.3 Return values; early `return`
- 10.4 Functions that never return (`-> !`)
- 10.5 Nested functions; `const fn` (first look)
- 10.6 Function pointers (first look)
- 10.7 Comments: line, block, doc comments (`///`, `//!`) as a preview of Chapter 30

### Chapter 11: Control Flow

*Anchor: The Rust Programming Language, 3.5; Reference, Loop expressions, If expressions, Range expressions.*

- 11.1 `if`, `else if`, `else`; `if` as an expression
- 11.2 Conditions must be `bool`
- 11.3 `loop`, returning a value from `break`
- 11.4 Loop labels for nested loops
- 11.5 `while` loops
- 11.6 `for` loops over collections and ranges; `rev()`; inclusive ranges
- 11.7 `continue`, `break`
- 11.8 The newer `Range*` types in `core::range` (stable since 1.96) and how they differ from the legacy range types

### Chapter 12: Understanding Ownership

*Anchor: The Rust Programming Language, 4.1; Rust by Example, Scoping rules (RAII, Ownership and moves).*

- 12.1 The stack and the heap, revisited through Rust's eyes
- 12.2 The three ownership rules
- 12.3 Variable scope and automatic cleanup
- 12.4 The `String` type vs string literals
- 12.5 Memory and allocation: when a value is dropped
- 12.6 Move semantics: why assignment invalidates the old binding
- 12.7 `clone`: explicit deep copies
- 12.8 Stack-only data and the `Copy` trait
- 12.9 Ownership and functions: passing and returning ownership
- 12.10 Partial moves out of structs and tuples (first look)
- 12.11 RAII: resources freed when their owner goes out of scope

### Chapter 13: References and Borrowing

*Anchor: The Rust Programming Language, 4.2; Rust by Example, Scoping rules (Borrowing, The ref pattern).*

- 13.1 Why pass references instead of ownership
- 13.2 Shared references `&T` and mutable references `&mut T`
- 13.3 The core rule: many readers or one writer, never both
- 13.4 Data races prevented at compile time
- 13.5 Scope of a reference; how the borrow checker ends a borrow early
- 13.6 Dangling references and why Rust rejects them
- 13.7 Reborrowing
- 13.8 Mutable aliasing errors and how to restructure code to fix them

### Chapter 14: The Slice Type

*Anchor: The Rust Programming Language, 4.3; Reference, Slice types; standard library docs for the `slice` and `str` primitives.*

- 14.1 Why indices into a collection go stale, and what slices fix
- 14.2 String slices `&str`; range syntax; UTF-8 character-boundary panics
- 14.3 String literals are slices
- 14.4 `&str` as a function parameter vs `&String`
- 14.5 Other slices: `&[T]` and `&mut [T]`
- 14.6 Slice methods worth knowing early: `windows`, `chunks`, `split_at`, `get`, `first`, `last`
- 14.7 Newer slice APIs: `array_windows` (1.94), `as_chunks` (1.88), `get_disjoint_mut` (1.86), `trim_prefix` / `trim_suffix` (1.100)
- 14.8 Dynamically sized types: why a slice is always behind a pointer

---

## PART 2: Structuring Data and Code

*Level: Foundation to Intermediate. Goal: model real problems with structs, enums, patterns, modules, and collections.*

### Chapter 15: Structs

*Anchor: The Rust Programming Language, Chapter 5 (5.1 Defining and Instantiating Structs, 5.2 An Example Program Using Structs, 5.3 Methods); Reference, Structs and Struct expressions.*

- 15.1 Defining and instantiating structs; field access
- 15.2 Field init shorthand; struct update syntax (and how it moves fields)
- 15.3 Tuple structs and unit-like structs
- 15.4 Ownership of struct data; why fields usually own their data
- 15.5 An example program: refactoring from loose variables, to tuples, to a struct
- 15.6 Printing structs: `#[derive(Debug)]`, `{:?}`, `{:#?}`, the `dbg!` macro
- 15.7 Methods: `impl` blocks, `&self`, `&mut self`, `self`
- 15.8 Associated functions (constructors such as `new`)
- 15.9 Multiple `impl` blocks
- 15.10 The newtype idiom (a tuple struct wrapping one value)

### Chapter 16: Enums and `Option`

*Anchor: The Rust Programming Language, 6.1; Rust by Example, Custom Types (Enums: use, C-like, linked-list); Reference, Enumerations and Enumerated types.*

- 16.1 Defining an enum; variants and the `::` path
- 16.2 Variants that carry data (tuple-like, struct-like, unit)
- 16.3 Methods on enums
- 16.4 The `Option<T>` enum: how Rust replaces null
- 16.5 Why `Option<T>` and `T` are different types
- 16.6 The common `Option` toolbox: `unwrap`, `expect`, `map`, `and_then`, `or`, `or_else`, `ok_or`, `get_or_insert`, `get_or_insert_with`, `take`
- 16.7 C-like enums, explicit discriminants, `use` for variant names
- 16.8 Test case: a linked list built from enums
- 16.9 Enum memory layout (first look) and why `Option<Box<T>>` is cheap
- 16.10 Unions: what they are and why enums are almost always the better choice

### Chapter 17: `match` and Concise Control Flow

*Anchor: The Rust Programming Language, 6.2 and 6.3; Reference, Match expressions and If expressions.*

- 17.1 The `match` control-flow construct; arms and patterns
- 17.2 Patterns that bind to values
- 17.3 Matching `Option<T>`
- 17.4 Matches are exhaustive
- 17.5 Catch-all patterns and the `_` placeholder
- 17.6 `if let` as shorthand for one pattern; `if let ... else`
- 17.7 `let ... else` for early exits
- 17.8 Let chains: `&&`-chained `let` conditions in `if` and `while` (stable since 1.88, Rust 2024 only)
- 17.9 `if let` guards inside `match` arms (stable since 1.95)
- 17.10 `matches!`, and the `assert_matches!` / `debug_assert_matches!` macros (stable since 1.96)

### Chapter 18: Patterns and Matching in Depth

*Anchor: The Rust Programming Language, Chapter 19 (19.1 All the Places Patterns Can Be Used, 19.2 Refutability, 19.3 Pattern Syntax); Reference, Patterns.*

- 18.1 All the places patterns appear: `match` arms, `if let`, `while let`, `for`, `let`, function parameters
- 18.2 Refutable vs irrefutable patterns, and which places demand which
- 18.3 Matching literals, named variables, multiple patterns with `|`
- 18.4 Matching ranges with `..=`
- 18.5 Destructuring structs, enums, tuples, and nested combinations
- 18.6 Ignoring values: `_`, `_name`, `..`
- 18.7 Match guards (`if` conditions on arms)
- 18.8 `@` bindings
- 18.9 Reference patterns, `ref` / `ref mut`, binding modes and match ergonomics
- 18.10 Slice patterns, rest patterns, path patterns, constant patterns, grouped patterns
- 18.11 Precedence between or-patterns and other patterns
- 18.12 Rust 2024's match-ergonomics reservations (certain pattern combinations are now rejected to leave room for future improvements)

### Chapter 19: Packages, Crates, and Modules

*Anchor: The Rust Programming Language, Chapter 7 (7.1 to 7.5); Reference, Modules, Use declarations, Names (Namespaces, Scopes, Preludes, Paths, Name resolution, Visibility and privacy); Edition Guide, "Path and module system changes."*

- 19.1 Packages vs crates; binary crates vs library crates; the crate root
- 19.2 A package with several binaries
- 19.3 Defining modules to control scope and privacy; the module tree
- 19.4 Public vs private: `pub`, `pub(crate)`, `pub(super)`, `pub(in path)`
- 19.5 Paths: absolute (`crate::`), relative, `super::`, `self::`
- 19.6 Privacy of structs and enums (public enum variants vs private struct fields)
- 19.7 Bringing paths into scope with `use`; idiomatic `use` paths; `as` renaming
- 19.8 Re-exporting with `pub use`; nested paths; the glob operator
- 19.9 External packages in `use`
- 19.10 Separating modules into different files and directories
- 19.11 Namespaces, scopes, and preludes (including what the 2024 prelude added)
- 19.12 Extern crates and why the 2018 edition made them rarely necessary

### Chapter 20: Common Collections

*Anchor: The Rust Programming Language, Chapter 8 (8.1 Vectors, 8.2 Strings, 8.3 Hash Maps); standard library `std::collections`.*

- 20.1 `Vec<T>`: creating, updating, reading (`[]` vs `get`), iterating, mutating while iterating
- 20.2 Storing several types in a vector through an enum
- 20.3 Dropping a vector drops its elements
- 20.4 `HashMap<K, V>`: creating, accessing, ownership of keys and values, overwriting, the `entry` API
- 20.5 Hashing: default hasher, `BuildHasher`, custom hashers
- 20.6 Other standard collections: `HashSet`, `BTreeMap`, `BTreeSet`, `VecDeque`, `BinaryHeap`, `LinkedList`
- 20.7 Choosing a collection by access pattern
- 20.8 Capacity, reallocation, `with_capacity`, `shrink_to_fit`
- 20.9 Recent collection APIs: `extract_if` (1.88), `Vec::pop_if` (1.86), `push_mut` / `insert_mut` (1.95), `retain_back` (1.99)

### Chapter 21: Strings, Text, and Formatting in Depth

*Anchor: The Rust Programming Language, 8.2; Rust by Example, Hello World (Formatted print: Debug, Display, Formatting) and Conversion; standard library `string`, `str`, `char`, `fmt`, `ffi`, `path`.*

- 21.1 Why `String` is a wrapper around `Vec<u8>` holding valid UTF-8
- 21.2 Creating and updating strings; `+` and `format!`
- 21.3 Why indexing a string by integer is not allowed; bytes vs scalar values vs grapheme clusters
- 21.4 Iterating over `chars()` and `bytes()`
- 21.5 Lossy and strict conversion from bytes; UTF-16 conversions (`from_utf16le`, `from_utf16be`)
- 21.6 `trim_prefix`, `trim_suffix`, `strip_circumfix`, `substr_range`
- 21.7 Raw strings, byte strings, C-string literals (`c"..."`)
- 21.8 Other string-like types: `OsString` / `OsStr`, `CString` / `CStr`, `Path` / `PathBuf`
- 21.9 Formatting: `Display` vs `Debug`, width / precision / alignment, named and positional arguments
- 21.10 Implementing `Display` for your type (testcase: a list)
- 21.11 `fmt::from_fn` and buffered integer formatting (`format_into`, `NumBuffer`)
- 21.12 `FromStr`, `ToString`, and parsing

---

## PART 3: Errors, Abstraction, and Functional Style

*Level: Intermediate. Goal: write reusable code with generics, traits, and lifetimes; handle failure the Rust way.*

### Chapter 22: Error Handling

*Anchor: The Rust Programming Language, Chapter 9 (9.1 to 9.3); Rust by Example, Error handling; Reference, Panic.*

- 22.1 Two kinds of failure: recoverable and unrecoverable
- 22.2 Unrecoverable errors with `panic!`: unwinding vs aborting, backtraces, the `panic` profile setting
- 22.3 Recoverable errors with `Result<T, E>`
- 22.4 Matching on different errors
- 22.5 `unwrap` and `expect`
- 22.6 Propagating errors; the `?` operator (and `?` on `Option`)
- 22.7 `main` returning `Result`; the `Termination` trait
- 22.8 Custom error types; implementing `std::error::Error`
- 22.9 Converting errors with `From`; `Box<dyn Error>`
- 22.10 Combinators: `map_err`, `and_then`, `ok_or`, `unwrap_or_else`
- 22.11 To `panic!` or not to `panic!`: examples, prototypes, tests, invariants
- 22.12 Creating custom types for validation
- 22.13 `catch_unwind` and `AssertUnwindSafe`
- 22.14 Ecosystem helpers: `thiserror` (library errors) and `anyhow` (application errors)

### Chapter 23: Generic Types

*Anchor: The Rust Programming Language, 10.1; Reference, Generic parameters; Rust by Example, Generics.*

- 23.1 Removing duplication with a function parameterized over types
- 23.2 Generic functions, structs, enums, and methods
- 23.3 Performance: monomorphization, the cost of generics at compile time vs run time
- 23.4 Const generics: parameters that are values (`[T; N]`)
- 23.5 Trait bounds and `where` clauses (first look)
- 23.6 Phantom type parameters and the testcase for unit clarification
- 23.7 The newtype idiom for type safety
- 23.8 Associated items and associated types (preview of Chapter 24)

### Chapter 24: Traits: Defining Shared Behavior

*Anchor: The Rust Programming Language, 10.2; Reference, Traits and Implementations; Rust by Example, Traits.*

- 24.1 Defining a trait; implementing it for a type
- 24.2 The orphan rule (coherence): where you may implement a trait
- 24.3 Default implementations
- 24.4 Traits as parameters: `impl Trait` syntax, trait bound syntax, multiple bounds, `where` clauses
- 24.5 Returning types that implement a trait
- 24.6 Conditionally implementing methods with bounds; blanket implementations
- 24.7 Supertraits; disambiguating overlapping traits
- 24.8 `dyn Trait` returns vs `impl Trait` returns
- 24.9 Derivable traits and `#[derive]`
- 24.10 Operator overloading with `std::ops`
- 24.11 `async fn` and `-> impl Trait` in traits (stable since 1.75)
- 24.12 Trait upcasting from a trait object to its supertrait object (stable since 1.86)
- 24.13 The `AsyncFn`, `AsyncFnMut`, `AsyncFnOnce` traits (1.85)
- 24.14 Marker traits and auto traits: `Copy`, `Send`, `Sync`, `Sized`

### Chapter 25: Lifetimes: Validating References

*Anchor: The Rust Programming Language, 10.3; Reference, Lifetime elision, Trait and lifetime bounds, Subtyping and variance; Rust by Example, Scoping rules (Lifetimes).*

- 25.1 Lifetimes prevent dangling references
- 25.2 The borrow checker comparing scopes
- 25.3 Generic lifetime annotations in function signatures
- 25.4 Thinking in lifetimes: what annotations do and do not do
- 25.5 Lifetime annotations in struct definitions
- 25.6 Lifetime elision: the three rules
- 25.7 Lifetime annotations in method definitions
- 25.8 The `'static` lifetime
- 25.9 Generics, trait bounds, and lifetimes together
- 25.10 Anonymous lifetime `'_`; higher-ranked bounds `for<'a>`
- 25.11 Subtyping and variance (first pass)
- 25.12 Precise capturing with `use<..>` and the Rust 2024 return-position `impl Trait` lifetime-capture rules
- 25.13 Common borrow-checker error patterns and how to restructure around them

### Chapter 26: Closures

*Anchor: The Rust Programming Language, 13.1; Reference, Closure expressions and Closure types; Rust by Example, Functions (Closures, Higher order functions); Edition Guide, "Disjoint capture in closures."*

- 26.1 Closure syntax and type inference
- 26.2 Capturing the environment: by shared reference, by mutable reference, by move
- 26.3 The `move` keyword
- 26.4 Moving captured values out of closures; the `Fn`, `FnMut`, `FnOnce` traits
- 26.5 Closures as parameters; closures as return values
- 26.6 Closures stored in struct fields
- 26.7 Disjoint field capture (Rust 2021)
- 26.8 Function pointers vs closures
- 26.9 Async closures: `async || {}` (1.85)

### Chapter 27: Iterators

*Anchor: The Rust Programming Language, 13.2 to 13.4; standard library `iter`; Rust by Example, Traits (Iterators).*

- 27.1 Iterators are lazy
- 27.2 The `Iterator` trait and the `next` method
- 27.3 `iter`, `iter_mut`, `into_iter`
- 27.4 Consuming adaptors (`sum`, `collect`, `fold`)
- 27.5 Iterator adaptors (`map`, `filter`, `zip`, `enumerate`, `chain`, `take`, `skip`, `flat_map`, `peekable`, `step_by`)
- 27.6 Using closures that capture their environment in iterator chains
- 27.7 Implementing your own iterator
- 27.8 `IntoIterator` for arrays (Rust 2021) and for `Box<[T]>` (Rust 2024)
- 27.9 `FromIterator` and `Extend`
- 27.10 `Peekable::next_if_map`, `FusedIterator`
- 27.11 Comparing performance: loops vs iterators (the compiler flattens both to similar code)
- 27.12 Improving the I/O project from Chapter 33 with iterators

### Chapter 28: The Standard Library's Core Traits

*Anchor: The Rust Programming Language, Appendix C: Derivable Traits; API Guidelines, Interoperability (C-COMMON-TRAITS, C-CONV-TRAITS); standard library `cmp`, `convert`, `ops`, `hash`, `borrow`, `default`, `clone`.*

- 28.1 `Debug` and `Display`
- 28.2 `PartialEq`, `Eq`; `PartialOrd`, `Ord` and `Ordering`
- 28.3 `Clone` and `Copy`
- 28.4 `Hash` and the contract with `Eq`
- 28.5 `Default`
- 28.6 `From` / `Into`, `TryFrom` / `TryInto`, `AsRef` / `AsMut`
- 28.7 `Borrow` / `BorrowMut` and `ToOwned`; `Cow`
- 28.8 `Deref` / `DerefMut`; `Drop`
- 28.9 `Fn*` traits
- 28.10 `std::ops` operator traits (`Add`, `Index`, `Neg`, `RangeBounds`, ...)
- 28.11 `Error`, `FromStr`, `ToString`
- 28.12 Which traits should a public type implement eagerly (API Guidelines)

---

## PART 4: Testing, Documentation, and Code Quality

*Level: Intermediate. Goal: prove your code works, document it, and keep it clean, then use all of it in a first real project.*

### Chapter 29: Writing Automated Tests

*Anchor: The Rust Programming Language, Chapter 11 (11.1 How to Write Tests, 11.2 Controlling How Tests Are Run, 11.3 Test Organization); Reference, Attributes: Testing; Rust by Example, Testing; Cargo Book, Cargo Guide: Tests and Continuous Integration.*

- 29.1 The anatomy of a test function: `#[test]`, `cargo test`
- 29.2 Checking results with `assert!`, `assert_eq!`, `assert_ne!`; custom failure messages
- 29.3 Checking for panics with `#[should_panic]`
- 29.4 Using `Result<T, E>` in tests
- 29.5 Controlling test execution: threads, output capture, running a subset, `#[ignore]`
- 29.6 Unit tests and `#[cfg(test)]`; testing private functions
- 29.7 Integration tests in `tests/`; submodules; integration tests for binary crates
- 29.8 Documentation tests (preview of Chapter 30)
- 29.9 Dev-dependencies
- 29.10 Running tests in continuous integration
- 29.11 `assert_matches!` for pattern assertions

### Chapter 30: Documenting with rustdoc

*Anchor: rustdoc Book (How to write documentation: What to include and exclude, The `#[doc]` attribute, Re-exports, Linking to items by name, Documentation tests; Rustdoc-specific lints; Scraped examples; Advanced features); The Rust Programming Language, 14.2 (Making Useful Documentation Comments).*

- 30.1 Doc comments: `///` for items, `//!` for the enclosing module or crate
- 30.2 Markdown inside doc comments; common sections (Examples, Panics, Errors, Safety)
- 30.3 Documentation tests: code in docs is compiled and run
- 30.4 Hidden lines, `no_run`, `should_panic`, `ignore`, and `compile_fail` examples
- 30.5 The `#[doc]` attribute; `#[doc(hidden)]`; `#[doc(inline)]` for re-exports
- 30.6 Intra-doc links (linking to items by name)
- 30.7 What to include in crate-level docs
- 30.8 `cargo doc` and `cargo doc --open`
- 30.9 Rustdoc-specific lints
- 30.10 Scraped examples
- 30.11 Combined doctests (a Rust 2024 change that compiles doctests into one executable for speed)
- 30.12 Documentation conventions from RFC 1574

### Chapter 31: Code Quality Tooling

*Anchor: The Rust Programming Language, Appendix D: Useful Development Tools; rustc Book, Lints; Cargo Book, Lints and `cargo fix`; Edition Guide, Rustfmt.*

- 31.1 `rustfmt` and `cargo fmt`; configuration; style editions (formatting rules versioned separately from the language edition)
- 31.2 Clippy and `cargo clippy`; lint groups
- 31.3 Compiler lint flags (`-W`, `-A`, `-D`, `-F`, `--cap-lints`) and the `#![warn]` / `#![deny]` family of attributes
- 31.4 The `[lints]` table in `Cargo.toml`, including Cargo's own lints (for example, unused dependencies, new in 1.100)
- 31.5 Denying warnings in CI with `CARGO_BUILD_WARNINGS=deny` (1.97)
- 31.6 `cargo fix` for automated fixes and edition migration
- 31.7 rust-analyzer features
- 31.8 Miri (`cargo miri`) for catching undefined behavior in tests
- 31.9 Future-incompatibility reports
- 31.10 Code coverage with `-C instrument-coverage`

### Chapter 32: API Design Guidelines

*Anchor: Rust API Guidelines Checklist.*

- 32.1 Naming: casing conventions (RFC 430), conversion method prefixes `as_` / `to_` / `into_`, getters without `get_`, iterator naming, feature naming
- 32.2 Interoperability: common traits, conversion traits, `Send` / `Sync`, good error types, `Serialize` support, readers / writers by value
- 32.3 Macros: input syntax that evokes the output, composing with attributes, working anywhere items are allowed, visibility specifiers, flexible type fragments
- 32.4 Documentation: crate-level docs, examples for every item, error / panic / safety sections, hyperlinks
- 32.5 Predictability: smart pointers add no inherent methods, conversions on the most specific type, constructors as static methods
- 32.6 Flexibility: caller controls where data lives, generics minimize assumptions, traits that can be trait objects
- 32.7 Type safety: newtypes, custom types over `bool` / `Option` arguments, bitflags, builders
- 32.8 Dependability: validate arguments, destructors that never fail
- 32.9 Debuggability: `Debug` on every public type, never-empty `Debug` output
- 32.10 Future proofing: sealed traits, private struct fields, newtypes that hide implementation details
- 32.11 Necessities: stable public dependencies, permissive licenses

### Chapter 33: Project: A Command-Line Program

*Anchor: The Rust Programming Language, Chapter 12 (12.1 to 12.6) and 13.3.*

- 33.1 Accepting command-line arguments
- 33.2 Reading a file
- 33.3 Refactoring for modularity and error handling: separation of concerns in binary projects
- 33.4 Extracting a configuration struct and a `run` function; moving code into `lib.rs`
- 33.5 Developing library functionality with test-driven development
- 33.6 Working with environment variables
- 33.7 Writing errors to standard error with `eprintln!`
- 33.8 Returning to the project with iterators and closures (Chapter 27)

---

## PART 5: Memory, Smart Pointers, and Ownership Patterns

*Level: Intermediate to Advanced. Goal: understand where values live, who frees them, and how to share ownership safely.*

### Chapter 34: `Box<T>` and the Heap

*Anchor: The Rust Programming Language, 15.1; Reference, Dynamically sized types; standard library `boxed`.*

- 34.1 Using `Box<T>` to store data on the heap
- 34.2 Recursive types and the cons list; why a recursive type needs a pointer
- 34.3 `Box<dyn Trait>` for trait objects
- 34.4 Dynamically sized types and the `Sized` bound
- 34.5 `Box::leak`, `into_raw`, `into_non_null`: what is safe, and the 1.99 guidance against reconstructing a leaked box
- 34.6 Newer `Box` methods: `Box::take`, `Box::map` (1.100)

### Chapter 35: `Deref` and `Drop`

*Anchor: The Rust Programming Language, 15.2 and 15.3; Reference, Destructors; Rust by Example, Traits (Drop).*

- 35.1 Following a pointer to its value; the `Deref` trait
- 35.2 Treating smart pointers like references
- 35.3 Implicit deref coercions and how they interact with mutability
- 35.4 Running code on cleanup with `Drop`
- 35.5 Dropping a value early with `std::mem::drop`
- 35.6 Drop order: variables, struct fields, temporaries
- 35.7 Temporary scope changes in Rust 2024: tail expressions and `if let`
- 35.8 `DropGuard`: running a closure on every exit path, and `dismiss` for rollback-style APIs (1.100)
- 35.9 `ManuallyDrop` and the 1.98 documentation guarantee around `Box`

### Chapter 36: `Rc<T>`, `Arc<T>`, and Reference Cycles

*Anchor: The Rust Programming Language, 15.4 and 15.6; Rustonomicon, Leaking.*

- 36.1 Multiple ownership with `Rc<T>`
- 36.2 `Rc::clone` vs deep clone; strong counts
- 36.3 `Arc<T>`: atomic reference counting for threads
- 36.4 Why `Rc<T>` is `!Send`
- 36.5 Reference cycles and how they leak memory; leaking is safe
- 36.6 `Weak<T>`: weak counts, `upgrade`, parent / child trees
- 36.7 `Rc::map` / `Arc::map` (1.100)
- 36.8 Ergonomic reference counting under active design (the "Share" trait prototype in the 2026 Higher-level Rust roadmap)

### Chapter 37: Interior Mutability

*Anchor: The Rust Programming Language, 15.5; Reference, Interior mutability; standard library `cell`.*

- 37.1 Mutating through a shared reference: why it exists and where it is sound
- 37.2 `RefCell<T>`: borrow rules enforced at run time; `borrow` / `borrow_mut`; the panic on violation
- 37.3 Combining `Rc<RefCell<T>>`
- 37.4 A mock-object testing example
- 37.5 `Cell<T>` (`get`, `set`, `replace`, `update`)
- 37.6 `OnceCell`, `LazyCell`
- 37.7 `UnsafeCell`: the primitive underneath all interior mutability
- 37.8 Thread-safe counterparts: `Mutex`, `RwLock`, atomics, `OnceLock`, `LazyLock` (Chapter 43)

### Chapter 38: Memory Layout and Allocation

*Anchor: Reference, Type layout, Memory model, Memory allocation and lifetime; Rustonomicon, Data Layout; standard library `alloc`, `mem`, `ptr`.*

- 38.1 Size and alignment; padding
- 38.2 Layout of primitives, pointers, references, arrays, slices, `str`, tuples, trait objects, closures
- 38.3 Representations: `repr(Rust)`, `repr(C)`, `repr(transparent)`, `repr(packed)`, `repr(align)`
- 38.4 Zero-sized types and `conjure_zst`
- 38.5 Niche optimizations
- 38.6 `mem::swap`, `mem::replace`, `mem::take`, `mem::size_of`, `mem::align_of`; `size_of_val_raw` and `Layout::for_value_raw` (1.99)
- 38.7 The global allocator and `GlobalAlloc`; allocators using thread-local storage (1.93)
- 38.8 The `Allocator` trait (stable in 1.100) with `Vec::new_in`, `Box::new_in`
- 38.9 Memory allocation and lifetime of variables; stack frames; statics

### Chapter 39: Ownership Idioms

*Anchor: Rust by Example, Scoping rules and Generics (New Type Idiom); Embedded Rust Book, Static Guarantees (Typestate Programming); API Guidelines, Type safety.*

- 39.1 Newtype for domain types and for implementing external traits
- 39.2 Builder pattern for complex construction
- 39.3 Typestate: encoding a state machine in the type system so illegal transitions do not compile
- 39.4 `Option::take`, `mem::take`, `mem::replace` to move out of `&mut`
- 39.5 `Cow<'a, B>`: borrow when you can, clone when you must
- 39.6 Taking `&str` / `&[T]` / `impl AsRef` in parameters; returning owned values
- 39.7 Avoiding needless `clone`
- 39.8 RAII guards (lock guards, scope guards)
- 39.9 Sealed traits and private fields to keep APIs evolvable

---

## PART 6: Concurrency

*Level: Intermediate to Advanced. Goal: write parallel and concurrent programs where the compiler rejects data races.*

### Chapter 40: Concurrency Foundations

*Anchor: The Rust Programming Language, Chapter 16 introduction; Rustonomicon, Concurrency introduction.*

- 40.1 Concurrency vs parallelism
- 40.2 CPU-bound vs I/O-bound work
- 40.3 Race conditions vs data races vs deadlocks
- 40.4 "Fearless concurrency": how ownership and borrowing become the concurrency rules
- 40.5 The menu of models: OS threads, message passing, shared state, async tasks, data parallelism

### Chapter 41: Threads

*Anchor: The Rust Programming Language, 16.1; standard library `thread`.*

- 41.1 Creating threads with `thread::spawn`
- 41.2 Waiting with `JoinHandle::join`
- 41.3 `move` closures with threads
- 41.4 Scoped threads that borrow from the parent stack
- 41.5 Thread builders, names, stack sizes
- 41.6 Thread-local storage with `thread_local!`
- 41.7 Panics inside threads
- 41.8 `Send` bounds on spawned closures

### Chapter 42: Message Passing

*Anchor: The Rust Programming Language, 16.2; standard library `sync::mpsc` and `sync::mpmc`.*

- 42.1 Channels: transmitter and receiver
- 42.2 Sending values and transferring ownership
- 42.3 Sending multiple values; iterating over a receiver
- 42.4 Multiple producers by cloning the transmitter
- 42.5 Bounded (`sync_channel`) vs unbounded channels; backpressure
- 42.6 `try_recv` and `recv_timeout`
- 42.7 Multi-producer multi-consumer channels (`mpmc`)

### Chapter 43: Shared-State Concurrency

*Anchor: The Rust Programming Language, 16.3; Rustonomicon, Poisoning; standard library `sync`.*

- 43.1 `Mutex<T>`: the API and the guard
- 43.2 `Arc<Mutex<T>>` to share across threads
- 43.3 Mutex poisoning
- 43.4 `RwLock<T>`
- 43.5 `Condvar` for waiting on conditions
- 43.6 `Barrier`, `Once`, `OnceLock`, `LazyLock` (including `get`, `get_mut`, `force_mut` from 1.94)
- 43.7 Deadlock: causes and prevention (lock ordering, narrowing lock scope)
- 43.8 Similarities between `RefCell` / `Rc` and `Mutex` / `Arc`

### Chapter 44: `Send` and `Sync`

*Anchor: The Rust Programming Language, 16.4; Rustonomicon, Send and Sync.*

- 44.1 Transferring ownership between threads with `Send`
- 44.2 Shared access from multiple threads with `Sync`
- 44.3 Auto traits: how types become `Send` / `Sync` automatically
- 44.4 Why `Rc<T>` and raw pointers are not
- 44.5 Implementing `Send` / `Sync` manually (unsafe) and the proof obligation
- 44.6 Compiler errors involving `Send` and how to read them

### Chapter 45: Atomics and Memory Ordering

*Anchor: Rustonomicon, Atomics; Reference, Memory model; standard library `sync::atomic`.*

- 45.1 Atomic types: `AtomicBool`, `AtomicUsize`, `AtomicPtr`, and the generic `Atomic<T>`
- 45.2 Operations: load, store, swap, compare-exchange, fetch-and-modify; `update` / `try_update` (1.95)
- 45.3 Compiler reordering and hardware reordering
- 45.4 Memory orderings: `Relaxed`, `Acquire`, `Release`, `AcqRel`, `SeqCst`
- 45.5 Happens-before relationships
- 45.6 Fences
- 45.7 Lock-free structures and the ABA problem
- 45.8 Spin loops and `hint::spin_loop`

### Chapter 46: Data Parallelism and Concurrent Libraries

*Anchor: Rust Performance Book, Parallelism; ecosystem crates `rayon` and `crossbeam`.*

- 46.1 Parallel iterators with `rayon`: `par_iter`, `par_bridge`
- 46.2 Work stealing at a high level
- 46.3 Choosing a thread count; thread pools
- 46.4 `crossbeam` channels, queues, scoped threads
- 46.5 When parallelism hurts: contention, false sharing, small work items
- 46.6 Choosing between threads, rayon, and async for a workload

---

## PART 7: Asynchronous Rust

*Level: Intermediate to Advanced. Goal: write, debug, and understand async code, from the `async` keyword down to the executor.*

### Chapter 47: Why Async? Concurrency Models Compared

*Anchor: The Rust Programming Language, Chapter 17 introduction; Async Book, Chapter 2 Introduction and Chapter 3 Concurrent programming.*

- 47.1 Threads vs async tasks: memory cost, scheduling, blocking
- 47.2 Cooperative scheduling at `.await` points
- 47.3 Rust has no built-in runtime: the language provides `async` / `await` and the `Future` trait; a runtime crate provides the executor
- 47.4 Futures are lazy: nothing happens until polled
- 47.5 The state of the async ecosystem
- 47.6 When async is the wrong tool

### Chapter 48: Futures and the Async Syntax

*Anchor: The Rust Programming Language, 17.1, 17.2, 17.3; Async Book, Chapter 4 Async and await, Chapter 5 More async/await topics, Chapter 6 IO and issues with blocking.*

- 48.1 Futures and `Poll`
- 48.2 `async fn`, `async` blocks, `.await`
- 48.3 Defining our first async program; choosing a runtime
- 48.4 Racing two futures; running futures concurrently
- 48.5 Counting up on two tasks; message passing between async tasks
- 48.6 Yielding control to the runtime
- 48.7 Building async abstractions
- 48.8 Working with any number of futures: `join!`, `join_all`, `select!`, `try_join!`
- 48.9 Blocking in async code and how it starves other tasks
- 48.10 Rust 2024 prelude additions: `Future` and `IntoFuture`

### Chapter 49: Streams

*Anchor: The Rust Programming Language, 17.4; Async Book, Chapter 14 Async iterators (streams); Tokio Tutorial, Streams.*

- 49.1 Streams: futures in sequence; the async cousin of `Iterator`
- 49.2 Consuming a stream with `while let Some(...)`
- 49.3 Stream combinators; creating streams from iterators
- 49.4 Merging streams
- 49.5 Streams and concurrency: processing items concurrently
- 49.6 The standard library's experimental `async_iter` module and where it stands

### Chapter 50: The Traits Behind Async

*Anchor: The Rust Programming Language, 17.5; Reference, Await expressions.*

- 50.1 The `Future` trait in detail: `Output`, `poll`, `Context`
- 50.2 `Poll::Ready` and `Poll::Pending`
- 50.3 Pinning and `Pin<P>`; the `Unpin` trait (preview of Chapter 52)
- 50.4 The `Stream` trait and `StreamExt`
- 50.5 `IntoFuture`
- 50.6 What the compiler turns an `async fn` into: a state machine implementing `Future`

### Chapter 51: Futures, Tasks, and Threads

*Anchor: The Rust Programming Language, 17.6; Async Book, Chapters 7 to 13 (Composing futures concurrently; Channels, locking, and synchronization; Tools for async programming; Destruction and clean-up; Futures; Runtimes; Timers and signal handling).*

- 51.1 Tasks vs futures vs threads: how they nest
- 51.2 Spawning tasks; join handles; detaching
- 51.3 `join!`, `select!`, and spawning compared
- 51.4 Channels, mutexes, and semaphores designed for async
- 51.5 Destruction and clean-up in async code
- 51.6 Timers, timeouts, intervals, signal handling
- 51.7 Using threads and async together: `spawn_blocking`, bridging sync and async

### Chapter 52: Pinning in Depth

*Anchor: Async Book, Pinning (Chapter 23 in the reference part; older Chapter 31); Rustonomicon, PhantomData and Drop Check for self-referential types.*

- 52.1 Why moving a self-referential value breaks it
- 52.2 `Pin<P>`: guaranteeing a value will not move until dropped
- 52.3 `Unpin`: types that opt out
- 52.4 Pinning on the stack (`pin!`) and in a `Box`
- 52.5 Pin projection and structural pinning
- 52.6 Writing futures by hand without panicking over `Pin`
- 52.7 Pin ergonomics: the experimental work to make pinning easier to use (an active 2025–2026 project goal)

### Chapter 53: Executors, Wakers, and Building a Runtime

*Anchor: Async Book, "Under the Hood: Executing Futures and Tasks" (The Future Trait, Task Wakeups with Waker, Applied: Build an Executor, Executors and System IO) and reference-part chapters on Implementing futures and streams, Alternate runtimes, Implementing your own runtime, Async IO.*

- 53.1 The `Future` trait from first principles
- 53.2 `Waker`: how a task is rescheduled; `Waker::wake`
- 53.3 A minimal executor: a task queue and a poll loop
- 53.4 Executors and system I/O: reactors, epoll-style readiness
- 53.5 Event queues, callbacks, green threads: where async comes from
- 53.6 Readiness-based vs completion-based I/O; `io_uring`
- 53.7 Implementing futures and streams by hand
- 53.8 Alternate runtimes and why you would pick one: Tokio, smol, others

### Chapter 54: Tokio in Practice

*Anchor: Tokio Tutorial (Overview, Setup, Hello Tokio, Spawning, Shared state, Channels, I/O, Framing, Async in depth, Select, Streams); Tokio Topics (Bridging with sync code, Graceful Shutdown, Getting started with Tracing, Next steps with Tracing, Unit Testing).*

- 54.1 The Tokio runtime: multi-thread vs current-thread; worker-thread configuration
- 54.2 `#[tokio::main]`, `#[tokio::test]`
- 54.3 Spawning: tasks, `'static` bounds, `Send` bounds, `spawn_local` for `!Send` futures
- 54.4 Shared state with `Arc<Mutex<_>>`; when to use Tokio's own mutex
- 54.5 Channels: `mpsc`, `oneshot`, `broadcast`, `watch`
- 54.6 Asynchronous I/O: `AsyncRead` / `AsyncWrite`, TCP, files, splitting streams, timeouts
- 54.7 Framing: codecs, length-delimited protocols
- 54.8 `select!`: biased selection, cancellation behavior
- 54.9 Graceful shutdown
- 54.10 Tracing and structured logging for async programs
- 54.11 Unit-testing async code
- 54.12 Long-term-support releases of Tokio and choosing a version

### Chapter 55: Advanced Async

*Anchor: Async Book, reference part (Cancellation and cancellation safety; Starvation; async in sync, sync in async; Design patterns; Async and FFI; Comparing async in Rust to other languages; The implementation of async/await in rustc; Structured concurrency) and old chapters (Workarounds to Know and Love).*

- 55.1 Cancellation: dropping a future cancels it; cancellation safety of `select!` branches
- 55.2 Starvation and fairness
- 55.3 Async in sync code, sync in async code
- 55.4 Async design patterns
- 55.5 Structured concurrency: scoped task lifetimes, task groups
- 55.6 Async and FFI
- 55.7 Workarounds: `Send` approximation errors, recursion in `async fn`, boxing futures
- 55.8 `async fn` in traits: limits, dynamic dispatch, helper crates (`trait_variant`, `dynosaur`)
- 55.9 Async closures (1.85) and `AsyncFn*` bounds
- 55.10 Generators and the reserved `gen` keyword; the direction of async iteration
- 55.11 How rustc implements async / await (coroutine transformation)
- 55.12 Comparison with async in other languages

### Chapter 56: Project: An Asynchronous HTTP Server

*Anchor: Async Book, old Chapter 35 Final Project: HTTP Server (Running Asynchronous Code, Handling Connections Concurrently, Testing the Server); Tokio Tutorial.*

- 56.1 Running asynchronous code from `main`
- 56.2 Handling connections concurrently
- 56.3 Testing the server with mock streams
- 56.4 Graceful shutdown and timeouts
- 56.5 Extension: a chat server that broadcasts messages between clients

---

## PART 8: Trait Objects and Design in Rust

*Level: Intermediate to Advanced. Goal: choose between static and dynamic dispatch and express classic designs idiomatically.*

### Chapter 57: Object-Oriented Features of Rust

*Anchor: The Rust Programming Language, Chapter 18 (18.1 Characteristics of Object-Oriented Languages, 18.2 Using Trait Objects to Abstract over Shared Behavior, 18.3 Implementing an Object-Oriented Design Pattern); Reference, Trait object types and Impl trait type.*

- 57.1 Objects, encapsulation, inheritance, polymorphism: what Rust has and what it deliberately leaves out
- 57.2 Why Rust has no struct inheritance; code reuse through traits and default methods
- 57.3 Trait objects: `dyn Trait`, `Box<dyn Trait>`, `&dyn Trait`
- 57.4 Static dispatch (monomorphization) vs dynamic dispatch (vtables)
- 57.5 Trait object layout
- 57.6 Dyn compatibility (object safety): which traits can be made into trait objects
- 57.7 Trait upcasting; downcasting with `Any`
- 57.8 The state pattern implemented with trait objects
- 57.9 The state pattern encoded in the type system (typestate), and the trade-offs
- 57.10 `impl Trait` in argument and return position

### Chapter 58: Design Patterns and Idioms

*Anchor: Rust API Guidelines; Embedded Rust Book, Design Patterns (HALs); Rust by Example, Traits.*

- 58.1 Creational: builder, factory functions, `Default`, `new` vs `with_*`
- 58.2 Structural: newtype, adapter via traits, decorator via generics, facade via modules
- 58.3 Behavioral: strategy via traits or closures, observer via channels or callbacks, command as enums, visitor, iterator, state machines
- 58.4 Dependency injection through generics and trait objects
- 58.5 Error-handling patterns
- 58.6 Anti-patterns: `Rc<RefCell<_>>` everywhere, stringly typed APIs, premature `dyn`, fighting the borrow checker with `clone`
- 58.7 Choosing between enums and trait objects for closed vs open sets of variants

---

## PART 9: Advanced Language Features

*Level: Advanced. Goal: master the corners of the language: unsafe, macros, the full type system, compile-time evaluation, and the boundary with other languages.*

### Chapter 59: Unsafe Rust

*Anchor: The Rust Programming Language, 20.1; Reference, Unsafety (The `unsafe` keyword, Behavior considered undefined, Behavior not considered unsafe); Edition Guide, Rust 2024 Language.*

- 59.1 Unsafe superpowers: dereference raw pointers, call unsafe functions or methods, access or modify a mutable static variable, implement an unsafe trait, access fields of unions
- 59.2 Raw pointers: `*const T`, `*mut T`; creating, dereferencing, pointer arithmetic
- 59.3 Unsafe functions and methods; unsafe blocks; creating a safe abstraction over unsafe code
- 59.4 Using `extern` functions to call external code; exposing Rust functions to other languages
- 59.5 Accessing or modifying a mutable static variable
- 59.6 Implementing an unsafe trait
- 59.7 Accessing union fields
- 59.8 Using Miri to check unsafe code
- 59.9 Rust 2024 changes: `unsafe extern` blocks, unsafe attributes, `unsafe_op_in_unsafe_fn` warning, references to `static mut` denied, `std::env::set_var` / `remove_var` now unsafe
- 59.10 Behavior considered undefined (the Reference's list) and behavior not considered unsafe

### Chapter 60: Advanced Traits

*Anchor: The Rust Programming Language, 20.2; Rust by Example, Generics (Associated items); Reference, Associated items.*

- 60.1 Associated types vs generic type parameters
- 60.2 Default generic type parameters and operator overloading
- 60.3 Fully qualified syntax for disambiguation: calling methods with the same name
- 60.4 Supertraits
- 60.5 The newtype pattern to implement external traits on external types
- 60.6 Generic associated types
- 60.7 Trait aliases and blanket implementations (patterns and limits)
- 60.8 Language features still maturing around traits: type-alias impl trait, return type notation, const traits (see Chapter 95)

### Chapter 61: Advanced Types

*Anchor: The Rust Programming Language, 20.3; Reference, Never type, Dynamically sized types, Type coercions.*

- 61.1 Newtypes for type safety and abstraction
- 61.2 Type synonyms vs newtypes
- 61.3 The never type `!`: diverging functions, `match` arms, `Result<T, !>`, `Infallible` as an alias to `!`
- 61.4 The never-type fallback change across editions (2015, 2018, 2021 changed in 1.100; 2024 earlier)
- 61.5 Dynamically sized types and the `Sized` trait; `?Sized`
- 61.6 Type coercions: deref coercion, unsized coercion, function-item to function-pointer
- 61.7 The inferred type `_`

### Chapter 62: Advanced Functions and Closures

*Anchor: The Rust Programming Language, 20.4; Reference, Function pointer types, Function item types, Constant evaluation; release notes 1.88, 1.95, 1.99.*

- 62.1 Function pointers `fn(T) -> U` vs `Fn` traits
- 62.2 Passing functions where closures are expected; tuple-struct and enum-variant constructors as functions
- 62.3 Returning closures: `impl Fn`, `Box<dyn Fn>`
- 62.4 `const fn`
- 62.5 C-variadic functions defined in Rust: `unsafe extern "C" fn f(args: ...)` with `VaList` (1.99)
- 62.6 Naked functions with `#[unsafe(naked)]` and `naked_asm!` (1.88)
- 62.7 Inline hints and `cold_path` (1.95)

### Chapter 63: Declarative Macros

*Anchor: The Rust Programming Language, 20.5; Reference, Macros By Example, Macro Follow-Set Ambiguity; Rust by Example, `macro_rules!`; Edition Guide, Rust 2024 (Macro fragment specifiers).*

- 63.1 Difference between macros and functions
- 63.2 Declarative macros with `macro_rules!`
- 63.3 Syntax: designators (fragment specifiers), repetition, overloading
- 63.4 Hygiene
- 63.5 DRY with macros; macros that build DSLs
- 63.6 Follow-set rules (why some fragment specifiers must be followed by certain tokens)
- 63.7 Rust 2024: macro fragment specifier changes (`expr`, missing specifiers now an error)
- 63.8 Debugging macros
- 63.9 Standard macros worth studying: `vec!`, `println!`, `assert!`, `matches!`, `cfg_select!` (1.95), `thread_local!`

### Chapter 64: Procedural Macros

*Anchor: The Rust Programming Language, 20.5 (procedural macros); Reference, Procedural macros; standard library `proc_macro`.*

- 64.1 Three kinds: custom `derive`, attribute-like, function-like
- 64.2 Writing a custom derive macro
- 64.3 Token streams, spans, and `proc_macro` APIs (Span `line`, `column`, `file` from 1.88)
- 64.4 Parsing with `syn` and generating code with `quote`
- 64.5 Compile-time cost of procedural macros
- 64.6 Testing procedural macros; reporting good errors
- 64.7 When a macro is the wrong tool

### Chapter 65: Attributes and Conditional Compilation

*Anchor: Reference, Attributes (Testing, Derive, Diagnostics, Code generation, Limits, Type system, Debugger), Conditional compilation; rustc Book, Checking Conditional Configurations; Rust by Example, Attributes.*

- 65.1 Attribute syntax; inner vs outer; built-in vs tool attributes
- 65.2 Testing attributes
- 65.3 `derive`
- 65.4 Diagnostics attributes: `deprecated`, `must_use`, lint attributes, `#[diagnostic::do_not_recommend]`
- 65.5 Code generation attributes: `inline`, `cold`, `target_feature`, `track_caller`, `instruction_set` (and its ARM specifics)
- 65.6 Limits: `recursion_limit`, `type_length_limit`
- 65.7 Type system attributes: `non_exhaustive`
- 65.8 Debugger attributes: `debugger_visualizer`
- 65.9 `dead_code`, crate-level attributes
- 65.10 Conditional compilation: `cfg`, `cfg_attr`, `cfg!`, boolean literals `cfg(true)` / `cfg(false)` (1.88), `cfg_select!` (1.95), `cfg` on individual `asm!` lines (1.93)
- 65.11 Checking `cfg` names and values (`unexpected_cfgs`) and Cargo specifics
- 65.12 Custom `cfg` flags

### Chapter 66: Items in Depth

*Anchor: Reference, Items (Modules, Extern crates, Use declarations, Functions, Type aliases, Structs, Enumerations, Unions, Constant items, Static items, Traits, Implementations, External blocks, Generic parameters, Associated items).*

- 66.1 Every kind of item and where it may appear
- 66.2 Functions: qualifiers (`const`, `async`, `unsafe`, `extern`), generic functions, attributes on parameters
- 66.3 Unions and their rules
- 66.4 Constant and static items; `static mut`
- 66.5 Implementations: inherent vs trait, coherence and overlap
- 66.6 External blocks and ABIs
- 66.7 Generic parameters: lifetime, type, const; defaults; `where` clauses
- 66.8 Associated items: consts, types, functions

### Chapter 67: The Type System in Depth

*Anchor: Reference, Type system (Types; Dynamically Sized Types; Type layout; Interior mutability; Subtyping and variance; Trait and lifetime bounds; Type coercions; Destructors; Lifetime elision), Special types and traits.*

- 67.1 The full list: boolean, numeric, textual, never, tuple, array, slice, struct, enumerated, union, function item, closure, pointer, function pointer, trait object, `impl Trait`, type parameters, inferred type
- 67.2 Parenthesized types and recursive types
- 67.3 Subtyping and variance: covariant, contravariant, invariant
- 67.4 Trait and lifetime bounds; higher-ranked bounds
- 67.5 Coercion sites and coercion types
- 67.6 Destructors and drop scopes
- 67.7 Lifetime elision rules
- 67.8 Special types and traits the compiler knows about

### Chapter 68: Constant Evaluation and Compile-Time Computation

*Anchor: Reference, Constant evaluation; Cargo Book, Build Scripts; release notes ("now stable in const contexts" lists).*

- 68.1 Const contexts: `const` items, `static` initializers, array lengths, const generics
- 68.2 `const fn`: what it can and cannot do today
- 68.3 Const-stable APIs and how each release widens the set
- 68.4 Const generics over integer types and the work on const traits (see Chapter 95)
- 68.5 Compile-time work in build scripts
- 68.6 Runtime lazy initialization: `LazyLock`, `OnceLock`

### Chapter 69: Inline Assembly, Linkage, ABI, and FFI

*Anchor: Reference, Inline assembly, Linkage, Application binary interface; Rustonomicon, FFI; Embedded Rust Book, Interoperability (A little C with your Rust, A little Rust with your C); release notes 1.71, 1.88, 1.93, 1.97, 1.99.*

- 69.1 `asm!`, `global_asm!`, `naked_asm!`
- 69.2 Crate types: `bin`, `lib`, `rlib`, `dylib`, `cdylib`, `staticlib`, `proc-macro`
- 69.3 `#[link]` attributes, link kinds, `raw-dylib` on Windows
- 69.4 ABI strings: `"Rust"`, `"C"`, `"C-unwind"`, others
- 69.5 Calling C from Rust; calling Rust from C
- 69.6 `#[unsafe(no_mangle)]`, `#[unsafe(export_name)]`, `#[unsafe(link_section)]`
- 69.7 C strings: `CStr`, `CString`, `c"..."` literals
- 69.8 C-variadic functions: calling them and defining them (1.99)
- 69.9 Panics across FFI boundaries and `"C-unwind"`
- 69.10 Symbol mangling: the v0 scheme became the default on stable in 1.97
- 69.11 Interop with Python through PyO3
- 69.12 Seeing linker output: the `linker_messages` lint (1.97)

### Chapter 70: The Rust Runtime and Process Lifecycle

*Anchor: Reference, The Rust runtime and Panic; Rustonomicon, Beneath std (`#[panic_handler]`).*

- 70.1 What runs before and after `main`
- 70.2 `std::process::exit`, `abort`, exit codes, `Termination`
- 70.3 Panic strategies: unwind vs abort; panic hooks; `catch_unwind`
- 70.4 Behavior before and after `main` and its limits
- 70.5 What `no_std` removes

---

## PART 10: Unsafe Rust in Depth (The Rustonomicon)

*Level: Expert. Goal: know exactly what the compiler assumes, so that unsafe code you write upholds it.*

### Chapter 71: Meet Safe and Unsafe

*Anchor: Rustonomicon, Chapter 1 (How Safe and Unsafe Interact; What Unsafe Can Do; Working with Unsafe).*

- 71.1 Safe Rust and Unsafe Rust as two languages sharing one syntax
- 71.2 The contract: safe code cannot cause undefined behavior; unsafe code promises to keep that true
- 71.3 How safe and unsafe interact: trust boundaries, unsafe traits as promises
- 71.4 What unsafe can do (the five capabilities) and what it cannot
- 71.5 Working with unsafe: module-level privacy as the boundary of soundness

### Chapter 72: Data Layout

*Anchor: Rustonomicon, Chapter 2 (repr(Rust); Exotically Sized Types; Other reprs).*

- 72.1 `repr(Rust)`: what the compiler may reorder
- 72.2 Exotically sized types: dynamically sized types, zero-sized types, empty types
- 72.3 Other reprs: `C`, primitive integer reprs for enums, `transparent`, `packed`, `align`

### Chapter 73: Ownership (Nomicon)

*Anchor: Rustonomicon, Chapter 3 (References; Aliasing; Lifetimes; Limits of Lifetimes; Lifetime Elision; Unbounded Lifetimes; Higher-Rank Trait Bounds; Subtyping and Variance; Drop Check; PhantomData; Splitting Borrows).*

- 73.1 The two rules of references
- 73.2 Aliasing: what the compiler may assume about non-overlapping access
- 73.3 Lifetimes as named regions of code; limits of the lifetime system
- 73.4 Unbounded lifetimes from unsafe code
- 73.5 Higher-rank trait bounds
- 73.6 Subtyping and variance in depth
- 73.7 The drop checker
- 73.8 `PhantomData`: telling the compiler about ownership and variance you do not store
- 73.9 Splitting borrows: borrowing disjoint fields and slices

### Chapter 74: Type Conversions

*Anchor: Rustonomicon, Chapter 4 (Coercions; The Dot Operator; Casts; Transmutes).*

- 74.1 Coercions
- 74.2 The dot operator: method lookup, auto-ref, auto-deref
- 74.3 Casts: what `as` does for each combination of types
- 74.4 Transmutes: reinterpreting bits, and why it is the last resort

### Chapter 75: Uninitialized Memory

*Anchor: Rustonomicon, Chapter 5 (Checked; Drop Flags; Unchecked); standard library `MaybeUninit`.*

- 75.1 Checked initialization: compile-time tracking
- 75.2 Drop flags: run-time tracking of what needs dropping
- 75.3 Unchecked: `MaybeUninit<T>`, writing, `assume_init`
- 75.4 Initializing arrays and slices incrementally; `write_copy_of_slice`, `write_clone_of_slice` (1.93)

### Chapter 76: Ownership-Based Resource Management

*Anchor: Rustonomicon, Chapter 6 (Constructors; Destructors; Leaking).*

- 76.1 Constructors: creating values with no guaranteed constructor syntax
- 76.2 Destructors: drop glue, drop order
- 76.3 Leaking: `mem::forget`, `Box::leak`, why leaking is safe, and the consequences for APIs that assume destructors run

### Chapter 77: Unwinding

*Anchor: Rustonomicon, Chapter 7 (Exception Safety; Poisoning).*

- 77.1 How panics unwind the stack
- 77.2 Exception safety: keeping invariants intact when a panic interrupts you midway
- 77.3 Minimal exception safety vs maximal exception safety
- 77.4 Poisoning as an exception-safety tool

### Chapter 78: Concurrency (Nomicon)

*Anchor: Rustonomicon, Chapter 8 (Races; Send and Sync; Atomics).*

- 78.1 Data races and race conditions
- 78.2 `Send` and `Sync` as unsafe auto traits
- 78.3 Atomics: orderings in depth; compiler and hardware reordering; relaxed, acquire, release, sequentially consistent

### Chapter 79: Implementing `Vec`

*Anchor: Rustonomicon, Chapter 9 (Layout; Allocating; Push and Pop; Deallocating; Deref; Insert and Remove; IntoIter; RawVec; Drain; Handling Zero-Sized Types; Final Code).*

- 79.1 Layout: pointer, capacity, length
- 79.2 Allocating and growing
- 79.3 `push` and `pop`
- 79.4 Deallocating
- 79.5 `Deref` to a slice
- 79.6 `insert` and `remove`
- 79.7 `IntoIter`
- 79.8 `RawVec`: factoring out allocation
- 79.9 `Drain`
- 79.10 Handling zero-sized types
- 79.11 Final code, reviewed line by line

### Chapter 80: Implementing `Arc` and `Mutex`

*Anchor: Rustonomicon, Chapter 10 (Arc: Layout; Base Code; Cloning; Dropping; Final Code).*

- 80.1 `Arc` layout
- 80.2 Base code
- 80.3 Cloning: atomic increment and the ordering it needs
- 80.4 Dropping: atomic decrement and the fence before deallocation
- 80.5 Final code
- 80.6 Where `Mutex` fits

### Chapter 81: FFI and Beneath `std`

*Anchor: Rustonomicon, Chapters 11 and 12 (FFI; Beneath std: `#[panic_handler]`); Embedded Rust Book, no_std; standard library `core` and `alloc`.*

- 81.1 Foreign function interface: safe wrappers around foreign calls
- 81.2 `core`, `alloc`, and `std`: the three-layer standard library
- 81.3 `#![no_std]`; panic handlers; allocators without an OS
- 81.4 Writing the minimal environment that Rust's standard library normally supplies

---

## PART 11: Cargo, Crates, and the Ecosystem

*Level: Intermediate to Advanced. Goal: command the build tool, publish packages, and pick dependencies wisely.*

### Chapter 82: The Cargo Guide

*Anchor: Cargo Book, Chapter 2 (Why Cargo Exists; Creating a New Package; Working on an Existing Package; Dependencies; Package Layout; Cargo.toml vs Cargo.lock; Tests; Continuous Integration; Publishing on crates.io; Cargo Home; Optimizing Build Performance).*

- 82.1 Why Cargo exists
- 82.2 Creating a new package; working on an existing package
- 82.3 Adding dependencies and what `Cargo.lock` pins
- 82.4 Package layout conventions (`src/main.rs`, `src/lib.rs`, `src/bin/`, `examples/`, `tests/`, `benches/`)
- 82.5 `Cargo.toml` vs `Cargo.lock`: when to commit the lock file
- 82.6 Tests and continuous integration
- 82.7 Cargo home: the registry cache, config, installed binaries
- 82.8 Optimizing build performance

### Chapter 83: The Manifest, Targets, and Rust Version

*Anchor: Cargo Book, 3.1 The Manifest Format, Cargo Targets, Rust version.*

- 83.1 `[package]` fields: name, version, edition, rust-version, license, description, repository, readme, publish
- 83.2 Targets: library, binaries, examples, tests, benchmarks; auto-discovery and overrides
- 83.3 `[lib]` crate types; `[[bin]]`
- 83.4 `rust-version` and what it influences
- 83.5 `[package.metadata]`
- 83.6 Package selection in workspaces

### Chapter 84: Specifying Dependencies and the Resolver

*Anchor: Cargo Book, 3.3 Specifying Dependencies (Overriding Dependencies, Source Replacement, Dependency Resolution); Edition Guide, Rust 2024 Cargo.*

- 84.1 Version requirements (caret, tilde, wildcard, comparison), SemVer rules
- 84.2 Dependency sources: crates.io, alternative registries, Git, path
- 84.3 Platform-specific dependencies; dev-dependencies; build-dependencies
- 84.4 Renaming dependencies
- 84.5 Overriding dependencies: `[patch]`, `[replace]` (legacy)
- 84.6 Source replacement and vendoring
- 84.7 Dependency resolution: how versions are chosen; resolver versions 1, 2, 3
- 84.8 The Rust-version-aware resolver (default via `edition = "2024"`)
- 84.9 `min-publish-age` dependency cooldowns (1.100)
- 84.10 `cargo update`, `cargo tree`

### Chapter 85: Features

*Anchor: Cargo Book, 3.4 Features and Features Examples.*

- 85.1 Defining features; the `default` feature
- 85.2 Optional dependencies as features
- 85.3 Enabling features from the command line and from dependents
- 85.4 Feature unification and why features must be additive
- 85.5 Dependency features; `default-features = false`
- 85.6 Inherited default-features behavior change in Rust 2024
- 85.7 Conditional compilation on features with `cfg(feature = "...")`
- 85.8 Feature design patterns from the examples chapter

### Chapter 86: Workspaces, Profiles, and Customizing Builds

*Anchor: The Rust Programming Language, 14.1 Customizing Builds with Release Profiles, 14.3 Cargo Workspaces; Cargo Book, 3.2 Workspaces and 3.5 Profiles.*

- 86.1 Workspaces: shared `Cargo.lock` and `target/`; virtual manifests
- 86.2 Workspace-inherited package fields and dependencies
- 86.3 Adding a second crate; depending on a sibling crate
- 86.4 Running tests across a workspace
- 86.5 Profiles: `dev`, `release`, `test`, `bench`; custom profiles
- 86.6 Profile settings: `opt-level`, `debug`, `lto`, `codegen-units`, `panic`, `strip`, `overflow-checks`, `incremental`
- 86.7 Overriding profiles per package

### Chapter 87: Configuration, Environment, and Build Cache

*Anchor: Cargo Book, 3.6 Configuration, 3.7 Environment Variables, 3.9 Build Cache, 3.14 Future incompat report, 3.15 Reporting build timings, 3.16 Lints.*

- 87.1 `.cargo/config.toml` hierarchy; `include` for sharing config (1.94)
- 87.2 TOML 1.1 support in manifests and config (1.94), and what it does to your MSRV
- 87.3 Environment variables that Cargo reads and sets
- 87.4 `[build]`, `[target]`, `[registries]`, `[alias]` sections
- 87.5 `build.warnings`: allow, warn, deny (1.97)
- 87.6 Build cache layout; the revised build-dir layout and cross-workspace caching work (1.100)
- 87.7 Automatic garbage collection of the Cargo home cache (1.88)
- 87.8 Build timings report
- 87.9 `[lints]` and Cargo lints (`unused_dependencies` as of 1.100; hyphenated lint names deprecated)

### Chapter 88: Build Scripts

*Anchor: Cargo Book, 3.8 Build Scripts and Build Script Examples.*

- 88.1 What a `build.rs` is for
- 88.2 Communicating with Cargo: `cargo::rerun-if-changed`, `cargo::rustc-link-lib`, `cargo::rustc-cfg`, and friends
- 88.3 Environment variables available to scripts
- 88.4 The `links` manifest key
- 88.5 Code generation, linking to C libraries, detecting platform features
- 88.6 Build-script examples: generating code, building a native library, linking a system library
- 88.7 Keeping build scripts fast and reproducible

### Chapter 89: Publishing, Registries, and Supply Chain

*Anchor: The Rust Programming Language, 14.2 Publishing a Crate to Crates.io; Cargo Book, 3.9 Publishing and 3.12 Registries (Registry Authentication, Credential Provider Protocol, Running a Registry: Registry Index, Registry Web API), 3.13 SemVer Compatibility; Rust blog (Rust 1.96 Cargo advisories, 1.100 dependency cooldowns).*

- 89.1 Creating a crates.io account and an API token
- 89.2 Adding metadata; choosing a license
- 89.3 `cargo package`, `cargo publish`; `cargo yank`; `cargo owner`
- 89.4 Documentation published automatically on docs.rs
- 89.5 SemVer compatibility rules for Rust APIs: what counts as a breaking change
- 89.6 Registry authentication and credential providers
- 89.7 Running your own registry: the index format and the web API
- 89.8 Case study: the two Cargo advisories fixed in 1.96 (tarball extraction with symlinks; URL normalization in authentication), which affected third-party registries and not crates.io
- 89.9 Supply chain hygiene: dependency cooldowns, reviewing updates, the project's work on crates.io hardening (quarantine, detection of suspicious releases)

### Chapter 90: Cargo Commands Reference

*Anchor: Cargo Book, Chapter 4 Cargo Commands; The Rust Programming Language, 14.4 and 14.5; Cargo Book, 3.11 External Tools, 3.17 Unstable Features, 4.7 Deprecated and Removed.*

- 90.1 General: `cargo`, `cargo help`, `cargo version`
- 90.2 Build: `bench`, `build`, `check`, `clean`, `clippy`, `doc`, `fetch`, `fix`, `fmt`, `miri`, `run`, `rustc`, `rustdoc`, `test`
- 90.3 Manifest: `add`, `generate-lockfile`, `info`, `locate-project`, `metadata`, `pkgid`, `remove`, `tree`, `update`, `vendor`
- 90.4 Package: `init`, `install`, `new`, `search`, `uninstall`
- 90.5 Publishing: `login`, `logout`, `owner`, `package`, `publish`, `yank`
- 90.6 Reports: `report`, `report future-incompatibilities`
- 90.7 Installing binaries with `cargo install` (pin versions with `name@version`)
- 90.8 Extending Cargo with custom subcommands
- 90.9 External tools and Cargo's JSON message format
- 90.10 Unstable features and `-Z` flags (nightly only)
- 90.11 Cargo script: single-file packages with embedded manifest; stable status [Unverified] (a 2026 project goal)
- 90.12 FAQ, glossary, and Git authentication appendices

### Chapter 91: The Crate Ecosystem Tour

*Anchor: crates.io and lib.rs listings; API Guidelines (Necessities); crates named in this roadmap's other chapters.*

- 91.1 Serialization: `serde`, `serde_json`, `toml`
- 91.2 Command-line: `clap`
- 91.3 Errors and logging: `thiserror`, `anyhow`, `tracing`, `tracing-subscriber`, `log`
- 91.4 Async and networking: `tokio`, `hyper`, `tower`, `axum`, `tonic`, `reqwest`
- 91.5 Databases: `sqlx`, `diesel`, `rusqlite`
- 91.6 Parallelism: `rayon`, `crossbeam`
- 91.7 Parsing and text: `regex`, `itertools`, `memchr`
- 91.8 Macros: `syn`, `quote`
- 91.9 Utilities: `rand`, `chrono`, `time`, `uuid`, `tempfile`, `walkdir`, `cfg-if`, `itoa`
- 91.10 Benchmarking: `criterion`, `divan`
- 91.11 How to evaluate a crate: maintenance activity, release cadence, dependency count, license, MSRV policy, documentation, unsafe usage
- 91.12 Counting alternatives: how the ecosystem splits among popular choices in each category

---

## PART 12: The Compiler, Language Evolution, and Editions

*Level: Expert. Goal: understand how `rustc` turns source into machine code, how a language feature travels from idea to stable, and how editions let the language change without breaking code.*

### Chapter 92: How `rustc` Works

*Anchor: Rust Compiler Development Guide, Overview of the compiler; Queries; Syntax and the AST; The HIR; The MIR; Monomorphization; Code generation; Libraries and metadata.*

- 92.1 The pipeline from source to machine code, stage by stage (builds on 2.5.1)
- 92.2 Queries: demand-driven compilation, and why incremental builds work
- 92.3 Syntax and the AST: lexing and parsing
- 92.4 The HIR and THIR: desugaring and the typed form
- 92.5 Type checking: inference, trait solving, coherence, and variance at an overview level
- 92.6 The MIR: construction, the borrow checker, drop elaboration, and MIR optimizations
- 92.7 Monomorphization, lowering MIR, and code generation through LLVM
- 92.8 Libraries and metadata: what an `rlib` contains and how `rustc` finds it (builds on 2.5.2)
- 92.9 Inspecting the stages yourself: `--emit` options and nightly-only `-Z` flags
- 92.10 How diagnostics and lints are produced, and where an error code comes from

### Chapter 93: How the Language Changes

*Anchor: Rust Compiler Development Guide, Stability guarantees; Stability attributes; Stabilizing language features; Feature gates; Procedures for breaking changes; Walkthrough: a new language feature, from design to stabilization; The Unstable Book.*

- 93.1 What the stability guarantee covers and what counts as a breaking change (builds on 1.5)
- 93.2 Stability attributes in the standard library: `#[stable]`, `#[unstable]`, and the version a method arrived
- 93.3 Feature gates: how nightly lets you try unfinished features (builds on 1.6)
- 93.4 Stabilization: the report, the final comment period, and the pull request
- 93.5 Procedures for breaking changes, and checking the ecosystem with Crater
- 93.6 Following one feature from design to stabilization end to end
- 93.7 Reading the Unstable Book and tracking issues for a feature you want

### Chapter 94: Editions in Depth

*Anchor: The Rust Edition Guide (What are editions?; Rust 2015, 2018, 2021, 2024); Rust Compiler Development Guide, Editions.*

- 94.1 What an edition can and cannot change (builds on 1.8 and 1.9)
- 94.2 Rust 2018: the path and module system, new keywords, Cargo changes
- 94.3 Rust 2021: prelude additions, the default resolver, `IntoIterator` for arrays, disjoint closure captures, reserved syntax
- 94.4 Rust 2024: language, standard library, Cargo, rustdoc, and rustfmt changes
- 94.5 Migrating with `cargo fix --edition` and the lints that guide it
- 94.6 Advanced migrations: macros, mixed-edition workspaces, and manual fixes
- 94.7 How an edition-dependent behavior is implemented inside the compiler
- 94.8 A migration plan for a large workspace

### Chapter 95: Language Features Still Maturing

*Anchor: The Unstable Book; Rust Compiler Development Guide (Opaque types and type alias impl trait; Const traits and const condition checking; Trait solving); Rust Project Goals; Edition Guide, Rust 2024 (`gen` keyword).*

- 95.1 Type alias `impl Trait` and opaque types
- 95.2 Return type notation for async functions in traits
- 95.3 Const traits and const condition checking
- 95.4 The next-generation trait solver
- 95.5 The borrow checker's future: Polonius
- 95.6 Generators and the reserved `gen` keyword
- 95.7 How to follow what is in flight: tracking issues and the project goals
- 95.8 A rule for this roadmap: every page on an unfinished feature names the date it was checked

---

## PART 13: Performance

*Level: Advanced to Expert. Goal: make Rust programs fast by measuring first, configuring the build, and then changing code where the measurements point.*

### Chapter 96: Measuring Before Optimizing

*Anchor: The Rust Performance Book, Benchmarking; Profiling; Linting; Machine Code.*

- 96.1 Why measure first, and what a trustworthy number needs (builds on 1.3)
- 96.2 Benchmarking: `criterion` and `divan` (builds on 91.10), and noise
- 96.3 Profilers, debug info, frame pointers, and symbol demangling
- 96.4 Reading machine code to see what the compiler did (builds on 2.5.1)
- 96.5 Performance-minded linting with Clippy, including disallowing types
- 96.6 Setting up a repeatable measurement for a real service

### Chapter 97: Build Configuration

*Anchor: The Rust Performance Book, Build Configuration; Cargo Book, Profiles.*

- 97.1 Release builds and what `opt-level` changes (builds on 1.3)
- 97.2 Maximizing runtime speed: codegen units, link-time optimization, alternative allocators, CPU-specific instructions, profile-guided optimization
- 97.3 Minimizing binary size: optimization level, abort on panic, stripping symbols
- 97.4 Minimizing compile times: faster linking, disabling debug info, the experimental parallel front end, the Cranelift back end
- 97.5 Custom Cargo profiles for different jobs
- 97.6 Static vs dynamic linking and target CPU choices in a build (builds on 2.5.2 and 2.6)

### Chapter 98: Memory and Allocation

*Anchor: The Rust Performance Book, Heap Allocations; Type Sizes; Standard Library Types; Wrapper Types.*

- 98.1 Finding heap allocations with profiling (builds on 2.1.2)
- 98.2 `Box`, `Rc`/`Arc`, `Vec` growth, short and long vectors, `String`, and hash tables
- 98.3 Avoiding `clone` and `to_owned`; `Cow`; reusing collections
- 98.4 Type sizes: measuring them, field ordering, smaller enums and integers, boxed slices (builds on 2.1.3)
- 98.5 Standard library types: `Vec`, `Option` and `Result`, `Rc`/`Arc`, `Mutex`, `RwLock`, `Condvar`, `Once`
- 98.6 Wrapper types and their costs
- 98.7 Using an alternative allocator, and avoiding regressions with tests

### Chapter 99: Code-Level Performance

*Anchor: The Rust Performance Book, Inlining; Hashing; Iterators; Bounds Checks; I/O; Logging and Debugging.*

- 99.1 Inlining: simple cases, harder cases, outlining
- 99.2 Hashing: alternative hashers and byte-wise hashing
- 99.3 Iterators: `collect` and `extend`, chaining, chunks, `copied`
- 99.4 Bounds checks and how to avoid paying for them safely
- 99.5 I/O: locking, buffering, reading lines, reading raw bytes (builds on 2.7.2)
- 99.6 The cost of logging and debugging code in hot paths

### Chapter 100: Parallelism, Compile Times, and General Tips

*Anchor: The Rust Performance Book, Parallelism; Compile Times; General Tips; Rust Compiler Development Guide, Profiling the compiler.*

- 100.1 Where parallelism helps and where it does not (builds on 2.4)
- 100.2 Data parallelism in practice (builds on 46)
- 100.3 Compile-time cost: visualization, macros, and LLVM IR size
- 100.4 General tips and a performance review checklist
- 100.5 A worked case: speeding up a Python-facing hot loop and proving the gain

---

## PART 14: Domains

*Level: Applied. Goal: use Rust where it is strongest for a Python backend and GenAI engineer: command-line tools, Python extensions, model inference, the browser, small devices, and services.*

### Chapter 101: Command-Line Applications

*Anchor: Command Line Applications in Rust (the CLI book): tutorial and in-depth topics.*

- 101.1 Project setup and parsing arguments (builds on 2.7.1)
- 101.2 A first implementation and nicer error reporting
- 101.3 Output for humans and machines (builds on 2.7.2)
- 101.4 Testing a command-line tool
- 101.5 Packaging and distributing a Rust tool
- 101.6 Signal handling, config files, and exit codes
- 101.7 Communicating with humans and with machines; rendering documentation for a CLI

### Chapter 102: Python Interoperability with PyO3 and maturin

*Anchor: The PyO3 user guide; The maturin user guide.*

- 102.1 Why replace a hot loop in a Python service with Rust (the story of section 1.1, done safely)
- 102.2 Getting started: a native Python module written in Rust
- 102.3 Wrapping Rust code for use from Python: functions, classes, errors
- 102.4 Converting between Python and Rust types; strings and bytes (builds on 2.3)
- 102.5 Using Python code from Rust and embedding Python in a Rust binary
- 102.6 Building and publishing wheels with maturin
- 102.7 The GIL, threads, and releasing the lock for long computations (builds on 2.4.1)
- 102.8 Testing, benchmarking, and debugging an extension module

### Chapter 103: Machine Learning and GenAI Workloads in Rust

*Anchor: The Candle documentation; the PyO3 user guide; Tokio tutorial.*

- 103.1 Where Rust fits next to Python in an inference stack
- 103.2 Candle: tensors with a PyTorch-like API, CPU and GPU backends
- 103.3 Loading and running a language model with Candle
- 103.4 Serving model calls from an async Rust service
- 103.5 Tokenization, batching, and streaming responses as an engineering problem
- 103.6 Calling a Rust component from a Python training or evaluation pipeline
- 103.7 Measuring an inference path: latency, throughput, memory (builds on Part 13)

### Chapter 104: WebAssembly

*Anchor: Rust and WebAssembly book (Background and concepts; tutorial; reference).*

- 104.1 What WebAssembly is and why Rust targets it (builds on 2.6)
- 104.2 Setup, building a module, and JavaScript interoperation
- 104.3 Implementing and testing the Game of Life tutorial
- 104.4 Debugging and time profiling
- 104.5 Shrinking `.wasm` size
- 104.6 Which crates work off the shelf, and adding WebAssembly support to a crate
- 104.7 Publishing to npm and deploying to production

### Chapter 105: Embedded Rust and `no_std`

*Anchor: The Embedded Rust Book.*

- 105.1 Hardware background, `no_std`, and tooling
- 105.2 Getting started in an emulator: memory-mapped registers, semihosting, panicking
- 105.3 Exceptions and interrupts
- 105.4 Peripherals and the borrow checker; singletons
- 105.5 Static guarantees: typestate programming and peripherals as state machines
- 105.6 Portability, concurrency, and collections without an allocator
- 105.7 Design patterns for hardware abstraction layers
- 105.8 Tips for embedded C developers, and interoperability with C

### Chapter 106: Web Services and Data Backends

*Anchor: Tokio tutorial; this roadmap's Chapters 54 to 56 and 91.*

- 106.1 Translating a Python backend's shape: routes, handlers, middleware, configuration
- 106.2 An HTTP service with `axum` and `tokio`
- 106.3 Database access with `sqlx` and migrations
- 106.4 Errors, logging, and tracing across async boundaries
- 106.5 Shared state, connection pools, and backpressure
- 106.6 Testing a service end to end
- 106.7 Packaging and running a Rust service: static or dynamic linking, targets, containers (builds on 2.5 and 2.6)

---

## PART 15: Capstone Projects

*Level: Synthesis. Goal: combine earlier chapters into complete, tested programs, each beginning from the ingest service of Chapter 1.*

### Chapter 107: Capstone 1, the Ingest Service in Rust

*Anchor: Chapters 54 to 56, 91, 106.*

- 107.1 Requirements: header routing, backend forwarding, limits, and failure behavior
- 107.2 Design: crates, modules, and the data model
- 107.3 The HTTP layer and the forwarding client
- 107.4 Persistence and configuration
- 107.5 Observability: logging, metrics, and tracing
- 107.6 Testing strategy and load testing
- 107.7 Review against the Chapter 1 goals: safety, speed, concurrency

### Chapter 108: Capstone 2, Replacing the Python Hot Loop

*Anchor: Chapters 102 and 96 to 100.*

- 108.1 The Python baseline and its profile
- 108.2 The Rust implementation behind a PyO3 module
- 108.3 Correctness: matching the Python behavior, including text and errors
- 108.4 Measuring the gain honestly
- 108.5 Packaging and shipping wheels

### Chapter 109: Capstone 3, a Production Command-Line Validator

*Anchor: Chapters 101 and 33.*

- 109.1 Requirements and exit-code contract
- 109.2 Parsing, streaming input, and streaming output
- 109.3 Errors a user can act on
- 109.4 Tests, packaging, and release

### Chapter 110: Capstone 4, an Async Worker Pipeline

*Anchor: Chapters 40 to 56.*

- 110.1 Requirements: a queue, workers, retries, and shutdown
- 110.2 Channels and task design
- 110.3 Backpressure and cancellation
- 110.4 Failure injection and tests
- 110.5 Comparing the thread-based and async designs by measurement (builds on 2.4)

### Chapter 111: Capstone 5, a Model-Serving Component

*Anchor: Chapters 103 and 106.*

- 111.1 Requirements: loading a model, batching requests, streaming tokens
- 111.2 The inference core and its interface
- 111.3 The service around it
- 111.4 Evaluation harness driven from Python
- 111.5 Performance report and trade-offs

---

## PART 16: Question Banks

*Level: Review. Goal: check understanding with questions grouped by difficulty, each answered in the roadmap's teaching voice and tied to the chapter that teaches it.*

### Chapter 112: Question Bank, Basic (100 Questions)

*Anchor: Chapters 1 to 21.*

- 112.1 Background and tooling (10)
- 112.2 Variables, types, and control flow (15)
- 112.3 Ownership and borrowing (20)
- 112.4 Structs, enums, and pattern matching (20)
- 112.5 Modules, collections, and strings (20)
- 112.6 Reading compiler errors (15)

### Chapter 113: Question Bank, Medium (100 Questions)

*Anchor: Chapters 22 to 46.*

- 113.1 Errors and generics (20)
- 113.2 Traits and lifetimes (20)
- 113.3 Closures and iterators (20)
- 113.4 Testing and documentation (10)
- 113.5 Smart pointers and interior mutability (15)
- 113.6 Threads and message passing (15)

### Chapter 114: Question Bank, Advanced (100 Questions)

*Anchor: Chapters 47 to 91.*

- 114.1 Async Rust and runtimes (25)
- 114.2 Trait objects and design patterns (15)
- 114.3 Advanced traits and types (20)
- 114.4 Macros and unsafe code (20)
- 114.5 Cargo, workspaces, and the ecosystem (20)

### Chapter 115: Question Bank, Complex and Thinking (100 Questions)

*Anchor: Parts 5 to 14.*

- 115.1 Reasoning about ownership, lifetimes, and soundness (25)
- 115.2 Performance diagnosis (25)
- 115.3 Concurrency and async failure scenarios (25)
- 115.4 System design with Rust components (25)

### Chapter 116: Question Bank, Famous Interview Questions (100 Questions)

*Anchor: the whole roadmap.*

- 116.1 Rust language questions asked in interviews (40)
- 116.2 Rust versus Python and Go, with trade-offs (20)
- 116.3 Systems and concurrency questions (20)
- 116.4 Coding exercises with worked solutions (20)
