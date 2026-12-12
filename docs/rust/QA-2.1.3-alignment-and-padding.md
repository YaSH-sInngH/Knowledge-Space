# 2.1.3 Alignment and Padding: How Big Is a Value, Really?

The ingest team's routing cache holds two million routes. A route is three small facts: whether the route is active (a yes or no), a numeric host id, and a shard number. The capacity planner adds up the fields: one byte for the flag, eight bytes for the `u64` id, one byte for the shard, ten bytes in all. Two million routes at ten bytes is 20 MB, so a 32 MB budget looks comfortable.

The routes are shared with the C extension of section 1.1, so the struct is declared in the C layout. Then the service is deployed and the memory graph climbs to 48 MB. Nobody has leaked anything. The cache simply takes 28 MB more than the arithmetic said it would, and the question is where the extra bytes are hiding. The answer is that a value's size is not the sum of its fields, and this page explains why. Every number below was produced by a program compiled and run for this page.

## 2.1.3.1 Predict, then measure

Define the route as a Rust struct and ask the compiler how big it is. `size_of` and `align_of` report a type's size and alignment in bytes, and `offset_of!` reports how far from the start of the struct a given field begins:

```rust
use std::mem::{align_of, offset_of, size_of};

#[repr(C)]
struct RouteC { active: bool, id: u64, shard: u8 }

struct RouteRust { active: bool, id: u64, shard: u8 }
```

The two structs have identical fields in identical order. The only difference is the line `#[repr(C)]`, an attribute that tells the compiler to lay the fields out the way a C compiler would, which matters when Rust must share memory with C code like the extension in [section 1.1](QA-1.1-the-three-goals-safety-speed-concurrency.md). I printed what the compiler decided:

```text
RouteC:      size=24 align=8  active@0 id@8 shard@16
RouteRust:   size=16 align=8  active@9 id@0 shard@8
```

Neither number is 10. The `RouteC` layout is 24 bytes, and the plain Rust one is 16. Multiply by two million and the cache is 48,000,000 bytes with the C layout, which is the 48 MB on the graph, and 32,000,000 bytes with Rust's own layout. The same arithmetic gives 20,000,000 for the sum of the fields. Python can show the same effect, because its `struct` module, which packs values into bytes, follows the platform's alignment rules by default (the trailing `0Q` in the first format is explained in section 2.1.3.7):

```text
struct.calcsize('@BQB0Q')  -> 24   native layout
struct.calcsize('=BQB')    -> 10   standard sizes, no alignment
```

The gap between 10 and 24 is made of bytes that hold nothing. The next sections explain why they are there, who decides where they go, and how to get some of them back.

## 2.1.3.2 The rule: a value must sit at an address that suits it

Section 2.1.1 described memory as numbered boxes. **Alignment** is a rule about which box numbers a value may start at. The Rust Reference states it this way: "A value of alignment n must only be stored at an address that is a multiple of n." A value with alignment 1 can start anywhere. A value with alignment 4 must start at an address divisible by 4, and one with alignment 8 at an address divisible by 8. Alignment is always a power of two. For the integers I checked on this machine, alignment equals size: `align_of::<u8>()` printed 1, `align_of::<u32>()` printed 4, `align_of::<u64>()` printed 8. The Reference warns that this is platform-specific, for example some 32-bit platforms align a `u64` to only 4.

A struct needs a rule of its own, because it contains several values at once. The Reference gives the algorithm for `#[repr(C)]` structs, and it is short enough to follow with a pencil. Start with a current offset of 0. For each field in declaration order, if the current offset is not a multiple of that field's alignment, skip forward until it is, and put the field there. Then move the current offset past the field. At the end, the struct's alignment is the largest alignment among its fields, and its size is the current offset rounded up to a multiple of that alignment.

Trace it for `RouteC { active: bool, id: u64, shard: u8 }`:

| Step | Field (size, alignment) | Current offset before | Skip | Field placed at | Offset after |
|---|---|---:|---:|---:|---:|
| 1 | `active` (1, 1) | 0 | 0 | 0 | 1 |
| 2 | `id` (8, 8) | 1 | 7 | 8 | 16 |
| 3 | `shard` (1, 1) | 16 | 0 | 16 | 17 |

