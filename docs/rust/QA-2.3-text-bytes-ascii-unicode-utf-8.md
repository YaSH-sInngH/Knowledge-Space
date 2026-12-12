# 2.3 Text: Bytes, ASCII, Unicode, UTF-8

A customer named Zoë signs up for the ingest service. Her header reads `owner: Zoë`, and three different things go wrong with it over the next week. The log viewer shows `ZoÃ«`. A length check written in Python lets through a sixteen-character Japanese name that then overflows a 16-byte buffer in the C extension. And a truncation routine cuts a name in the middle of a character, which the downstream parser rejects.

All three come from one misunderstanding, that a string is a sequence of letters. It is not. A string in memory is bytes, a table says which numbers are which characters, and an encoding says how those numbers become bytes. This section pulls those layers apart, one page per layer, and then puts them back together in Rust and Python code. It is too large for one page without compressing it, which the rules of this roadmap forbid, so it is split into four.

## The four pages

| Page | The question | What it builds |
|---|---|---|
| [2.3.1](QA-2.3.1-bytes-ascii-and-the-encoding-problem.md) | "Why does `Zoë` become `ZoÃ«`?" | Bytes as numbers, ASCII, the many one-byte tables, and how mojibake is made |
| [2.3.2](QA-2.3.2-unicode-code-points-and-encoding-forms.md) | "What is a character, as a number?" | Unicode code points, scalar values and surrogates, characters with two spellings, UTF-8 / UTF-16 / UTF-32, byte order |
| [2.3.3](QA-2.3.3-utf-8-byte-by-byte.md) | "How does UTF-8 spell a code point?" | The encoding table, hand-encoded examples, finding boundaries, invalid input, chunked reads |
| [2.3.4](QA-2.3.4-strings-in-python-and-rust-length-indexing-truncation.md) | "What does my language count, and how do I cut a string safely?" | `len` in Python and Rust, indexing and slicing, a UTF-8-safe truncation function, converting between bytes and text |

## How they connect

The three failures in the opening map onto the pages in order. The garbled log line is an encoding mismatch, which page 2.3.1 explains from the beginning. The overflow comes from counting code points where the buffer counts bytes, which needs the distinction between the layers from page 2.3.2 and the byte lengths from page 2.3.3. The broken truncation needs the boundary rule from page 2.3.3, and page 2.3.4 builds the function that respects it.

```text
   characters   what a person reads        Zoë
        |
        v   Unicode (2.3.2)
   code points  numbers in a table         U+005A U+006F U+00EB
        |
        v   an encoding, usually UTF-8 (2.3.3)
   bytes        what memory holds          5a 6f c3 ab
        |
        v   a language's string type (2.3.4)
   str / String what your code counts and cuts
```

The previous section's ideas return here. Bytes and addresses ([2.1.1](QA-2.1.1-bytes-addresses-and-pointers.md)) are why a multi-byte value needs a byte order, which the UTF-16 discussion in 2.3.2 picks up. The pointer, length and capacity of a `String` ([2.1.2](QA-2.1.2-the-stack-and-the-heap.md)) are why `as_bytes()` costs nothing, and the copy-versus-share distinction ([2.2](QA-2.2-value-vs-reference-copying-vs-sharing.md)) is why `truncate_utf8` returns a borrowed slice.

## What the pages assume

Nothing about Rust beyond what the earlier sections of this chapter explained. Rust syntax is introduced at first use, and Python is assumed. The Rust code on the pages was compiled and run with `rustc` 1.99.1, edition 2024, and the Python code with CPython 3.12.3, both on one x86-64 Linux machine.

Section 2.4 moves from how data is stored to who runs the code: processes, threads, and what it means for an operation to block.

## Sources

- [RFC 3629: UTF-8, a transformation format of ISO 10646](https://www.rfc-editor.org/rfc/rfc3629): the encoding defined on page 2.3.3.
- [The Rust standard library, primitive type `str`](https://doc.rust-lang.org/std/primitive.str.html): the UTF-8 guarantee that Rust's string types rely on.

The four pages carry their own sources and verification dates. The customer named Zoë, the log viewer, the 16-byte buffer and the truncation routine are a hypothetical scenario written for this section, following the ingest service of section 1.1.

Verified on: 2026-12-12
