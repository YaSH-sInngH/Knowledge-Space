# 2.2 Value vs Reference; Copying vs Sharing

The ingest service keeps a list of backends it may route batches to: `["a.example", "b.example", "c.example"]`. Each worker gets the list and works through its own queue. One worker notices that `b.example` is refusing connections, so inside its function it removes `b.example` from "its" list and carries on, pleased to have kept a dead backend out of its way.

Ten minutes later the other two workers start failing, too. They never saw `b.example` fail, but it is gone from their list, so every batch that should have gone there is routed elsewhere and the load on `a.example` doubles. The author of the fix is baffled: "I only changed my list." They did not have a list of their own. Whether the other workers had the same list or a different one depends on a distinction that Python lets you ignore for years, and that Rust forces you to state in every function signature: is a variable the thing itself, or a way to reach the thing, and does handing it on copy the thing or share it?

This page works that out with the backend list, first in Python, where the bug lives, and then in Rust, where the same questions have precise answers. Every output below came from programs run for this page.

## 2.2.1 What "my list" meant in Python

Start with the assignment that created the trouble. The worker received the list and gave it a second name:

```python
backends = ["a.example", "b.example", "c.example"]

def drop_b(cfg):
    cfg.remove("b.example")

view = backends
print("same object:", view is backends)
drop_b(view)
print("backends after worker edit:", backends)
```

```text
same object: True
backends after worker edit: ['a.example', 'c.example']
```

The Python Reference says that assignment statements are used to "(re)bind names to values". The statement `view = backends` did not make a list. It made a second name for the list that `backends` already named, which is why `view is backends` is `True`: the `is` operator compares identity, and the data model says an object's identity "never changes once it has been created; you may think of it as the object's address in memory." Section 2.1.1 described the address; here we see that in Python the variable holds the address and the interpreter follows it for you. Two names holding one address is **sharing**: a change made through either name is a change to the one object, so one worker's `drop_b(view)` edited the list everyone could see. (In the story every worker was handed the same list object, so the other workers' names were also names for it.)

The opposite is **copying**: making a second object with the same contents, so that a change to one cannot reach the other. In Python you ask for a copy explicitly:

```python
view = list(backends)
drop_b(view)
print("copy edit -> view:", view, " original:", backends, " same object:", view is backends)
```

```text
copy edit -> view: ['a.example', 'c.example']
original: ['a.example', 'b.example', 'c.example']
same object: False
```

`list(backends)` builds a new list and fills it with the same entries. Now `view is backends` is `False`, and the worker's edit stays in the worker's list. This is the fix for the bug, and it costs a new list per worker. The two operations are different in kind, so it helps to name them so that you ask for the right one: sharing is cheap and visible to everyone; copying costs time and memory and isolates.

## 2.2.2 Copies can still share

The copy above solved the problem for a flat list, and a nested structure tests whether you understand what it did. Suppose the routes are grouped by region, each region holding a list of hosts, and a worker takes a copy of the outer dictionary:

```python
routes = {"eu": ["a.example", "b.example"], "us": ["c.example"]}
shallow = dict(routes)
shallow["eu"].append("z.example")
print("shallow copy edit -> original eu:", routes["eu"])
print("inner lists same object:", shallow["eu"] is routes["eu"])
```

```text
shallow copy edit -> original eu:
  ['a.example', 'b.example', 'z.example']
inner lists same object: True
```

The copy is real: `shallow` is a different dictionary. But the dictionary does not contain lists, it contains references to lists, and a copy of the dictionary copies the references. The two dictionaries now have separate tables pointing at the same two lists. The Python `copy` module names this exactly: "A shallow copy constructs a new compound object and then (to the extent possible) inserts references into it to the objects found in the original." A **deep copy**, the same documentation says, "constructs a new compound object and then, recursively, inserts copies into it of the objects found in the original." Using `copy.deepcopy(routes)`, the same edit left the original `['a.example', 'b.example']` and changed only the copy. The module's docs also give the cost of deep copying: it "may copy too much, such as data which is intended to be shared between copies."

Two more behaviors complete the picture, because they decide whether a change shows up for other holders of the same object:

```python
x = 5; y = x; y += 1            # x is 5, y is 6
a = [1, 2]; b = a; b += [3]     # a and b are both [1, 2, 3], same object
a = (1, 2); b = a; b += (3,)    # a is (1, 2), b is (1, 2, 3), different objects
```