After step 1 the offset is 1. The next field is `id`, which needs a multiple of 8, and 1 is not one, so the layout skips 7 bytes to reach 8. Those seven bytes are **padding**: space that belongs to the struct and holds nothing. After step 3 the offset is 17. The struct's alignment is 8 (the largest field alignment, from `id`), and the next multiple of 8 at or above 17 is 24. So the size is 24, which matches the printed `size=24`, and the field positions match the printed `active@0 id@8 shard@16`. Drawn out:

```text
 offset:  0  1        8              16 17          24
          +--+--------+--------------+--+------------+
          |a | pad(7) |     id       |sh| pad (7)    |
          +--+--------+--------------+--+------------+
           1    7          8           1      7
           = 10 bytes of data, 14 bytes of padding
```

That diagram is the answer to the capacity puzzle: out of 24 bytes per route, 10 are data and 14 are padding. Two million routes carry 28,000,000 bytes of padding, which is exactly the gap between 20 MB and 48 MB.

## 2.1.3.3 Why the padding at the end?

The seven bytes after `shard` can look unnecessary. Nothing follows `shard` inside the struct, so nothing needs to be aligned there. The reason is arrays. Suppose the struct were only 17 bytes, and the cache stored routes in a `Vec<RouteC>`, one after another. The second route would start at offset 17, which is not a multiple of 8, so its `id` field would start at `17 + 8 = 25`, which is not a multiple of 8 either. The rule would be broken for every element except the first.

Rounding the size up to a multiple of the struct's alignment fixes that. With a size of 24, the second route starts at 24 and its `id` at 32, the third at 48 and its `id` at 56, and every `id` is a multiple of 8. The Reference ties the two ideas together: the size of a value is "the offset in bytes between successive elements in an array with that item type including alignment padding", and it "is always a multiple of its alignment". I checked the array arithmetic by asking for `size_of::<[RouteC; 3]>()`, and it printed `72`, which is `3 * 24`.

## 2.1.3.4 What happens when the rule is broken

So far this is a rule about layout. Does a program that ignores it actually fail? I wrote a small program that creates an address that is not a multiple of 4 and reads a `u32` from it. Reading through a raw pointer requires `unsafe`, which Rust uses to mark code the compiler cannot check; this page uses it only as a demonstration, and Chapter 59 of the roadmap explains it properly.

```rust
let bytes = [0u8; 16];
let base = bytes.as_ptr();
let p = unsafe { base.add(1) } as *const u32;   // address is odd
println!("address {:p}, multiple of 4? {}", p, (p as usize) % 4 == 0);
let v = unsafe { p.read_unaligned() };          // the careful read
println!("read_unaligned ok: {v}");
let w = unsafe { *p };                          // the plain read
println!("plain read: {w}");
```

Built without optimizations (a debug build), the run ended like this:

```text
address 0x7ffdf04cd471, multiple of 4? false
read_unaligned ok: 0

thread 'main' (746023) panicked at m1.rs:9:22:
misaligned pointer dereference: address must be a multiple of 0x4 but is 0x7ffdf04cd471
```

Built with `-O`, the same source printed `plain read: 0` and exited normally.

Read those two outcomes together, because they are the lesson. The address was wrong in both builds. In the debug build the compiler had inserted a check and the program stopped with a clear message. In the optimized build the check was gone, my x86-64 processor performed the read anyway, and the program kept going as if nothing were wrong. The Rust Reference lists accessing a place "based on a misaligned pointer" as undefined behavior, the category from section 1.1: the language promises nothing, and "it happened to work on my machine" is one of the things that undefined behavior is allowed to look like. The careful read, `read_unaligned`, is the escape hatch that is allowed for such addresses, and it succeeded in both builds.

