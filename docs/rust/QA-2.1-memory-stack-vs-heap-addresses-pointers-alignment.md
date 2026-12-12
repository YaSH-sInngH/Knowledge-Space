# 2.1 Memory: Stack vs Heap, Addresses, Pointers, Alignment

The ingest team's Python service was safe in a way nobody on the team had to think about. A name in Python refers to an object, the interpreter finds the object, and the memory behind it is returned when no name refers to it. Then a hot loop moved into C, the service died at 3 a.m. with a bare `Segmentation fault`, and the next Rust lesson on the team's list began with words like "ownership" and "borrowing." Those words are rules about memory. A reader who has never had to think about where a value lives will be able to recite the rules and still not see what they protect.

This section supplies that picture. It is too long for one page without compressing it, which the rules of this roadmap forbid, so it is split into three pages that follow one question each, using the same service throughout.

## The three pages

| Page | The question | What it builds |
|---|---|---|
| [2.1.1](QA-2.1.1-bytes-addresses-and-pointers.md) | "What is the number in the crash report?" | Memory as numbered bytes, addresses, arrays as arithmetic, pointers, the regions a process may touch, null and dangling pointers |
| [2.1.2](QA-2.1.2-the-stack-and-the-heap.md) | "Where does a value's memory come from?" | Function frames and the stack, its fixed ceiling, the heap and the allocator, `String` as a pointer plus a heap block, what the heap costs, why ownership exists |
| [2.1.3](QA-2.1.3-alignment-and-padding.md) | "Why is a 10-byte record 24 bytes?" | Alignment, padding, layout rules, field reordering, `packed`, and why an in-memory layout is not a file format |

Read them in order. Each one ends where the next begins: the first page leaves the reader with an address and a question about where addresses come from, the second leaves them with values whose sizes were taken for granted, and the third asks how big those values really are.

## How they connect

The idea that links the three pages is that every value Rust handles has a place, a size and a rule about where it may start, and each of the three is decided somewhere different.

```text
   2.1.1  where is it?     -> an address (a byte's number)
   2.1.2  who made room?   -> a stack frame, or the heap
   2.1.3  how much room?   -> its size, rounded by alignment

   one String value, all three:
   +- 24 bytes in a stack frame (size, 2.1.3) -------+
   |  pointer ----> an address (2.1.1)               |
   +-------------------------------+-----------------+
                                   |
                                   v
                      bytes in the heap (2.1.2)
```

When Chapter 12 says that a value has an owner and that the owner releases the value, the thing being released is usually the heap part of a picture like this one. When Chapter 13 says a reference cannot outlive the value it points to, the thing being prevented is the dangling pointer from 2.1.1. When a later chapter explains why `Option<&T>` costs nothing extra, or why a `Vec` of structs takes the memory it takes, the answers are in 2.1.1 and 2.1.3.

## What the pages assume

Nothing about Rust syntax. The pages explain each construct at first use and mark `unsafe` as code that the compiler does not check, used only to demonstrate undefined behavior. The reader is assumed to have programmed before, in Python, so terms such as variable, function, recursion and integer are not defined. The measurements were taken on one x86-64 Linux laptop with Rust 1.99.1, and several results (the direction the stack grows, the exact addresses, the timings) are properties of that machine, which each page says where it matters.

Section 2.2 builds on this one: it asks what it means to copy a value and what it means to share one.

## Sources

- [The Rust Programming Language, 4.1 What Is Ownership?](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html): the framing that ownership's main purpose is managing heap data, which this section prepares.
- [The Rust Reference, Type layout](https://doc.rust-lang.org/reference/type-layout.html): size, alignment and the layout rules developed in 2.1.3.

The three pages carry their own sources and verification dates. The ingest service, its crash and its routing cache are the hypothetical scenario introduced in section 1.1 and extended in 2.1.1 to 2.1.3.

Verified on: 2026-12-12
