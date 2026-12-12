# 2.1.2 The Stack and the Heap

A developer on the ingest team is tired of the allocator showing up in profiles. Every batch needs a scratch buffer for parsing, and `vec![0u8; ...]` asks the system for memory on every call. The fix looks obvious: declare the buffer as a plain local array, `let mut buf = [0u8; 16 * 1024 * 1024];`, so that the memory comes along with the function call and no allocator is involved. The code compiles without a warning. The first time it runs, the whole service aborts with `thread 'main' has overflowed its stack`.

Nothing in the code looks wrong, and in Python the same idea would not even be a question: you never choose where a list's memory comes from. In Rust you do, and the choice has two answers with different rules. This page explains both, using the failure above as the thread: what a function call needs, why that kind of memory has a size limit, what else is available, and what each choice costs. Every output below was produced by a program compiled and run for this page.

## 2.1.2.1 What a function call needs: the stack

When `parse_header` runs, it has local variables: the line it is looking at, an index, a running total. When `parse_header` calls another function, that function needs its own locals, and the first function's must survive until the call returns. Something has to hold all of them, and it has to be cheap, since every call in the program needs it.

The structure that does this job is the **stack**. Each call gets a block of memory called a **frame**, which holds its local variables. A new call puts its frame next to the previous one; when the call returns, its frame is discarded and the caller's frame is the most recent again. The Rust Book states the rule as last in, first out: the stack "stores values in the order it gets them and removes the values in the opposite order."

To see frames for real, I wrote three functions that call each other, each printing the address of one local variable. The `black_box` call is a hint that stops the optimizer from deleting the variable, and `#[inline(never)]` keeps each function as a real call instead of merging it into its caller:

```rust
#[inline(never)]
fn level3() { let x = black_box(3u64); println!("  level3 local at {:p}", &x); }
#[inline(never)]
fn level2() {
    let x = black_box(2u64);
    println!(" level2 local at {:p}", &x);
    level3();
    println!(" level2 again   {:p}", &x);
}
#[inline(never)]
fn level1() { let x = black_box(1u64); println!("level1 local at {:p}", &x); level2(); }
```

```text
level1 local at 0x7ffc987a0f58
 level2 local at 0x7ffc987a0f20
  level3 local at 0x7ffc987a0ed8
 level2 again   0x7ffc987a0f20
```

Read the addresses as a story. `level1` runs first and its local is at `...0f58`. It calls `level2`, whose local is at `...0f20`, which is lower: `0xf58 - 0xf20 = 0x38 = 56` bytes lower. `level2` calls `level3`, at `...0ed8`, another `0x48 = 72` bytes lower. Each deeper call sits at a lower address, so on this machine the stack grows toward address 0. That direction is a property of the x86-64 platform I ran on, so do not treat it as a law of all machines. Then `level3` returns, and `level2` prints its local again: `...0f20`, exactly where it was before. The call came and went, and `level2`'s variable did not move.

```text
  high addresses
  +-------------------------------+
  | level1 frame                  |
  |   x at 0x...0f58              |
  +-------------------------------+
  | level2 frame                  |
  |   x at 0x...0f20              |
  +-------------------------------+
  | level3 frame                  |  <- top of the stack while
  |   x at 0x...0ed8              |     level3 runs
  +-------------------------------+
  low addresses

  when level3 returns, its frame is simply gone:
  the top moves back up to level2's frame.
```

The diagram is drawn from those three addresses, with each `x` placed in its function's frame. The gaps between the `x` addresses are 56 and 72 bytes, which come from the frames not being the same size: each function's frame holds whatever that function needs, including a few bytes of bookkeeping the compiler adds, such as where to return to.

Why is this cheap? The processor keeps one number, the address of the top of the stack, in a register called the stack pointer. Making room for a frame is a subtraction on that number, and discarding the frame is an addition. I compiled a function that declares a 4096-byte local array and looked at its assembly. This excerpt is abridged to the lines that matter:

```text
	subq	$4096, %rsp        <- reserve 4096 bytes: one subtraction
	...
	callq	*memset@GOTPCREL(%rip)   <- fill the array with zeros
	...
	addq	$4104, %rsp        <- release it: one addition
	retq
```

The reservation is one instruction. The call to `memset` is separate work: Rust wrote zeros into the array because the source said `[0u8; 4096]`, and that costs time proportional to the size. The `4104` instead of `4096` includes eight more bytes the function pushed for its own bookkeeping. So "putting a variable on the stack is free" is true of the space, and not of filling it.

The Rust Book gives the same reason in plain words: pushing to the stack is faster than allocating "because the allocator never has to search for a place to store new data; that location is always at the top of the stack."