Why do processors care about alignment at all? The Linux kernel documentation gives part of the answer from the other side: it describes architectures "where unaligned accesses cause traps", naming `arc`, `parisc` and `loongarch` as those where a sysctl controls whether the kernel emulates them. On those machines a misaligned access is an error handled by the operating system. On x86-64, which I ran this on, the processor accepts it. I did not measure its speed, so I will not claim a cost for it. The portable position, and the language's, is that code must keep addresses aligned and treat anything else as undefined.

## 2.1.3.5 Who chooses the order: getting bytes back

The `RouteRust` row of the first printout is smaller, 16 against 24, with the same fields. The compiler placed them as `id@0 shard@8 active@9`, putting the eight-byte field first. This is allowed because the default representation, called `repr(Rust)`, makes no promise about field order. The Reference states that the fields must not overlap and must be aligned, and that "the ordering does not have to be the same as the order in which the fields are specified." The compiler picked an order, and padding fell to 6 bytes at the end, since `0 + 8 + 1 + 1 = 10` rounds up to 16 for an alignment of 8.

You can do the same by hand when you need `repr(C)`, by listing the biggest fields first. I defined `RouteSorted { id: u64, active: bool, shard: u8 }` with `repr(C)` and measured `size=16`, with `id@0 active@8 shard@9`. The ordering rule of thumb, large alignment first, comes from the trace in section 2.1.3.2: padding appears when a small field is followed by a large one, so avoid that pattern.

Here is a second struct to practice on. I computed `#[repr(C)] struct A { a: u8, b: u32, c: u16 }` by hand: `a` at 0, skip 3 to reach 4 for `b`, `b` occupies 4 to 7, `c` at 8 (a multiple of 2), end offset 10, struct alignment 4, rounded size 12. The compiler agreed with `size=12 align=4 a@0 b@4 c@8`. Reordered as `b, c, a`, the fields land at 0, 4 and 6, the end offset is 7, and the size rounds up to 8, which is also what the compiler printed. Without `#[repr(C)]` the compiler does that reordering for you: the same three fields declared in the order `a, b, c` in a plain struct measured `size=8`, not 12. The attribute is what makes the declaration order binding, which is why it was on `A` and `B` in my run.

The reordering has a limit. The data bytes are still 10 per route, and 16 bytes per route is the smallest honest layout while the type keeps an 8-byte alignment, which saves 16 MB over the 24-byte layout on two million routes. Padding bytes inside a type can be shrunk by ordering; the alignment of the whole type remains.

## 2.1.3.6 Removing padding altogether, and its price

If 6 bytes remain and the data is 10 bytes, what about asking for exactly 10? The `packed` modifier lowers alignment so that no padding is needed:

```rust
#[repr(C, packed)]
struct RoutePacked { active: bool, id: u64, shard: u8 }
```

It compiles, and the size is 10 with alignment 1, which I printed as `size=10 align=1`. But the compiler now refuses a perfectly ordinary line:

```rust
let r = RoutePacked { active: true, id: 7, shard: 3 };
let p = &r.id;
println!("{}", p);
```

```text
error[E0793]: reference to field of packed struct is unaligned
 --> p1.rs:6:13
  |
6 |     let p = &r.id;
  |             ^^^^^
  |
  = note: this struct is 1-byte aligned, but the type of this field may require higher alignment
  = note: creating a misaligned reference is undefined behavior (even if that reference is never dereferenced)
  = help: copy the field contents to a local variable, or replace the reference with a raw pointer and use `read_unaligned`/`write_unaligned` (loads and stores via `*p` must be properly aligned even when using raw pointers)
```

Read the message as the result of the rule from 2.1.3.2. In the packed struct, `id` sits at offset 1, and a reference to a `u64` must be a multiple of 8. A reference to it would be a misaligned pointer, which section 2.1.3.4 showed is undefined behavior, so the compiler declines to create one. The first help line shows what is allowed: copy the field into a local variable, as in `let id = r.id;`, which printed `7` when I ran it. The saving of six bytes per route costs the ability to borrow the field, and every access becomes a copy. Packed layouts exist mainly for matching an external byte format exactly, and they should not be the first tool for shrinking a cache.

