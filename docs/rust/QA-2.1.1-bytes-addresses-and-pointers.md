# 2.1.1 Bytes, Addresses, and Pointers

Back to the 3 a.m. crash from [section 1.1](QA-1.1-the-three-goals-safety-speed-concurrency.md). Suppose the team had a debugger attached when the C extension died. It would have reported something like "invalid memory access at address `0x7f3a…`", followed by a long hexadecimal number. One engineer reads that number out loud in the incident channel and a second one asks the question that every Python programmer eventually asks: what is that number, exactly, and why does touching it kill a process?

Python never makes you answer. You write `header = lines[0]`, and `header` simply works. Rust makes you answer, because its ownership rules (Chapters 12 and 13) are written in terms of the thing that number names. So this page builds the idea from the bottom: what memory is, what an address is, what a pointer does with one, and which addresses a program is allowed to touch. Every number below comes from a program that was compiled and run for this page.

## 2.1.1.1 Memory is a long row of numbered bytes

A **byte** is the smallest chunk of memory a program can address. It holds a number from 0 to 255. Everything else, a string, a timestamp, a list of integers, is built by agreeing that several bytes in a row mean something together.

The numbering is the idea to hold on to. Picture memory as one very long row of byte-sized boxes, each with a number written on it, starting at 0. A box's number is its **address**. An address is not a thing in memory; it is the position of a thing in memory, the way a house number is not the house.

A value that needs more than one byte occupies consecutive boxes. A `u32` (an unsigned 32-bit integer) is four bytes, so it takes four boxes in a row, and the address of the value is the address of its first box. Here is what that looks like for the number `0x01020304`, where the `0x` prefix means the digits that follow are written in base 16, so that each pair of digits is exactly one byte:

```text
  value 0x01020304 as four bytes: 01 02 03 04

  address   byte
  -------   ----
  0x1000    04      <- the u32 lives at 0x1000
  0x1001    03
  0x1002    02
  0x1003    01
```

The diagram shows the order the bytes actually have on the machine I used, and it may surprise you: the least significant byte comes first. I checked by asking Rust for the bytes of that number in the order the machine keeps them, with `n.to_ne_bytes()` ("ne" stands for native endian):

```rust
let n: u32 = 0x01020304;
println!("n = {n:#010x}  bytes in memory = {:?}", n.to_ne_bytes());
```

```text
n = 0x01020304  bytes in memory = [4, 3, 2, 1]
```

The machine stores the small end first. That convention is called **little-endian**, and it is what I observed on this x86-64 machine. The opposite convention, big-endian, writes the large end first, and it matters whenever bytes travel between machines or into files. Section 2.3 returns to it when we meet text encodings, and section 2.1.3 will use it to read a record written by Python. For now, the point is only that "the number is at address `0x1000`" and "the number's bytes are at `0x1000` to `0x1003`" are the same statement.

## 2.1.1.2 An array is addresses in an arithmetic row

Now put several values side by side. A Rust array `[u32; 4]` holds four `u32` values with nothing between them. The Rust Reference states the rule: the n-th element sits `n * size_of::<T>()` bytes after the start. I asked the program to print each element's address with `{:p}`, the format code that prints a pointer:

```rust
let a: [u32; 4] = [10, 20, 30, 40];
for i in 0..4 {
    println!("a[{i}] = {:>2} at {:p}", a[i], &a[i]);
}
```

```text
a[0] = 10 at 0x7ffe3f3cf6a0
a[1] = 20 at 0x7ffe3f3cf6a4
a[2] = 30 at 0x7ffe3f3cf6a8
a[3] = 40 at 0x7ffe3f3cf6ac
```

The last digits step by 4 each time, `a0`, `a4`, `a8`, `ac` in hexadecimal, because each `u32` is four bytes. Taking `&a[i]` means "the address of element `i`", and the `{:p}` format prints it.

This is worth tracing once by hand, because it is the entire reason arrays are fast. Where is `a[2]`? Start from the address of `a[0]`, which is `0x...f6a0`. Add `2 * 4 = 8`. The result is `0x...f6a8`, and that is the address the program printed. No search happened. The machine did one multiplication and one addition, and it is at the element. The same arithmetic works for element two million, and it costs the same. Indexing `a[i]` is the formula `start + i * size`, and the program confirmed the formula on its own output when I subtracted the addresses (`a[2] - a[0] = 8 bytes`).

Remember this shape, because Python's `list` does not have it. A Python list stores a row of pointers, and the integers themselves live elsewhere, one separate object each. Section 2.1.2 measures what that costs.

## 2.1.1.3 A pointer is a value that holds an address

The program above printed addresses, but it did not store one. The next step is to keep an address in a variable, which gives us the thing the section title is about. A **pointer** is a value whose contents are an address. In Rust the common spelling is a reference such as `&u32`, which Chapter 13 covers properly. For this page, a reference is a pointer that the compiler checks.

