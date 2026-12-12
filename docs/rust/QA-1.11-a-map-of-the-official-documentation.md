# 1.11 A Map of the Official Documentation, and What Question Each One Answers

By the end of its first month with Rust, the ingest team has a wiki page titled "Rust docs." It holds thirteen links, added by thirteen different people on thirteen different days, and its title is the only thing that organizes it. A new engineer asks a simple question in the team chat, "where do I look up what `?` does with an `Option`?", and gets four answers from four people, each pointing to a different document, each half right.

The documents are all good. The trouble is that they were written to answer different kinds of questions, and nobody has said which kind each one is for. This section supplies that map. It is the last section of the chapter, and it differs from the rest in one way: it is too large for one page without compressing it, which the rules of this roadmap forbid, so it is split. This page gives the map and the method for using it, and four sub-pages go into each group of documents with questions of their own and experiments to run.

## The four groups

Sorting the documents by the shape of the question they answer gives four groups, and the sub-pages follow them.

| Page | The question | Documents |
|---|---|---|
| [1.11.1](QA-1.11.1-learning-resources.md) | "Teach me this" | The Rust Programming Language (the book), Rust by Example, Rustlings |
| [1.11.2](QA-1.11.2-lookup-resources.md) | "What exactly is the answer?" | The Rust Reference, the standard library documentation, the Edition Guide, the compiler error index |
| [1.11.3](QA-1.11.3-tool-manuals.md) | "How do I make the tool do this?" | The Cargo Book, the rustc Book, the rustdoc Book |
| [1.11.4](QA-1.11.4-deep-dive-guides.md) | "I have a hard, specific problem" | The Rustonomicon, the Async Book, the Embedded Book, the Performance Book, the API Guidelines, the Unstable Book |

The roadmap's original list named thirteen documents. The map adds three that the Rust website's own Learn page includes: Rustlings, the compiler error index and the Unstable Book. They sit with the group whose question they answer.

## Questions the documents share

Before the groups, a few facts that hold for all of them, because they change how you read any single one.

**They are tied to versions.** The standard library documentation names the toolchain it describes. On this machine's current toolchain it begins `std 1.100.1 (20ddd0171 2026-11-25)`, matching `rustc --version`. The Reference's introduction says that earlier versions can be reached by putting the Rust version before the `reference` directory in the address. The book's title page says which compiler and edition it assumes. When an example fails to compile, the first thing to check is whether the text and your toolchain are describing the same release, as section 1.11.1 showed with an edition error.

**Some are on your machine.** `rustup` installs a copy of much of the documentation with the toolchain. I checked what was there on this machine, where the toolchain is the stable 1.99.1. The directory `rustup doc --path` points to contained the book, the Reference, the standard library, the Cargo Book, the rustc Book, the rustdoc Book, the Edition Guide, the Rustonomicon, Rust by Example, the Embedded Book, the Unstable Book and the error codes. It did not contain the Async Book, the Performance Book or the API Guidelines, which are read online. The command that lists what you have is:

```text
$ ls "$(dirname "$(rustup doc --path)")"
```

The local copy matches the installed compiler, and works without a network connection, which the Learn page lists as the reason for the `rustup doc` command.

**They state their own limits.** Almost every document begins by saying what it is not. The Reference says it does not introduce the language and does not document the standard library, `rustc` or Cargo. The Rustonomicon says it is incomplete. The Async Book says it is being rewritten. The Unstable Book says nothing in it is guaranteed to be current. The Performance Book says it is terse. These statements are the best guide to which document to open, and they are the reason the sub-pages quote them.

**None of them is the compiler.** The Learn page says the Reference is not a formal specification. When a document and the compiler disagree, the Reference's own introduction asks you to report it, so that the project can decide which one is wrong. The compiler's behavior is what your program meets.

## A method for finding an answer

With the groups and the shared facts, a lookup becomes a short procedure. Read the question for the thing it contains.

A question containing an item name, like `Option` or `extract_if`, goes to the standard library documentation, where the search button is the fastest route and the version badge says when the item arrived. A question containing syntax, like "what does `if let ... && ...` mean," goes to the Reference. A question containing an error code, an `E` and four digits, goes to `rustc --explain`, which prints the error index entry in your terminal. A question containing a flag or a command goes to the rustc Book or the Cargo Book, and `cargo build --verbose` shows what Cargo passed to `rustc`. A question containing a year, "what changed in 2024," goes to the Edition Guide. A question about unsafe code, asynchronous code, performance, library design or a small device goes to the matching deeper guide. And a question that starts with "I do not know the vocabulary yet" goes to the book or to Rust by Example.

The opening question of this section, what `?` does with an `Option`, contains a syntax form, so the Reference is the first stop for the precise rules. The book is the better place if the reader has never seen `?` at all. The four people on the team were each right for a different reader.

## Try it yourself

Route each question to a document, then compare with the solutions.

1. "A build fails with `E0382`. What does it mean?"
2. "Which Rust release added `Option::is_none_or`?"
3. "What does `-C opt-level=3` do, and is `-O` the same thing?"
4. "Can I write `let` chains in a crate whose manifest has no `edition` line?"
5. "How do I make sure the example in a doc comment still works?"
6. "My async function never seems to resume. Where do I start reading?"
7. "What should I name a method that returns a borrowed view without copying?"
8. "I am new to Rust and want to see ten small runnable programs this afternoon."

**Solutions.** The page numbers refer to the sub-pages.

1. `rustc --explain E0382`, which prints the error index entry (1.11.2).
2. The standard library documentation: the version badge on `Option::is_none_or` reads 1.82.0 (1.11.2).
3. The rustc Book and `rustc --help`: `-O` is documented as equivalent to `-C opt-level=3` (1.11.3).
4. The Reference page on `if` expressions says let chains are not supported before edition 2024, and a manifest with no edition line means edition 2015, as the Cargo Book's manifest page states (1.11.2 and 1.11.3). So no.
5. The rustdoc Book: doc examples are run as tests by `cargo test --doc` (1.11.3).
6. The Async Book, with its status note in mind, then the standard library documentation for the relevant traits (1.11.4).
7. The API Guidelines: a free borrowed view takes the `as_` prefix (1.11.4).
8. Rust by Example, which the Learn page describes as lots of code and minimal talking (1.11.1).

## Closing thought

The Rust documentation set is a library with a good catalog and no librarian. Each book is excellent at one kind of question and unhelpful at the others, and the work of this section is to teach you to read the question before you choose the shelf.

## Sources

- [Learn Rust](https://www.rust-lang.org/learn): the Project's own grouping and one-line descriptions of its learning and documentation resources, and the offline `rustup doc` statement.
- [The Rust Reference, Introduction](https://doc.rust-lang.org/reference/introduction.html): its scope, what it is not, and how to reach prior versions.
- [The Rust Standard Library](https://doc.rust-lang.org/std/index.html): the toolchain version printed on its front page.
- The documentation set installed locally by `rustup`, listed with `rustup doc --path` as described above.
- The individual documents are cited on the four sub-pages: [1.11.1](QA-1.11.1-learning-resources.md), [1.11.2](QA-1.11.2-lookup-resources.md), [1.11.3](QA-1.11.3-tool-manuals.md) and [1.11.4](QA-1.11.4-deep-dive-guides.md).

The team's wiki page is a hypothetical scenario written for this section. The list of locally installed documents was read from the toolchain directory on the author's machine on 2026-12-11, whose installed toolchain is 1.99.1, so the contents of your installation may differ. The document groupings are this roadmap's own organization and not an official classification.

Verified on: 2026-12-11