## 2.1.3.7 The memory layout is not the wire format

The packed struct raises a tempting idea. The Python side of the ingest service writes routes to a file as 10-byte records. Could Rust read the file by treating the bytes as a `RoutePacked`? The experiment says what to do instead. Python wrote one record:

```python
struct.pack('<BQB', 1, 2_000_000, 3)
```

The format string begins with `<`, which in Python's `struct` module means little-endian byte order with standard sizes and no alignment, so Python adds no padding. The file holds exactly ten bytes, and `xxd` printed them:

```text
00000000: 0180 841e 0000 0000 0003
```

In order, they are `01` for the flag, then `80 84 1e 00 00 00 00 00` for the id, then `03` for the shard. Now the Rust reader, built in two steps. First it needs the id out of bytes 1 to 8. The slice `bytes[1..9]` selects the bytes at positions 1 through 8, because the end of a Rust range is excluded. The call `.try_into().unwrap()` converts that slice into an array of exactly eight bytes, and `u64::from_le_bytes` interprets the array as a little-endian number. Then the flag and the shard are single bytes:

```rust
struct Route { active: bool, id: u64, shard: u8 }

fn parse(bytes: &[u8; 10]) -> Route {
    let active = bytes[0] != 0;
    let id = u64::from_le_bytes(bytes[1..9].try_into().unwrap());
    let shard = bytes[9];
    Route { active, id, shard }
}
```

Trace the input. `bytes[0]` is `0x01`, which is not zero, so `active` is `true`. The id bytes `80 84 1e 00 00 00 00 00` are read least significant first, so the value is `0x1e8480`, which is 2,000,000. `bytes[9]` is `0x03`, the shard. The program printed `active=true id=2000000 shard=3`, and then `in memory: 16 bytes, on the wire: 10 bytes`, since the in-memory `Route` has Rust's layout while the file has no padding at all.

This is the correct split. The file format is a contract between programs, fixed byte by byte: sizes, order and endianness, with no padding. The in-memory layout is a decision the compiler is free to make and to change between compiler versions, and the Reference says layout "can be changed with each compilation". Reading bytes by position and converting each field produces the same result on every machine and does not depend on either side's padding. The same discipline applies to the C extension from section 1.1: if both sides must share a struct in memory, mark it `repr(C)` on the Rust side and match the C declaration field for field. I confirmed that Python's `ctypes` module, which describes C structs, gives the same answer as `repr(C)` for the route: `ctypes.sizeof` printed `24`, with offsets `0, 8, 16`.

Python's `struct` module has one more detail that connects to the trace in 2.1.3.2. The native format `'@BQB'` gave `17`, not 24, because Python adds padding only between members and never at the end, unlike C. The Python documentation's remedy is to end the format with a type code and a count of zero, as in `'@BQB0Q'`, which gave `24`, the same as `ctypes` and Rust's `repr(C)`.

## 2.1.3.8 Try it yourself

1. By hand, compute the size and field offsets of `#[repr(C)] struct B { b: u32, c: u16, a: u8 }` and of `#[repr(C)] struct A { a: u8, b: u32, c: u16 }` above using the algorithm. Then check them with `size_of` and `offset_of!`.
2. `#[repr(C)] struct S { id: u64, f: [u8; N] }` has an eight-byte `id` followed by `N` single bytes. Predict the size for `N = 7`, `8` and `9`, and explain the jump.
3. How many bytes does a `Vec` of two million `RouteC` values occupy in the heap block, and how many for the default layout? How many bytes of that are padding in each case, given 10 bytes of data per route?
4. The wire format places the id at byte offset 1. Write `u32::from_le_bytes`-style code to read a `u32` that starts at byte offset 1 of the array `[9u8, 1, 0, 0, 0, 7, 7, 7]` without any `unsafe`. What does it print, and why is this fine when `*p` on the same address was not?

**Solutions.**