```rust
let p: &u32 = &a[1];
println!("p holds {:p}, *p = {}", p, *p);
println!("size_of::<&u32>() = {}", size_of::<&u32>());
```

```text
p holds 0x7ffe3f3cf6a4, *p = 20
size_of::<&u32>() = 8
```

Three things are in that output, and each is a separate idea.

First, `p` holds `0x7ffe3f3cf6a4`, which is the address of `a[1]` from the table above. The variable `p` is not the number 20. It is the position where the number 20 lives.

Second, `*p` is how you follow the pointer, and it is called **dereferencing**. Trace what the machine does. It reads the eight bytes of `p` to learn the address, `0x...f6a4`. It goes to that address. It reads four bytes there, because the type of `p` says "a `u32` lives at the target", and four bytes is the size of a `u32`. It interprets those four bytes as a number and gets 20. This is why a pointer has a type even though it is "just an address". The address says where to go; the type says how many bytes to read and what they mean. Hand the same address to code that believes it points at something else and it will read the wrong amount in the wrong way.

Third, `size_of::<&u32>()` is 8. The pointer is eight bytes, no matter what it points to. The Rust Reference says that pointers to sized types have the same size and alignment as `usize`, and `usize` is the integer type that is as wide as an address on the machine; on this machine, `size_of::<usize>()` printed 8 as well, since this is a 64-bit system. A pointer to a four-byte integer and a pointer to a four-gigabyte buffer both take eight bytes. That is the whole trick behind sharing: you can hand a function a huge value by handing it eight bytes.

Python has the same thing, hidden. CPython's `id()` function returns, in the documentation's words under "CPython implementation detail", the address of the object in memory. A Python variable is a name bound to a pointer that the interpreter follows for you on every use. When section 1.1 says Python never lets you hold a raw address, it means the pointer exists but cannot be pointed at the wrong place by your code.

## 2.1.1.4 Which addresses may a program touch?

Not every number is a usable address. A process does not see the machine's memory directly; the operating system gives it a private map of address ranges, called regions, each marked with what the program may do there: read, write, or execute. Linux lets a process read its own map from the file `/proc/self/maps`. I wrote a program that prints one address from each place a value can live and then prints the map lines that contain them:

```rust
static GREETING: &str = "host: a.example";

fn main() {
    let local = 5u8;
    let boxed = Box::new(5u8);
    println!("local  {:p}", &local);
    println!("boxed  {:p}", &*boxed);
    println!("static {:p}", GREETING.as_ptr());
    println!("code   {:p}", main as fn());
    // ...then read /proc/self/maps and print the lines whose range
    // contains one of those four addresses
}
```

A `Box::new(5u8)` asks the allocator for heap memory and returns a pointer to it; the next page explains the heap. A `static` is data baked into the program file. The run printed:

```text
local  0x7ffe3f3cf637
boxed  0x57cd0bb86d60
static 0x57cd08c55d86
code   0x57cd08c647f0
57cd08c4f000-57cd08c64000 r--p ...   a1
57cd08c64000-57cd08ca2000 r-xp ...   a1
57cd0bb86000-57cd0bba7000 rw-p ...   [heap]
7ffe3f3b0000-7ffe3f3d2000 rw-p ...   [stack]
```

I trimmed the middle columns and the long file path. Each line starts with a range of addresses and then a code for permissions: `r` for read, `w` for write, `x` for execute, and `p` for private to this process. Match each printed address to its region:

| Value | Address starts with | Falls in the region | Permissions |
|---|---|---|---|
| `static` string | `0x57cd08c5...` | first line | read only |
| the code of `main` | `0x57cd08c6...` | second line | read and execute |
| the boxed byte | `0x57cd0bb8...` | `[heap]` | read and write |
| the local variable | `0x7ffe3f3c...` | `[stack]` | read and write |

The map explains the crash, now that we have the vocabulary. A program is allowed to touch addresses inside its regions, and only in the ways the permissions say. Reaching for an address in no region, or writing to a read-only one, makes the processor report a fault to the operating system, which by default ends the process. That is a segmentation fault. The dangling pointer from section 1.1 held an address that had once been inside a region the program used, and the later access either landed outside any region or on memory that now meant something else. The number in the debugger was an address, and the process had no permission to touch it.

Two cautions about this picture. The exact numbers change from run to run: two runs of the same program printed `0x7ffd45f7fb30` and `0x7ffe3f3cf6a0` for the first array element (the second is from the single run that produced every listing on this page, which is why its addresses share a prefix with the memory map; the first is from an earlier run of the same program). On this machine `/proc/sys/kernel/randomize_va_space` is `2`, which the Linux kernel documentation describes as randomizing the addresses of the stack, the heap and the code of position-independent programs on every start. It is a security feature, and it means that no program should ever depend on a particular address value. And the map is the operating system's view of a Linux process; other systems have the same idea with different tools to display it.

## 2.1.1.5 Null, and what a pointer promises