## 2.1.2.2 Why the stack has a size limit, and why it must know sizes early

The subtraction in that assembly has a number in it, `4096`. The compiler wrote that number into the program. That detail explains both the speed and the limit: a frame is a fixed-size block, and its size is decided when the program is compiled. The Book states the consequence: "All data stored on the stack must have a known, fixed size."

It also explains a surprise in the developer's attempt. I wrote a program with both versions of the buffer in one function, taking the stack path or the heap path depending on a command-line argument, and ran the heap path:

```rust
fn main() {
    let big = std::env::args().nth(1).unwrap() == "stack";
    if big {
        let mut buf = [0u8; 16 * 1024 * 1024];  // local array
        buf[black_box(5)] = 1;
        /* ... */
    } else {
        let mut v = vec![0u8; 16 * 1024 * 1024];  // heap
        v[black_box(5)] = 1;
        /* ... */
    }
}
```

```text
$ ./d1 heap
thread 'main' (...) has overflowed its stack
fatal runtime error: stack overflow, aborting
```

The program died even though the argument chose the heap branch. The reason is that the frame of `main` is sized at compile time to fit every local variable the function could use, and the 16 MiB array is one of them whether or not the branch that uses it ever runs. Splitting the two branches into two separate functions fixes it, because then only the function that really holds the array reserves the space:

```rust
#[inline(never)]
fn on_stack() { let mut buf = [0u8; 16 * 1024 * 1024]; /* ... */ }

#[inline(never)]
fn on_heap()  { let mut v = vec![0u8; 16 * 1024 * 1024]; /* ... */ }
```

```text
$ ./d3 heap
heap buffer ok, sum 1
$ ./d3 stack
thread 'main' (...) has overflowed its stack
fatal runtime error: stack overflow, aborting
```

The heap function runs and the stack function does not. So the stack has a ceiling. On this machine `ulimit -s`, the shell's report of the main thread's stack limit, printed `8192`, which is in kilobytes: 8 MiB. 16 MiB cannot fit, however the code is arranged.

Threads other than the main one have their own stacks, and Rust chooses their size. The `std::thread` documentation says the default stack size is platform-dependent and currently 2 MiB on all Tier-1 platforms, and that the main thread's size "is not determined by Rust". I spawned a thread that declares a 3 MiB local array. The whole process aborted with the same message, not only the thread: an overflow is not an exception your code can catch, and the process dies. A `std::thread::Builder` can ask for a bigger stack, and with `stack_size(64 * 1024 * 1024)` a 16 MiB local array ran correctly.

The ceiling is also hit by depth, not only by size. I wrote a function with a 100,000-byte local array that calls itself and prints every tenth level of recursion. It printed `reached depth 80` and then overflowed. Eight MiB is 8,388,608 bytes, and 8,388,608 divided by 100,000 is about 83.9, so roughly 84 frames of that size fit before the limit, which agrees with the program stopping a few levels after 80. Python hides the same problem behind a counter: `sys.getrecursionlimit()` printed `1000` on CPython 3.12.3, and exceeding it raises an ordinary `RecursionError` that a program can catch. A Rust stack overflow is not recoverable.

## 2.1.2.3 What does not fit in a frame: the heap

The frame was fine for every value whose size the compiler knew. But the ingest service does not know in advance how big a batch is. The size arrives over the network, and for the 2M-entry routing cache from [section 1.2](QA-1.2-no-garbage-collector-what-it-buys-and-costs.md) it grows as entries are added. A value whose size is only discovered at run time cannot be given a slot in a frame whose size was fixed at compile time. It needs memory that can be requested on demand, in any amount, and kept after the function that asked for it returns.

That memory is the **heap**. A program asks the **allocator**, a library routine, for a given number of bytes. The allocator finds a free block that is big enough, marks it as in use, and returns the block's address. The Book's wording is that the allocator "finds an empty spot in the heap that is big enough, marks it as being in use, and returns a pointer, which is the address of that location." This is **allocating**, and giving the block back is **freeing**. Because the pointer is a fixed eight bytes whatever the block's size, the pointer can live in the frame, and the data lives in the heap.

A Rust `String` is exactly that split. I printed `size_of::<String>()` and got `24`: the `String` value itself is 24 bytes, whether it holds three characters or three million. According to the `String` documentation, a `String` is made up of a pointer to some bytes, a length and a capacity, and the buffer the pointer names "is always stored on the heap". Those are three 8-byte numbers, 24 bytes in all, and the characters are in the heap block:

```text
 stack frame of the caller              heap
 +--------------------------+       +-----------------------+
 | s.ptr  = 0x...bd60  -----+-----> | host: a.example       |
 | s.cap  = 15              |       +-----------------------+
 | s.len  = 15              |         15 bytes requested
 +--------------------------+
   24 bytes, fixed size
```