An integer cannot be changed after it is created, so `y += 1` has to create a new integer and rebind `y` to it; `x` still names the old one. A list can be changed, and the Reference says that for an augmented assignment "when possible, the actual operation is performed in-place", so `b += [3]` modified the list that `a` also names. A tuple is immutable, so `b += (3,)` built a new tuple. Whether sharing is harmless therefore depends on whether the shared object can change, a property Python calls **mutable** or **immutable**. The backends bug needed both sharing and mutation. Remove either and it disappears.

## 2.2.3 A variable that holds the thing itself

Now the Rust side. Section 2.1 established that a variable occupies some bytes in a stack frame. The question for each language is what those bytes contain. In Python they always contain a pointer to an object elsewhere. In Rust they contain the value itself: a `u32` variable's four bytes are the number. A language where the variable holds the value is said to have **value semantics**, and one where the variable holds a pointer to the value has **reference semantics**. Rust has the first by default and gives you the second as a separate, explicit tool, the reference `&`.

The consequence shows up when you assign. In Rust, `let mut b = a;` takes the bytes of `a` and puts them into `b`:

```rust
let a: u32 = 7;
let mut b = a;
b += 1;
println!("u32:    a={a} b={b}  &a={:p} &b={:p}", &a, &b);

let arr = [1u8, 2, 3, 4];
let mut arr2 = arr;
arr2[0] = 9;
println!("array:  arr={arr:?} arr2={arr2:?}  &arr={:p} &arr2={:p}", &arr, &arr2);
```

```text
u32:    a=7 b=8  &a=0x7fff629f2174 &b=0x7fff629f2178
array:  arr=[1, 2, 3, 4] arr2=[9, 2, 3, 4]
        &arr=0x7fff629f217c &arr2=0x7fff629f213c
```

Compare the addresses. `a` and `b` are at different addresses, four bytes apart, and changing `b` left `a` at 7. The array was copied in full: `arr2` is a second set of four bytes elsewhere in the frame, and writing `9` into it did not touch `arr`. There is no way for the edit of one to leak into the other, because there is no object between them for both to point at. The `let b = a;` line is a copy, and the size of what is copied is the size of the value. The Rust Book describes types like these as "stored entirely on the stack, so copies of the actual values are quick to make", and says a type with the `Copy` trait, a marker the compiler checks, is "trivially copied" and stays valid after assignment.

Sharing, in Rust, has its own syntax. `&a` means "the address of `a`", and the variable that holds it is a **reference**, the compiler-checked pointer from section 2.1.1:

```rust
let r1 = &a;
let r2 = &a;
println!("refs:   r1={:p} r2={:p} &a={:p} same={}", r1, r2, &a, std::ptr::eq(r1, r2));
```

```text
refs:   r1=0x7fff629f2174 r2=0x7fff629f2174
        &a=0x7fff629f2174 same=true
```

`r1`, `r2` and `a` all name the same location, which is `a`'s address from the previous output. This is what Python's `view = backends` did, with one difference that decides the bug: Rust marks the sharing in the type. A plain `&` is a **shared reference**, and the compiler forbids changing the data through it. I rewrote the buggy worker with `&Vec<String>` as its parameter, the way a Python programmer would write a function that is handed the list:

```rust
fn drop_b(cfg: &Vec<String>) {
    cfg.retain(|h| h != "b.example");
}
```

The call to `retain` keeps only the entries for which the small function `|h| h != "b.example"` returns true. That `|h| ...` form is a closure, an anonymous function written inline (Chapter 26); here `h` is each host in turn, and the closure says "keep it unless it is `b.example`".

```text
error[E0596]: cannot borrow `*cfg` as mutable, as it is behind a `&` reference
 --> cfg1.rs:2:5
  |
2 |     cfg.retain(|h| h != "b.example");
  |     ^^^ `cfg` is a `&` reference, so it cannot be borrowed as mutable
  |
help: consider changing this to be a mutable reference
  |
1 | fn drop_b(cfg: &mut Vec<String>) {
  |                 +++
```

The program would not compile. The worker's edit is the exact change that broke the other workers, and Rust refuses it at compile time unless the function declares, in its signature, that it will modify what it is given. With `&mut Vec<String>`, which is a **mutable reference**, the function compiles, and the caller has to write `drop_b(&mut view)` to call it, so the intent is visible at the call site. The rules about when you may hold a `&` and a `&mut` at once are the subject of Chapter 13. For now the point is that Python's two operations, share and copy, are two different spellings in Rust, and the choice is written down:

```rust
let mut private = backends.clone();   // a copy, like list(backends)
drop_b(&mut private);

let mut shared = backends;            // not a copy: see the next section
drop_b(&mut shared);
```

Running the full program printed `private: ["a.example", "c.example"]` and `backends: ["a.example", "b.example", "c.example"]` for the first pair, so the clone isolated the edit, and `shared after in-place edit: ["a.example", "c.example"]` for the second.

