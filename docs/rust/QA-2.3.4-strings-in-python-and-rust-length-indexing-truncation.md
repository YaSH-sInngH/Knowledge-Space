# 2.3.4 Strings in Python and Rust: Length, Indexing, and Truncation

The ingest protocol says the `owner` field of a header is at most 16 bytes, because the C extension from [section 1.1](QA-1.1-the-three-goals-safety-speed-concurrency.md) copies it into a fixed 16-byte buffer. A developer writes the Python check the obvious way, `len(owner) <= 16`, and the test suite passes. Then a customer whose name is sixteen Japanese characters long signs up. The check passes, and the extension is asked to copy 48 bytes into a 16-byte buffer.

This is a hypothetical story, but the mismatch in it is real, and it is the question this page answers: when a program says "length", which of the three counts from [section 2.3.2](QA-2.3.2-unicode-code-points-and-encoding-forms.md) does it mean, and what do Python and Rust each do by default? Then we use the answer to build a function the service needs: cut a name down to 16 bytes without cutting a character in half. Python outputs came from CPython 3.12.3 and Rust outputs from `rustc` 1.99.1 (edition 2024).

## 2.3.4.1 What Python counts

The Python documentation says that "Textual data in Python is handled with `str` objects, or strings. Strings are immutable sequences of Unicode code points." Indexing, slicing and `len` all work in code points, and bytes appear only when you ask for them with `.encode()`. For ASCII text the two counts coincide, which is why the bug stays hidden until a name like this one arrives:

```python
name = "山田太郎" * 4
print(len(name), len(name.encode()))
print(len(name) <= 16, len(name.encode()) <= 16)
```

```text
16 48
True False
```

The string has 16 code points and 48 UTF-8 bytes, so the developer's check passed (`True`) while the byte check that matches the protocol fails (`False`). The fix for the validation is to measure what the protocol measures, `len(name.encode("utf-8")) <= 16`. The principle is worth stating: a limit that exists because of a buffer is a limit in bytes, and the check has to count bytes, whatever the string type counts by default.

## 2.3.4.2 What Rust counts

Rust's `String` and `&str` hold UTF-8 bytes, and the documentation for `str` says Rust libraries "may assume that string slices are always valid UTF-8". Their `len()` method counts bytes. The documentation says so explicitly: "This length is in bytes, not chars or graphemes. In other words, it might not be what a human considers the length of the string." To count code points, you iterate with `chars()` and count. I ran both on four strings from the earlier pages:

| String | `len()` (bytes) | `chars().count()` (code points) | Bytes |
|---|---:|---:|---|
| `Zoe` | 3 | 3 | `5a 6f 65` |
| `Zoë` | 4 | 3 | `5a 6f c3 ab` |
| `山田` | 6 | 2 | `e5 b1 b1 e7 94 b0` |
| `👍` | 4 | 1 | `f0 9f 91 8d` |

So the default Rust check for our protocol is the simple one, `name.len() <= 16`, which is right without any encoding step because the string is already the bytes. This is the reverse of Python's default: Python makes the code point count easy and the byte count a conversion, and Rust makes the byte count easy and the code point count an iteration. Neither counts what a person sees. Two spellings of `café` showed the difference: `"caf\u{e9}"` printed `len=5 chars=4` and `"cafe\u{301}"` printed `len=6 chars=5`, and a person sees four letters in both.

## 2.3.4.3 Indexing and slicing

In Python, `s[2]` is the third code point. Rust refuses to offer that. I wrote the same line:

```rust
let s = String::from("Zoë");
let c = s[0];
```

```text
error[E0277]: the type `str` cannot be indexed by `{integer}`
 --> t6.rs:3:15
  |
3 |     let c = s[0];
  |               ^ string indices are ranges of `usize`
  |
  = note: you can use `.chars().nth()` or `.bytes().nth()`
```

