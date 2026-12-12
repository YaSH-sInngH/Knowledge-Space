# 2.3.2 Unicode: Code Points, Characters, and Encoding Forms

The ingest service now has three customers whose names cannot share one ASCII or Latin-1 table: Zoë, 山田, and a customer who signs their header with 👍. A system that must carry all three needs one table that contains every one of those characters, and a rule for writing it as bytes that every machine applies the same way. This page builds the table, and the next one builds the bytes. We will keep the same three names and trace each through every step. All Python output below came from CPython 3.12.3, and the Rust output from `rustc` 1.99.1 (edition 2024).

## 2.3.2.1 One table, three layers

**Unicode** is that single table. Its basic unit is the **code point**, a whole number assigned to one character or character-like thing, written `U+` followed by at least four hexadecimal digits. The Rust documentation gives the range: code points run from 0 to `0x10FFFF`, inclusive. I asked Python for the number and the official name of each character in our three customers' headers:

```text
U+005A LATIN CAPITAL LETTER Z
U+006F LATIN SMALL LETTER O
U+00EB LATIN SMALL LETTER E WITH DIAERESIS
U+5C71 CJK UNIFIED IDEOGRAPH-5C71
U+7530 CJK UNIFIED IDEOGRAPH-7530
U+1F44D THUMBS UP SIGN
```

`unicodedata.name` is the Python function that returned the names. Two things in those lines connect Unicode to what you already know. The first 128 code points, `U+0000` to `U+007F`, are ASCII: `Z` is `U+005A`, which is 90, the same number as in section 2.3.1. And the first 256 code points are Latin-1: `ë` is `U+00EB`, the same number as its Latin-1 byte `eb`. That is why decoding with the wrong table in 2.3.1 turned bytes straight into code points of the same number: Latin-1 is the first 256 entries of Unicode.

The important habit is to keep three layers apart:

```text
   what a person sees      Zoë
        |
        v  (the table)
   code points             U+005A U+006F U+00EB
        |
        v  (an encoding)
   bytes                   5a 6f c3 ab    (UTF-8)
```

A code point is a number in a table. It is not yet bytes: how many bytes it takes, and in what order, is the job of an encoding, and different encodings produce different bytes for the same code point. Section 2.3.1 mixed the first and third layers, because in a one-byte table they coincide. They stop coinciding here, and mistakes in this area are mistakes about which layer a sentence is talking about.

A restriction matters for Rust. Not every number up to `0x10FFFF` can be a character. The range `0xD800` to `0xDFFF` is reserved for **surrogate** code points, which exist only to let UTF-16 (below) write large code points as pairs. The Rust documentation says that a `char` is "a 'Unicode scalar value', which is any 'Unicode code point' other than a surrogate code point," and that no `char` can be made from anything else. The Unicode glossary defines a scalar value the same way, as the integers 0 to `D7FF` and `E000` to `10FFFF`. I tested the boundaries with `char::from_u32`, which returns `Some(char)` for a valid number and `None` otherwise:

```text
U+5A -> Some('Z')
U+D7FF -> Some('\u{d7ff}')
U+D800 -> None
U+DFFF -> None
U+E000 -> Some('\u{e000}')
U+10FFFF -> Some('\u{10ffff}')
U+110000 -> None
```

Both ends of the surrogate gap are rejected, and so is one number above the top. A Rust `char` takes four bytes (`size_of::<char>()` printed 4), which is enough for any value up to `0x10FFFF`; that number needs 21 bits, more than two bytes can hold. A Python `str` is a sequence of these code points, so `len("Zoë")` is 3 however the string is stored in memory.

## 2.3.2.2 A character is not always one code point

If every visible character were one code point, text handling would be a matter of counting. It is not. Take the `é` in Zoë. Unicode contains a single code point for it, `U+00E9`. It also contains a combining accent, `U+0301`, whose category is "Mn" (a mark that attaches to the character before it), so `e` followed by `U+0301` is also drawn as `é`. I created both, and printed them:

```text
é é len(first)=1  len(second)=2  equal: False
bytes of the first (UTF-8):  c3 a9
bytes of the second (UTF-8): 65 cc 81
```

They look the same on the screen. One has one code point and the other has two, and `==` says they differ, because the comparison is on code points, not appearance. Rust gives the same answers: `chars().count()` is 1 for the first and 2 for the second, and the strings are unequal. This is not a bug in either language. It is a property of the table: some visible characters have more than one spelling.

