# 2.4 Processes, Threads, Blocking vs Non-Blocking I/O

The ingest service forwards every batch to a backend that takes 200 milliseconds to answer. One worker handles ten batches in two seconds, and the queue is growing. The proposed fix, "run more workers", hides a choice that the rest of the Rust roadmap keeps returning to: more copies of the program, more threads inside one copy, or a single thread that stops waiting for each answer in turn. Each answer behaves differently for memory, for crashes and for speed, and the choice decides what Rust's concurrency chapters are solving.

This section follows the one scenario through three pages. It is too long for one page without compressing it, which the rules of this roadmap forbid, so it is split.

## The three pages

| Page | The question | What it measures |
|---|---|---|
| [2.4.1](QA-2.4.1-processes-and-threads.md) | "More copies, or more threads?" | A forked process with the same address but different memory, threads that share a heap but not a stack, and CPU-bound work on Python threads, Python processes and Rust threads |
| [2.4.2](QA-2.4.2-blocking-io-and-the-cost-of-waiting.md) | "What is a worker doing while it waits?" | A blocking call using no CPU, ten waits overlapping across ten threads, and what 1,000 to 10,000 simultaneously waiting threads cost |
| [2.4.3](QA-2.4.3-non-blocking-io-and-readiness.md) | "Can one thread wait on many things?" | A call that refuses to wait, busy polling against an event loop built on `epoll`, one thread serving three sockets, and the one rule an event loop imposes |

## How they connect

The first page separates the two units the operating system schedules, a process with its own memory and a thread inside one, and shows that Python's interpreter lock keeps its threads from computing in parallel while Rust's threads are not held back. The second page notices that the service's work is waiting and not computing, so threads help even in Python, and measures their cost. The third page asks whether a thread is needed for each wait at all, and answers with a loop that sleeps in the kernel until any of many sockets is ready.

```text
   2.4.1   unit of execution     process | thread
   2.4.2   what it does          computes | waits (blocking)
   2.4.3   how to wait cheaply   one thread, many waits

   Rust, later:  threads        (Chapters 40-46)
                 async/await    (Chapters 47-56)
```

Earlier sections supply the underlying facts. The stack of each thread is the stack of [2.1.2](QA-2.1.2-the-stack-and-the-heap.md), and the shared heap between threads is why a data race is possible. The process's private address space is the numbered row of bytes in [2.1.1](QA-2.1.1-bytes-addresses-and-pointers.md).

## What the pages assume

Nothing about Rust beyond what earlier sections of this chapter explained; Python is assumed. Every number came from a program run on one 12-core x86-64 Linux machine with CPython 3.12.3 and `rustc` 1.99.1, and each page says which measurements are one-off runs and what they do not show. The pages report the measurements as found, including a mistake: a first thread experiment let threads finish before others started, and 2.4.2 explains how a review caught it and how the corrected run differs.

Section 2.5 turns to what produces the program that the operating system runs: compiling and interpreting, and linking.

## Sources

- [pthreads(7), Linux manual page](https://man7.org/linux/man-pages/man7/pthreads.7.html): what threads in one process share and what each has of its own.
- [epoll(7), Linux manual page](https://man7.org/linux/man-pages/man7/epoll.7.html): the readiness mechanism behind the event loop on Linux.

The three pages carry their own sources and verification dates. The ingest service and its backend are the hypothetical scenario of section 1.1, extended here.

Verified on: 2026-12-12