## 2.2.4 What is the cost of copying?

If a copy is the safe default for plain values, why not copy everything? Section 2.1.2 gave one hint: a heap value's size is unbounded. To see the cost directly, I defined a one-million-byte struct, `Batch`, and called a function two ways: passing the `Batch` by value, which copies its million bytes into the function's frame, and passing `&Batch`, which passes an eight-byte pointer. The function only reads one byte:

```text
size_of Batch = 1000000, size_of &Batch = 8
round 1: by value 22.65 us/call | by reference 0.0012 us/call
round 2: by value 22.87 us/call | by reference 0.0012 us/call
round 3: by value 22.68 us/call | by reference 0.0012 us/call
```

The by-value call took about 22.7 microseconds and the by-reference call about 1.2 nanoseconds, because it passes eight bytes instead of a million: nearly 19,000 times faster for the same read. These are one machine's figures, and the compiler can sometimes avoid a copy it can prove unnecessary, so do not take the ratio as a promise. What it shows is the proportion: copying costs time in proportion to the size of the value, and sharing costs the size of a pointer, however big the value is. This is why large values are shared and small ones, a few bytes, are copied.

That also exposes where Python's design sits. Python shares everything, so passing a list is always cheap and never copies, at the price of the aliasing bug we started with. C and Rust let you choose per value, and Rust adds the compile-time checks that keep sharing from corrupting anything.

## 2.2.5 The interesting case: a `String` is both

A `Batch` is one block of bytes, so copying it is simple. A `String` is not. Section 2.1.2 showed that it is 24 bytes in the frame, a pointer, a length and a capacity, plus a heap block. What does `let s2 = s1;` copy, then?

```rust
let s1 = String::from("host: a.example");
let heap_before = s1.as_ptr();
let frame_before = &s1 as *const String;
let s2 = s1;
println!("move:   heap block before={:p} after={:p} same={}", heap_before, s2.as_ptr(), heap_before == s2.as_ptr());
println!("        String value (the 24 bytes) was at {:p}, now at {:p}", frame_before, &s2);
```

```text
move:   heap block before=0x577113e8bd60
        heap block after =0x577113e8bd60  same=true
        String value (24 bytes) was at 0x7fff629f21d0,
        now at 0x7fff629f2180
```

The 24 bytes were copied into a new place in the frame, and the heap block did not move or get copied: the pointer inside still holds the same address. So `let s2 = s1;` is a copy of the pointer triple. Python's `view = backends` is similar, because both name the same data. But if Rust stopped there, two variables would own the same heap block, and each, at the end of its scope, would try to free it. The Book names that problem a **double free**: "Freeing memory twice can lead to memory corruption, which can potentially lead to security vulnerabilities."

Here is the picture. Before the line `let s2 = s1;`, one 24-byte value points at one heap block. After it, the same bytes sit in a new place in the frame and the old place is dead:

```text
 before                          after `let s2 = s1;`

 s1 [ptr|len|cap]                s1 [ dead: may not be used ]
      |                          s2 [ptr|len|cap]
      v                               |
 heap: host: a.example                v
                                 heap: host: a.example
                                 (same block, not copied)
```

Rust's answer is that after the assignment the original variable may not be used. The Book calls that a **move**, noting that although copying "the pointer, length, and capacity without copying the data probably sounds like making a shallow copy", the invalidation of the first variable makes it a different thing. I tried to use `s1` afterwards:

```rust
let s1 = String::from("host: a.example");
let s2 = s1;
println!("{s1} {s2}");
```

```text
error[E0382]: borrow of moved value: `s1`
 --> r22e.rs:4:16
  |
2 |     let s1 = String::from("host: a.example");
  |         -- move occurs because `s1` has type `String`, which does not implement the `Copy` trait
3 |     let s2 = s1;
  |              -- value moved here
4 |     println!("{s1} {s2}");
  |                ^^ value borrowed here after move
  |
help: consider cloning the value if the performance cost is acceptable
  |
3 |     let s2 = s1.clone();
  |                ++++++++
```

Read the three annotations as the compiler's account: `s1` has a type without `Copy`, its value was moved on line 3, and line 4 uses it afterwards. The `help` line offers the other choice. `s1.clone()` is an explicit request for a real copy, including the heap data, and it is visible in the source because it costs something. I ran it, and the heap blocks differ: `s2` at `...bd60` and the clone `s3` at `...bd80`, `same=false`.