(The compiler's output continues with a help section about `SliceIndex`, which I trimmed.) The note names the two real operations. `s.chars().nth(0)` asks for the first code point, which means scanning from the start, and `s.bytes().nth(0)` asks for the first byte. The compiler does not pick for you, because a single integer cannot say which of the two is meant, and the code point version cannot be done in constant time in UTF-8: as [section 2.3.3](QA-2.3.3-utf-8-byte-by-byte.md) showed, the n-th character is found by scanning leading bytes.

What Rust does allow is slicing with a range of byte offsets, `&s[a..b]`. Both ends are byte positions, and each must be a character boundary. For `"Zoë"` (bytes `5a 6f c3 ab`), `&s[0..2]` gave `"Zo"`, the first two bytes. The end offset `3` falls inside `ë`:

```rust
let s = "Zoë";
println!("{}", &s[0..3]);
```

```text
thread 'main' panicked at t4.rs:3:22:
end byte index 3 is not a char boundary;
it is inside 'ë' (bytes 2..4 of string)
```

The program stopped, with exit status 101. The reason is that a slice that begins or ends inside a character would be an invalid UTF-8 string, which the `str` type promises it never is. Another form, `s.get(0..3)`, returns `None` instead of panicking, so the program can decide what to do. The message also tells you what you need to fix: the boundary rule from section 2.3.3, where offset 3 of `"Zoë"` is a continuation byte, `ab`.

Python cannot hit this panic because its slices are in code points. It gets the opposite problem: converting to bytes and cutting there, as the next section shows.

## 2.3.4.4 Building the truncation function

The service needs a function `truncate_utf8(s, max_bytes)`: return the longest prefix of `s` that fits in `max_bytes` bytes and ends on a character boundary. Build it from the examples. The input `"山田太郎"` is 12 bytes: `山` occupies bytes 0 to 2, `田` 3 to 5, `太` 6 to 8 and `郎` 9 to 11. With a limit of 10, the answer must be `山田太`, 9 bytes, because byte 10 is in the middle of `郎`.

The first piece is the easy case. If the string already fits, return it unchanged:

```rust
fn truncate_utf8(s: &str, max_bytes: usize) -> &str {
    if s.len() <= max_bytes {
        return s;
    }
    // ...
}
```

The return type `&str` is a borrowed slice of `s`, so nothing is copied (section 2.2), and the `return` ends the function early.

The second piece finds where to cut. Start at `max_bytes`, the largest possible cut, and test whether it is a boundary with `is_char_boundary`. If not, move one byte earlier and test again. A variable `end` remembers the candidate:

```rust
    let mut end = max_bytes;
    while !s.is_char_boundary(end) {
        end -= 1;
    }
```

Trace `"山田太郎"` with `max_bytes = 10`. The string is 12 bytes, longer than 10, so we go on. `end` is 10. Is 10 a boundary? Byte 10 is a continuation byte of `郎`, so no: `end` becomes 9. Is 9 a boundary? Byte 9 starts `郎`, so yes, and the loop stops. Two observations make this safe. The loop always ends, because offset 0 is always a boundary, so `end` cannot go below zero. And it takes at most three steps back, because a character is at most four bytes long, so the nearest boundary is within three bytes.

The third piece returns the prefix, `&s[..end]`, where the range `..end` means "from the start up to but not including `end`". Here is the complete function with a test table, using the traced case among others:

```rust
fn truncate_utf8(s: &str, max_bytes: usize) -> &str {
    if s.len() <= max_bytes {
        return s;
    }
    let mut end = max_bytes;
    while !s.is_char_boundary(end) {
        end -= 1;
    }
    &s[..end]
}

fn main() {
    let cases = [("Zoë", 16, "Zoë"), ("山田太郎", 10, "山田太"), ("山田太郎", 9, "山田太"),
                 ("👍👍👍", 5, "👍"), ("host", 2, "ho"), ("山", 2, ""), ("", 0, "")];
    for (s, max, want) in cases {
        assert_eq!(truncate_utf8(s, max), want, "{s:?} max {max}");
    }
    println!("all {} cases pass", cases.len());
}
```

```text
all 7 cases pass
```

Each case checks a decision. `("山田太郎", 9)` cuts exactly on a boundary and keeps `山田太`. `("👍👍👍", 5)` lands one byte into the second thumbs up, so `end` steps back from 5 to 4 and keeps one. `("山", 2)` tests the edge: `山` is three bytes and the limit is two, so `end` goes 2, 1, 0, offset 0 is a boundary, and the result is empty. `assert_eq!` stops the program with a message naming the failing case if any result differs, so the line `all 7 cases pass` is evidence that all seven agreed with what I computed by hand.

The same behavior in Python is a one-liner that works because decoding has an error policy:

```python
def truncate_utf8(s, max_bytes):
    return s.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")
```

It cuts the bytes first, which can leave half a character at the end, and then decodes with `errors="ignore"`, which drops the incomplete tail. I ran the same cases through it (six of the seven; the empty-string case was not in the Python run) and got identical results: for example `'山田太郎'` with 10 gave `'山田太'` and `'山'` with 2 gave `''`. The Rust version does the check first and never creates the bad bytes.

The tempting shortcut in Rust is the Python approach: slice the bytes and decode them. I tried `String::from_utf8(name.as_bytes()[..10].to_vec())`, and it returned `Err(Utf8Error { valid_up_to: 9, error_len: None })`. That is the same information as the loop's `end = 9`, and an `unwrap()` on it would have panicked. Both routes are sound, and the boundary check is the one that never builds an invalid value.

## 2.3.4.5 Moving between text and bytes

At the edge of the service, bytes become strings and strings become bytes. The cost differs in the two languages, and it connects to the pictures from sections 2.1.2 and 2.2.

In Python, `.encode()` and `.decode()` both build a new object. In Rust, going from a string to bytes is free: `s.as_bytes()` is a view of the same memory, and I checked that the data pointers are equal (`as_bytes is a view: true`). Going from bytes to a string takes a check but need not copy. `String::from_utf8(vec)` takes ownership of the `Vec<u8>`, validates it, and reuses the same heap block. I recorded the pointer of a vector before and after and it was unchanged (`from_utf8 kept the heap block: true`). If the bytes are invalid it returns the `Err` we saw in section 2.3.3 and gives the bytes back inside the error. When you only have a borrowed `&[u8]`, `std::str::from_utf8` validates it and returns a `&str` over the same bytes.

The rule that follows is the same as the rule in 2.3.1: decode once, at the edge, with the encoding the data actually has, and keep text as text inside. Rust's types make the rule hard to violate by accident: a `String` cannot hold invalid UTF-8, so any code holding a `String` knows it does not have to check again.

## 2.3.4.6 Try it yourself

1. Predict `len()` and `chars().count()` for the strings `"café"` (with the single code point `é`) and `"cafe\u{301}"`. Then run it.
2. `let s = "ëa"; &s[0..1]` panics. Explain the panic from the byte layout, and give two ways to get the first character instead.
3. Write the Python function that keeps at most `max_bytes` bytes and verify it on `"山田太郎"` with limit 10 and on `"👍👍👍"` with limit 5. Then say what happens if the input string contains a lone surrogate such as `\ud800` (section 2.3.2), which Python allows in a `str`.
4. In `truncate_utf8`, why is `end -= 1` safe from underflow, and why does the loop never run more than three times?

**Solutions.**

1. `"café"` with the single code point: 5 bytes, 4 code points. `"cafe\u{301}"`: 6 bytes, 5 code points. I printed `len=5 chars=4` and `len=6 chars=5`. A reader sees four letters in both.
2. `ë` is two bytes, `c3 ab`, so offset 1 is the continuation byte `ab` and not a boundary; the panic message said "end byte index 1 is not a char boundary; it is inside 'ë' (bytes 0..2 of string)". To get the first character, use `s.chars().next()`, which returns `Some('ë')`, or slice at the boundary with `&s[..2]`, or `s.get(0..1)`, which returns `None` instead of panicking.
3. `s.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")`. For `"山田太郎"` with 10 it printed `山田太`, and for `"👍👍👍"` with 5 it printed `👍`. For ordinary text `encode` cannot fail. A `str` holding a lone surrogate can exist in Python, and `'\ud800'.encode('utf-8')` raised `UnicodeEncodeError: ... surrogates not allowed`, so the function fails on such input before it truncates anything. Bytes that are not valid UTF-8 are a separate case that belongs to the function that decodes incoming bytes, where `errors="ignore"` would silently drop bad bytes and should be avoided at the service's edge.
4. Offset 0 is always a boundary, so the loop stops there at the latest, and `end` is never decremented below 0. A UTF-8 character is at most four bytes, so a cut that is not on a boundary is inside the character at most three bytes after its start, and the loop steps back at most three times.

## Closing thought

"Length" is three different numbers, and a program that does not say which one it means is relying on the string happening to be ASCII. Rust's defaults count bytes and refuse to guess at characters, which makes the 16-byte protocol limit easy to meet and makes it hard to split a character by accident.

That completes the text section. The next one, 2.4, moves from how data is stored to who runs the code: processes, threads, and what it means for an operation to block.

## Sources

- [Python standard library, Built-in Types: Text Sequence Type (`str`)](https://docs.python.org/3/library/stdtypes.html#text-sequence-type-str): that a `str` is an immutable sequence of Unicode code points.
- [The Rust standard library, primitive type `str`](https://doc.rust-lang.org/std/primitive.str.html): the UTF-8 invariant, that `len` is in bytes, and `is_char_boundary`.
- [std::string::String](https://doc.rust-lang.org/std/string/struct.String.html): `from_utf8`, `from_utf8_lossy` and `as_bytes`, and the statement that a `String`'s buffer is stored on the heap.
- [The Rust Programming Language, 8.2 Storing UTF-8 Encoded Text with Strings](https://doc.rust-lang.org/book/ch08-02-strings.html): why Rust does not allow indexing a string by integer, and slicing with ranges.
- [Python `codecs`](https://docs.python.org/3/library/codecs.html#error-handlers): the `ignore` and `replace` error handlers used by `decode`.

The panic message above is wrapped onto two lines to fit the page. The Rust truncation function and its seven-case test were compiled and run with `rustc` 1.99.1, edition 2024, and printed `all 7 cases pass`. The Python function was run on six of the seven cases (not the empty-string case). The 16-byte protocol limit, the C extension's buffer and the sixteen-character name are a hypothetical scenario written for this page.

Verified on: 2026-12-12