For the service, this is a real defect waiting to happen. If one customer's browser sends `Zoë` as the single code point and another sends it as `e` plus accent, the two headers look identical in a log but would be treated as two different customers by anything that compares them. The remedy is **normalization**: converting both spellings to one agreed form before comparing. Python's `unicodedata.normalize("NFC", ...)` does it, where NFC is the form that prefers the single precomposed code point, and I checked that the normalized second spelling compares equal to the first (`True`).

The word for what a person counts as one visible unit is a **grapheme cluster**. The Unicode glossary defines it as the text between extended grapheme cluster boundaries as specified in Unicode Standard Annex #29, and the Rust documentation for `str::len` is careful about it: the length "is in bytes, not chars or graphemes. In other words, it might not be what a human considers the length of the string." So three different things can all be called "the length of a string": bytes, code points, and grapheme clusters, and for `e` plus an accent they are 3, 2 and 1. A program must say which one it means.

## 2.3.2.3 Turning code points into bytes: three encoding forms

Now the third layer. A code point is a number up to `0x10FFFF`, and memory holds bytes. An **encoding form** is a rule for writing each code point as one or more fixed-size units, and the Unicode glossary calls it the "mapping from a character set definition to the actual code units used to represent the data." Three are in common use, named by the size of their unit: UTF-32 (32-bit units), UTF-16 (16-bit units) and UTF-8 (8-bit units). I encoded the string `Zoë👍`, four characters, in each of them in Python, writing the bytes in hexadecimal:

| Encoding | Bytes | Count |
|---|---|---:|
| UTF-8 | `5a 6f c3 ab f0 9f 91 8d` | 8 |
| UTF-16, little-endian | `5a 00 6f 00 eb 00 3d d8 4d dc` | 10 |
| UTF-32, little-endian | `5a 00 00 00 6f 00 00 00 eb 00 00 00 4d f4 01 00` | 16 |

UTF-32 is the simplest and the wasteful one: every code point is exactly four bytes, `Z` as `5a 00 00 00`, so the n-th code point sits at byte `4n`, and the 4 characters took 16 bytes. UTF-16 uses two bytes for code points up to `U+FFFF`, so `Z`, `o` and `ë` took two bytes each. A code point above `U+FFFF` does not fit in 16 bits, and here the surrogates return. The 👍 is `U+1F44D`, and the rule in RFC 2781 is: subtract `0x10000` to get a 20-bit number, give the high 10 bits to a unit that starts at `0xD800`, and give the low 10 bits to a unit that starts at `0xDC00`. Trace it. `0x1F44D - 0x10000 = 0xF44D`, which as 20 bits is `0000111101 0001001101`. The high ten bits `0000111101` are `0x3D`, so the first unit is `0xD800 + 0x3D = 0xD83D`. The low ten bits `0001001101` are `0x4D`, so the second unit is `0xDC00 + 0x4D = 0xDC4D`. In the table, the last four bytes of the UTF-16 row are `3d d8 4d dc`, which are those two units written least-significant byte first. A code point that takes two units is called a **surrogate pair**, and the reserved gap in the table exists so that a reader can always tell a surrogate unit from a normal one.

UTF-8 takes between one and four bytes per code point and is the shortest of the three for text that is mostly ASCII, as here: `Z` and `o` are one byte each, `ë` is two, and the thumbs up is four. How it does that, and why it became the default, is the subject of the next page.

## 2.3.2.4 Byte order returns

The tables above had to say "little-endian," and that word is a promise made in [section 2.1.1](QA-2.1.1-bytes-addresses-and-pointers.md) that we are keeping here. UTF-16 and UTF-32 units are two or four bytes, and any value wider than a byte raises the question of which byte comes first. The same text in UTF-16 without a fixed order is ambiguous. I encoded `Zoë👍` with Python's explicit little-endian and big-endian codecs:

```text
utf-16-le  5a 00 6f 00 eb 00 3d d8 4d dc
utf-16-be  00 5a 00 6f 00 eb d8 3d dc 4d
utf-16     ff fe 5a 00 6f 00 eb 00 3d d8 4d dc
```