`len` is how many bytes are in use, `cap` (capacity) is how many the allocation can hold before it must grow. Both are 15 here: this version of `String::from` made a block exactly as big as the text.

What happens when the string must grow? I appended the two characters `ab` repeatedly, and, to make the allocator's job realistic, allocated an unrelated 24-byte block on each iteration so other data sits near our string. I printed a line whenever the pointer changed:

```text
len= 15 cap= 15 ptr=0x5a2df893bd60
len= 17 cap= 30 ptr=0x5a2df893bda0  moved
len= 31 cap= 60 ptr=0x5a2df893bf00  moved
len= 61 cap=120 ptr=0x5a2df893c2d0  moved
```

Trace the second line. The string has 15 bytes in a 15-byte block, and the program appends two more. There is no room. The allocator provides a new 30-byte block at `0x...bda0`, the contents are copied into it, and the old block at `...bd60` is freed. The capacity doubled from 15 to 30. The `Vec` documentation says the growth strategy is not guaranteed, only that `push` is amortized constant time, so the doubling is what this version does, not what you may rely on. In an earlier run without unrelated allocations nearby, the pointer stayed the same across several growths, because the allocator could extend the block in place. Whether the data moves depends on what is around it, and you cannot assume either outcome.

This movement is what makes manual memory management treacherous. Suppose some other part of the program remembered the old address `...bd60` before the growth, as the C extension in section 1.1 kept the address of a header. After the growth, that address belongs to freed memory, and the pointer dangles. The rules of Chapters 12 and 13 are what forbid keeping such a pointer across a push, and now you can see why they exist.

## 2.1.2.4 What the heap costs

Both memory kinds are in the same program, so the useful question is when to pay for the heap. The Book says that allocating takes more work than pushing, because the allocator must find a big enough block and keep records, and that following a pointer is generally slower than reading data next to you. I wanted a number for the second claim. The experiment adds up five million `u32` values stored three ways: in a `Vec<u32>` (one contiguous block), in a `Vec<Box<u32>>` where each number is its own heap block but the blocks were allocated one after another, and in the same `Vec<Box<u32>>` after I shuffled the order of the pointers, so that consecutive pointers lead to scattered addresses. A `Box<T>` is a pointer that owns a single heap value:

| Round | `Vec<u32>` | `Vec<Box<u32>>`, in order | `Vec<Box<u32>>`, shuffled |
|---:|---:|---:|---:|
| 1 | 1.9 ms | 12.7 ms | 34.4 ms |
| 2 | 1.3 ms | 10.7 ms | 32.4 ms |
| 3 | 1.4 ms | 10.5 ms | 37.3 ms |

On this machine, adding up the plain `Vec<u32>` took 1.3 to 1.9 ms. The boxed version took about 7 to 8 times as long when the blocks were in order and about 18 to 27 times as long when they were scattered, for the same sum. The reason is the pointer step: every element requires reading a pointer and then reading the value it names, and the processor is fastest when the next piece of data sits next to the last one, as the Book says. This experiment measures reading, not allocating, and it measures one laptop; it shows the shape of the cost, not a rule of thumb for your service.

Python pays this cost for everything. Every Python object is its own heap allocation, and a list holds pointers to them. I measured a list of one million integers with `tracemalloc`, the standard library's memory tracker: 40,448,672 bytes in total. `sys.getsizeof` reports 8,448,728 bytes for the list itself, the row of pointers, and the remaining 32.0 bytes per element are the integer objects (`sys.getsizeof(7)` says 28 bytes for one, and tracemalloc counted 32; I did not investigate the four-byte gap). A `Vec<u32>` of a million elements needs `1,000,000 * 4 = 4,000,000` bytes, which the `Vec` documentation guarantees for `vec![x; n]` and `Vec::with_capacity(n)`, since they request exactly the size needed for `n` elements. Python's own `array.array('I')`, which stores raw 4-byte integers in one block the way Rust does, measured 4,091,948 bytes. The Python list uses about ten times the memory, and each lookup follows a pointer, for the reason the experiment just measured.

## 2.1.2.5 The remaining question: who frees the heap?

The stack cleans up after itself: when a function returns, the frame is released by one addition. The heap does not, because a heap block was requested explicitly and could be needed long after any particular function returns. Someone must decide when each block is no longer needed. In C that is the programmer calling `free`, and the crash in section 1.1 is the bug in that decision. In Python and Go it is the garbage collector of section 1.2. In Rust it is the owner of the value, who releases it automatically when the owner's scope ends, and the Book says that this is the reason ownership exists: "knowing that the main purpose of ownership is to manage heap data can help explain why it works the way it does." The stack is the part that is free. The heap is the part that needs a rule, and Chapter 12 is that rule.