Two special conditions deserve names before the page ends, because Rust treats both as things the language removes. A **null pointer** is a pointer holding the address 0, conventionally meaning "no value here". C uses it everywhere, and dereferencing it is a bug that C does not stop you from writing. Rust's references are never null. When you want "maybe a value", you write `Option<&u32>`, and the compiler makes you handle the empty case before you can dereference. This has no run-time cost: I checked that `size_of::<Option<&u32>>()` is 8, the same as `&u32`. The standard library documents this as a guarantee: for a reference to a sized type, `Option<&T>` has the same size as `&T`, and `None` is the all-zero bytes, the address 0 that a reference can never otherwise hold ([section 1.3](QA-1.3-zero-cost-abstractions.md) met it first).

A **dangling pointer** is the other one: a pointer whose address was valid when the pointer was made and no longer is, as in the crash. The Rust Reference lists accessing a dangling or misaligned place as undefined behavior, the same category section 1.1 described. Everything in Chapters 12 and 13 is the rule set that stops a Rust reference from ever being in that state.

## 2.1.1.6 Try it yourself

1. An array `[u64; 4]` starts at address `0x1000`. At what address is `a[3]`? Predict it, then check it by writing a program that subtracts two element addresses.
2. Predict `size_of::<Option<&u64>>()`, `size_of::<Option<u64>>()` and `size_of::<Option<u8>>()`. One of them is not what a quick guess says. Run it.
3. `0x0102u16` is a two-byte number. What does `.to_ne_bytes()` give on this machine, and what does `.to_be_bytes()` give? What does `u32::from_be_bytes([1, 2, 3, 4])` print in hexadecimal, and `from_le_bytes` with the same input?
4. In Python, build `a = [i + 1000 for i in range(5)]` and print the differences between `id(a[i + 1])` and `id(a[i])`. Compare them with what you would see for a Rust `[u32; 5]`, and say why they differ.

**Solutions.**

1. `a[3]` is at `0x1000 + 3 * 8 = 0x1018`. The program I ran subtracted the first and last element addresses of a `[u64; 4]` and printed `24 bytes (= 0x18)`. The absolute addresses change per run, which is why the check compares a difference.
2. The answers are 8, 16 and 2. `Option<&u64>` is 8 because the empty case reuses the address 0, so no extra space is needed. `Option<u64>` has no unused bit pattern to borrow, since every one of the 2^64 patterns is a valid `u64`, so it needs a separate tag, and alignment rounds the total up to 16. `Option<u8>` is 2: one byte for the tag and one for the value. Section 2.1.3 explains the rounding.
3. `.to_ne_bytes()` printed `[2, 1]` and `.to_be_bytes()` printed `[1, 2]`. `u32::from_be_bytes([1, 2, 3, 4])` is `0x1020304`, reading the first byte as the most significant. `from_le_bytes` with the same input printed `0x4030201`. The same four bytes mean different numbers under different byte orders, which is why file and network formats state their order.
4. The differences I printed were `[-1015072, 2144, -2272, 224]`. They are irregular, and some are negative, because a Python list stores pointers and each integer is a separate object that the interpreter placed wherever its allocator found room. The Rust array has a constant difference of 4 between neighbors. The next page measures what the irregular layout costs.

## Closing thought

An address is only a position, and a pointer is only a value that remembers one; everything else people say about pointers, their danger and their speed, follows from that. The crash at 3 a.m. was a program asking for the contents of a position it no longer had the right to read.

Next, the two main places where such positions come from: the stack and the heap.

## Sources

- [The Rust Reference, Type layout](https://doc.rust-lang.org/reference/type-layout.html): array layout (element n at offset `n * size_of::<T>()`), that pointers to sized types have the size and alignment of `usize`, and that alignment and size are properties of every value.
- [The Rust Reference, Behavior considered undefined](https://doc.rust-lang.org/reference/behavior-considered-undefined.html): that accessing a dangling place or a place based on a misaligned pointer is undefined behavior.
- [std::option, Representation](https://doc.rust-lang.org/std/option/index.html): the guarantee that `Option<&T>` for a sized `T` has the same size as `&T`, with `None` as all-zero bytes (the null pointer optimization).
- [Python built-in functions, `id()`](https://docs.python.org/3/library/functions.html#id): the statement that in CPython `id()` is the address of the object in memory.
- [The Linux kernel, `/proc/sys/kernel`: `randomize_va_space`](https://docs.kernel.org/admin-guide/sysctl/kernel.html): what the values 0, 1 and 2 mean for address space randomization.

Everything labelled as printed or run was compiled with `rustc` 1.99.1 (edition 2024, `-O`) and run on x86-64 Linux with a 64-bit address size; the Python measurement used CPython 3.12.3. The map listing was read from `/proc/self/maps` on the same machine, and its permission codes follow the Linux `proc` convention. The incident framing is a continuation of the hypothetical ingest-service scenario from section 1.1, not a real outage.

Verified on: 2026-12-12