The first two rows hold the same sequence of units with the bytes of each unit swapped. A reader that expects one order and receives the other gets different letters: `5a 00` is `Z` in little-endian and the code point `U+5A00` in big-endian. The third row is how the problem is handled when the order is not agreed in advance. Plain `utf-16` starts with the two bytes `ff fe`, the code point `U+FEFF` written in little-endian order. That character is the **byte order mark**, or BOM. RFC 3629 describes it as a "signature" that a receiver can use "to recognize the serialization order of the octets". A reader that sees `ff fe` knows the file is little-endian, and a reader that sees `fe ff` knows it is big-endian.

UTF-8 does not have the problem, because its unit is one byte. RFC 3629 says so directly: with a single-octet encoding unit, the BOM's byte-order function "is useless and the BOM will always appear as the octet sequence EF BB BF". That is one more reason for UTF-8's popularity. Rust makes the same separation in code: `"Zoë👍".encode_utf16()` yields the 16-bit units as numbers, with no byte order at all. I only got bytes when I wrote each unit out with `to_le_bytes()`, and the result was the little-endian sequence in the table, `5a 00 6f 00 eb 00 3d d8 4d dc`.

## 2.3.2.5 Try it yourself

1. List the code points of `Zoë👍` in `U+XXXX` form. Which are in the original ASCII range?
2. Which of `0xD800`, `0x10FFFF`, `0x110000` can be a Rust `char`? Predict, then run `char::from_u32` on them.
3. Work out the UTF-16 surrogate pair for `😀`, which is `U+1F600`, by hand. Then check it with `"😀".encode("utf-16-be").hex(" ")`.
4. How many UTF-8 bytes does each spelling of `é` take (the single code point and `e` plus `U+0301`)? If the service stores customer names in a column with a limit measured in bytes, what does that mean for a customer who typed the second form?

**Solutions.**

1. `Z` is `U+005A`, `o` is `U+006F`, `ë` is `U+00EB` and `👍` is `U+1F44D`. The first two are ASCII (below `U+0080`). `ë` is Latin-1 but not ASCII. The thumbs up is far beyond both.
2. `0x10FFFF` can, since it is the highest scalar value, and my run printed `Some('\u{10ffff}')`. `0xD800` is a surrogate, so `None`. `0x110000` is above the range, so `None`.
3. `0x1F600 - 0x10000 = 0xF600`. The high 10 bits are `0xF600 >> 10 = 0x3D`, giving `0xD800 + 0x3D = 0xD83D`. The low 10 bits are `0xF600 & 0x3FF = 0x200`, giving `0xDC00 + 0x200 = 0xDE00`. Python printed `d8 3d de 00`, which agrees.
4. The single code point is two bytes, `c3 a9`. The two-code-point spelling is three bytes, `65 cc 81`: `e` is one byte and `U+0301` takes two. A byte-limited column treats the same visible name as larger when it was typed the second way, which is another reason to normalize before storing or comparing.

## Closing thought

Unicode answers "which number is this character?" and says nothing about bytes. Keeping the layers separate, the visible character, the code point, and the encoded bytes, is most of the skill of working with text; the bugs live where two layers get confused.

Next, how UTF-8 spells those numbers, one bit pattern at a time.

## Sources

- [The Rust standard library, primitive type `char`](https://doc.rust-lang.org/std/primitive.char.html): that a `char` is a Unicode scalar value, the range 0 to `0x10FFFF`, the surrogate range `0xD800` to `0xDFFF`, and that no `char` can be a non-scalar value.
- [The Unicode Glossary](https://www.unicode.org/glossary/): definitions of Unicode scalar value, encoding form, and grapheme cluster (with the pointer to Unicode Standard Annex #29).
- [RFC 2781: UTF-16, an encoding of ISO 10646](https://www.rfc-editor.org/rfc/rfc2781): the surrogate-pair procedure used in the trace of `U+1F44D`, and that a leading `FE FF` means big-endian and `FF FE` little-endian.
- [RFC 3629: UTF-8](https://www.rfc-editor.org/rfc/rfc3629): the byte order mark section, including that the UTF-8 BOM is always `EF BB BF`.
- [`str::len` in the Rust standard library](https://doc.rust-lang.org/std/primitive.str.html#method.len): that the length is in bytes, not chars or graphemes.
- [Python `unicodedata`](https://docs.python.org/3/library/unicodedata.html): `name`, `category` and `normalize`.

Python used CPython 3.12.3 and Rust used `rustc` 1.99.1, edition 2024, on x86-64 Linux. The three customer names are a hypothetical scenario written for this page.

Verified on: 2026-12-12