## 2.1.2.6 Try it yourself

1. The developer wants a 64 KiB scratch buffer per call, and `parse_batch` calls itself recursively once per nested sub-batch. How deep can the recursion go on the main thread's 8 MiB stack, ignoring everything else in the frames? What if the call happens on a spawned thread with the default stack?
2. Predict the capacity after `String::with_capacity(100)` followed by 100 pushes of `x`, and after one more push. Then run it.
3. Rewrite the failing `let mut buf = [0u8; 16 * 1024 * 1024];` in two ways that survive on the main thread. Say what each way changes in terms of the stack and the heap.
4. A colleague says "the stack is fast and the heap is slow, so put everything on the stack." Give two concrete reasons from this page why that cannot be done.

**Solutions.**

1. 64 KiB is 65,536 bytes. The main stack holds 8,388,608 bytes, which is `8,388,608 / 65,536 = 128` frames, so at most 128 levels before the stack is used up, and in practice fewer because every frame holds more than the buffer. A spawned thread's 2 MiB is 2,097,152 bytes, which is 32 frames. My 100,000-byte test frames overflowed shortly after the arithmetic predicted, which is why you should treat the arithmetic as an upper bound.
2. After 100 pushes the capacity is still 100, because `with_capacity(100)` requested 100 bytes and 100 fit. One more push needs room for the 101st byte, so the string grows, and the program printed `cap=200`, a doubling. In that run the pointer stayed the same, because the allocator extended the block in place; as in the section's experiment, data may or may not move, and this run did not.
3. The first way is to put the buffer on the heap, `vec![0u8; 16 * 1024 * 1024]`, which holds a pointer, a length and a capacity in the frame (24 bytes) and the 16 MiB in the heap block; that ran in the experiment. The second way is to keep the array but run the code in a thread built with `Builder::new().stack_size(64 * 1024 * 1024)`, which enlarges the stack's ceiling and keeps the array in a frame; that also ran in the experiment. The first is the usual choice, since a ceiling you must raise by hand is easy to forget.
4. First, a frame's size must be known at compile time and the stack has a fixed ceiling, so a batch whose size arrives over the network, or a cache that grows to two million entries, cannot be sized into a frame. Second, stack values are released when their function returns, so a value that must outlive the call that created it, such as a cache entry kept for later requests, has to live somewhere that is not discarded on return.

## Closing thought

The stack is fast because it is a promise made at compile time: the size is known, the lifetime is the function call, and the space is released by one subtraction undone. The heap is the place for everything that breaks that promise, which is why it costs more, and why it needs someone to decide when each block can go.

Next, the other half of "how big is a value?": the extra bytes the compiler adds so that every value sits at an address the processor likes.

## Sources

- [The Rust Programming Language, 4.1 What Is Ownership? (The Stack and the Heap)](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html): last-in-first-out stack, the fixed-size requirement, how the allocator finds a block and returns a pointer, the speed comparison, and the statement that ownership exists chiefly to manage heap data.
- [std::vec::Vec](https://doc.rust-lang.org/std/vec/struct.Vec.html): that a `Vec` holds a pointer to the allocation, a length and a capacity, that no growth strategy is guaranteed, and that `vec![x; n]` and `with_capacity(n)` request exactly `n` elements.
- [std::thread, Stack size](https://doc.rust-lang.org/std/thread/index.html): the default spawned-thread stack size (currently 2 MiB on Tier-1 platforms), that it is platform-dependent, that `Builder::stack_size` sets it, and that the main thread's stack size is not determined by Rust.
- [std::string::String, Representation](https://doc.rust-lang.org/std/string/struct.String.html): that a `String` is a pointer, a length and a capacity, and that its buffer is always stored on the heap.
- [Python `tracemalloc`](https://docs.python.org/3/library/tracemalloc.html), [`array`](https://docs.python.org/3/library/array.html) and [`sys.getrecursionlimit`](https://docs.python.org/3/library/sys.html#sys.getrecursionlimit): the tools behind the memory measurements and the recursion limit that raises `RecursionError`.

All Rust programs were compiled with `rustc` 1.99.1, edition 2024, `-O` (the buffer experiments used the `-O` build too), and run on x86-64 Linux; the stack direction, the 8 MiB main stack (`ulimit -s` printed 8192) and the timings are from that machine. The Python measurements used CPython 3.12.3. The developer's scratch-buffer story is a hypothetical scenario written for this page, though the overflow it describes was reproduced with the programs shown. The assembly excerpt is abridged.

Verified on: 2026-12-12