1. For `B`: `b` (4, 4) at 0, offset 4; `c` (2, 2) at 4, offset 6; `a` (1, 1) at 6, offset 7. The alignment is 4, and 7 rounds up to 8, so the size is 8. For `A`: `a` at 0, offset 1; `b` needs a multiple of 4, skip 3, at 4, offset 8; `c` at 8, offset 10; rounding up to a multiple of 4 gives 12. The program printed `A: size=12 align=4 a@0 b@4 c@8` and `B: size=8 align=4 b@0 c@4 a@6`. Same three fields, a third smaller after reordering.
2. 7 gives 15 bytes of content, rounded to 16. 8 gives 16 exactly, so 16. 9 gives 17, rounded up to 24. The size is a multiple of 8 because the alignment is 8, so adding one byte past a boundary adds a whole 8. I measured `16`, `16` and `24`.
3. The `RouteC` vector is `2,000,000 * 24 = 48,000,000` bytes, of which `2,000,000 * 14 = 28,000,000` are padding. The default layout is `2,000,000 * 16 = 32,000,000` bytes, with `2,000,000 * 6 = 12,000,000` padding. The data itself is 20,000,000 bytes in both. The program printed 48000000, 32000000 and 20000000 for the three totals. (The vector's own 24-byte header is not included.)
4. `u32::from_le_bytes(buf[1..5].try_into().unwrap())` reads bytes `01 00 00 00` as a little-endian number and printed `u32 at offset 1 = 1`. It is fine because the bytes are copied, one at a time, into a new `u32` that the compiler places at a properly aligned address. The dereference `*p` asked the processor to read four bytes straight from an odd address, which is the access that the rules forbid.

## Closing thought

A value's size is the room it needs plus the room the machine's rules demand around it, and the second part is often the larger. Designing a record means choosing field order for the compiler's layout in memory and choosing a separate, explicit layout for bytes that leave the process.

That completes the picture of what a program's memory looks like: numbered bytes, addresses held in pointers, a stack that follows function calls, a heap for everything of unknown size, and alignment that decides how big each value turns out to be. The next section, 2.2, asks what it means to copy a value versus to share one.

## Sources

- [The Rust Reference, Type layout](https://doc.rust-lang.org/reference/type-layout.html): the definition of alignment and size (including that a size is a multiple of its alignment), the `repr(C)` field-offset algorithm, the unspecified field order of the default representation, `packed`, and that references to unaligned fields are not allowed.
- [The Rust Reference, Behavior considered undefined](https://doc.rust-lang.org/reference/behavior-considered-undefined.html): that accessing a place based on a misaligned pointer is undefined behavior.
- [Python `struct`, Byte Order, Size, and Alignment](https://docs.python.org/3/library/struct.html#byte-order-size-and-alignment): native versus standard alignment, that padding is added only between members (use a trailing zero-count code to pad the end), and that x86-64 is little-endian.
- [The Linux kernel, `/proc/sys/kernel`: `unaligned-trap`](https://docs.kernel.org/admin-guide/sysctl/kernel.html): that some architectures trap on unaligned accesses.
- [std::mem::size_of](https://doc.rust-lang.org/std/mem/fn.size_of.html), [align_of](https://doc.rust-lang.org/std/mem/fn.align_of.html) and [offset_of!](https://doc.rust-lang.org/std/mem/macro.offset_of.html): the functions used to measure layouts, and the caution that alignment values are platform-dependent.
- [Python `ctypes`, Structures and unions](https://docs.python.org/3/library/ctypes.html#structures-and-unions): `ctypes.Structure` and `sizeof`, used for the comparison with `repr(C)`.

All Rust programs were compiled with `rustc` 1.99.1, edition 2024, and run on x86-64 Linux; the debug build of the misaligned-read program is plain `rustc`, and the other outcome used `-O`. Sizes and offsets for primitive types are platform-specific, and `repr(Rust)` layouts, including the reordering observed here, are not guaranteed and may differ between compiler versions. The Python measurements used CPython 3.12.3. The routing cache, its 20 MB estimate and the 48 MB graph are a hypothetical scenario written for this page, with arithmetic from the measured sizes.

Verified on: 2026-12-12