Rust's `clone` copies as deeply as the type's own definition says. For a `Vec<String>` it copies the vector's block and each string's block, so after `let w = v.clone();` the first strings had separate heap addresses (`v[0]` at `...bde0` and `w[0]` at `...be60` in my run). That is Python's deep copy in effect, but chosen by the type and not by a separate function. When you want several owners of one heap value on purpose, Rust has types for that, `Rc` and `Arc`, in Chapter 36.

This section is the doorway to Chapter 12. The rules there, one owner at a time, a move on assignment, a release at the end of scope, follow from what you have just seen: copying the pointer triple of a heap value creates two owners, and the language is built to prevent that.

## 2.2.6 Try it yourself

1. In Python, `a = [[0] * 2] * 2` followed by `a[0][0] = 1` looks like it should change one entry. Predict `a`, and `a[0] is a[1]`. Then write the version that makes two independent rows.
2. Which of these compile in Rust? (a) `let a = [1, 2, 3]; let b = a; println!("{a:?} {b:?}");` (b) the same with `vec![1, 2, 3]`. Predict, then check, and name what differs.
3. Python's `drop_b(view)` bug could be fixed in the caller (copy before passing) or in the callee (copy inside). Which place is better when many workers call it, and what does Rust's signature `&mut Vec<String>` add to that decision?
4. `size_of::<Batch>()` printed 1000000, and `size_of::<&Batch>()` and `size_of::<Box<Batch>>()` both printed 8. If you pass a `Box<Batch>` by value, how many bytes are copied into the callee's frame, and where is the million-byte data?

**Solutions.**

1. `[[0] * 2] * 2` repeats the same inner list twice, so the outer list holds two references to one object. I ran it and got `[[1, 0], [1, 0]]` and `a[0] is a[1]` is `True`. The independent version is `[[0] * 2 for _ in range(2)]`, which builds a new inner list for each row; the edit gave `[[1, 0], [0, 0]]` and `False`. The multiplication copies the reference, which is the shallow-copy behavior from section 2.2.2.
2. (a) compiles and prints `[1, 2, 3] [1, 2, 3]`, since an array of integers is `Copy`: the assignment copied the bytes, so both variables stay valid. (b) fails with `E0382: borrow of moved value: a`, since a `Vec` owns a heap block and is moved by assignment, the same as `String`. What differs is whether the type owns heap data that must be freed exactly once.
3. The caller is usually the better place when callers differ in what they need, because copying costs time and the callee cannot know whether the caller wanted sharing. The callee copying is safer when the function must never disturb its input. Rust's signature moves part of the decision into the contract: `&Vec<String>` promises not to modify, so no copy is needed to protect the caller, and `&mut Vec<String>` announces the edit so the caller sees `&mut` at the call site and clones first if they want isolation.
4. Eight bytes, the pointer inside the `Box`, are what the callee receives. The million bytes stay in the single heap block they were already in. A `Box<T>` is a heap pointer that owns its value, and moving it moves the pointer. (I printed the sizes but did not time this call.)

## Closing thought

A variable can hold a thing or hold the way to reach it, and copying duplicates the first while sharing hands out the second. Python hides the choice and lets one name's edit reach every other name; Rust makes you spell it, and treats a heap value's pointer as something that must not have two owners.

Next, the same question for text: what a string actually is, byte by byte.

## Sources

- [The Python Language Reference, Data model](https://docs.python.org/3/reference/datamodel.html#objects-values-and-types): object identity ("you may think of it as the object's address in memory"), the meaning of `is`, and mutable versus immutable objects.
- [The Python Language Reference, Simple statements: Assignment statements](https://docs.python.org/3/reference/simple_stmts.html#assignment-statements) and [Augmented assignment statements](https://docs.python.org/3/reference/simple_stmts.html#augmented-assignment-statements): assignment binds names, and augmented assignment is performed in place when possible.
- [Python `copy`: Shallow and deep copy operations](https://docs.python.org/3/library/copy.html): the definitions of shallow and deep copies and the cost of deep copying.
- [The Rust Programming Language, 4.1 What Is Ownership?](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html): moves, `Copy` types, double free, and why the first variable is invalidated.
- [The Rust Programming Language, 4.2 References and Borrowing](https://doc.rust-lang.org/book/ch04-02-references-and-borrowing.html): shared and mutable references, which the examples preview.

The Python programs ran on CPython 3.12.3, the Rust programs were compiled with `rustc` 1.99.1, edition 2024 (`-O` for the timing and address programs), on x86-64 Linux, and the timings are one machine's. The error messages are printed as the compiler produced them, with the filenames of my scratch programs; a few long lines of program output are wrapped to fit the page. The backends list and the workers are a hypothetical scenario written for this page.

Verified on: 2026-12-12
