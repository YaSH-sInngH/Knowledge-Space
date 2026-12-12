# 2.3.3 UTF-8, Byte by Byte

The ingest team has decided that headers travel as UTF-8, and a new engineer asks two reasonable questions in the design review. First: of the three Unicode encodings, why this one? Second, and more practical: a socket hands the parser bytes in arbitrary chunks, so if a chunk ends in the middle of a character, how does the parser know, and what does it do? Both answers come from how UTF-8 spells a code point. This page builds that rule from the table, encodes our three customers' characters by hand, and then follows the bytes through the parser's failure cases. Python outputs came from CPython 3.12.3 and Rust outputs from `rustc` 1.99.1 (edition 2024).

## 2.3.3.1 The rule in one table

[Section 2.3.2](QA-2.3.2-unicode-code-points-and-encoding-forms.md) left us with code points, numbers up to `0x10FFFF`. UTF-8 writes each one as one to four bytes, chosen by the size of the number. RFC 3629 gives the table:

| Code point range | Bytes, in binary |
|---|---|
| `U+0000` to `U+007F` | `0xxxxxxx` |
| `U+0080` to `U+07FF` | `110xxxxx 10xxxxxx` |
| `U+0800` to `U+FFFF` | `1110xxxx 10xxxxxx 10xxxxxx` |
| `U+10000` to `U+10FFFF` | `11110xxx 10xxxxxx 10xxxxxx 10xxxxxx` |

The letters `x` are the places where the bits of the code point go, and the fixed bits in front of them are the markers. Read the markers before the payload, because they carry the design. A byte starting with `0` is a complete character on its own. A byte starting with `110`, `1110` or `11110` is the **leading byte** of a sequence of 2, 3 or 4 bytes, and the count of leading `1` bits before the first `0` is the length. A byte starting with `10` is a **continuation byte**: it never begins a character, and only follows a leading byte.

The RFC's procedure for encoding is mechanical. Pick the row from the code point's size. Write the code point in binary and pad it on the left with zeros until its length equals the number of `x` bits in that row. Then pour those bits into the `x` positions from left to right, so that the earliest bits go in the first byte. The `x` counts are 7, 11, 16 and 21 bits, which is why the rows break where they do.

## 2.3.3.2 Encode three characters by hand

Take our three customers' characters and compute each, then compare with what Python produced.

**`ë`, `U+00EB`.** `0xEB` is `11101011` in binary, which is 8 bits, and it is above `0x7F` and below `0x800`, so it needs row 2, with 11 `x` bits. Pad to 11 bits: `00011101011`. Split it 5 and 6 to match `110xxxxx 10xxxxxx`: `00011` and `101011`. The two bytes are `110` + `00011` = `11000011` = `c3`, and `10` + `101011` = `10101011` = `ab`. Python's encoding of `ë` is `c3 ab`.

**`山`, `U+5C71`.** In binary that is `101110001110001`, 15 bits. It is between `0x800` and `0xFFFF`, so row 3, with 16 `x` bits. Pad to 16: `0101110001110001`. Split 4, 6 and 6: `0101`, `110001`, `110001`. The bytes are `1110` + `0101` = `11100101` = `e5`, then `10` + `110001` = `10110001` = `b1`, and `b1` again. Python printed `e5 b1 b1`.

**`👍`, `U+1F44D`.** In binary `11111010001001101`, 17 bits, so row 4, with 21 `x` bits. Pad to 21: `000011111010001001101`. Split 3, 6, 6 and 6: `000`, `011111`, `010001`, `001101`. The bytes are `11110` + `000` = `f0`, `10` + `011111` = `9f`, `10` + `010001` = `91`, and `10` + `001101` = `8d`. Python printed `f0 9f 91 8d`.

A table of the same facts, with the number of bytes each character took:

| Character | Code point | Row | Bytes in UTF-8 |
|---|---|---:|---|
| `Z` | `U+005A` | 1 | `5a` |
| `ë` | `U+00EB` | 2 | `c3 ab` |
| `山` | `U+5C71` | 3 | `e5 b1 b1` |
| `👍` | `U+1F44D` | 4 | `f0 9f 91 8d` |

The `Z` row shows why UTF-8 was adopted so readily: for code points below `U+0080` the byte is the ASCII byte, so RFC 3629 notes that "a plain ASCII string is also a valid UTF-8 string". Every ASCII file that the service has ever stored is already valid UTF-8, with nothing to convert.

## 2.3.3.3 Finding the characters again

Now the parser's problem. It holds the bytes `5a 6f c3 ab`, and it needs to know where each character starts. The markers answer that. Read the first byte, `5a` = `01011010`: starts with `0`, so it is a one-byte character, `Z`. Next `6f` is also `0xxxxxxx`: `o`. Next `c3` = `11000011`: two leading ones, so the sequence has two bytes, and the second must start with `10`. The following byte `ab` = `10101011` does, so `c3 ab` is one character: the 5 payload bits `00011` and the 6 bits `101011` give `00011101011`, which is `0xEB`, `ë`.

The same markers make it possible to start from any byte. The RFC lists, among UTF-8's properties, that "character boundaries are easily found from anywhere in an octet stream". If you land on a byte that begins with `10`, you are in the middle of a character, and you step back over continuation bytes until you reach one that does not. Rust's `str::is_char_boundary` applies that test. For `"Zoë"`, bytes `5a 6f c3 ab`, I asked about each offset from 0 to 4:

```text
is_char_boundary: [true, true, true, false, true]
```

Offsets 0, 1 and 2 are the starts of `Z`, `o` and `ë`. Offset 3 is the byte `ab`, a continuation byte, so it is not a boundary. Offset 4 is the end of the string, which counts as a boundary. A second sample, `"Z山o"` with bytes `5a e5 b1 b1 6f`, gave boundaries at `[0, 1, 4, 5]`, because offsets 2 and 3 are continuation bytes of `山`. The consequence for programs is direct: a byte offset into a UTF-8 string is only meaningful as a position if it is a boundary, and the next page returns to what Rust does when it is not.

The RFC lists more properties that follow from the table, each one a consequence of those markers:

- US-ASCII byte values never appear inside a multi-byte sequence, so a parser looking for the colon in `host: a.example` or a newline can scan bytes without knowing whether the text is ASCII or not. This is why a UTF-8 header line can be split on `:` and `\n` without decoding it first.
- The first byte of a sequence says how long the sequence is.
- The byte values `C0`, `C1` and `F5` to `FF` never appear.
- Comparing two UTF-8 strings byte by byte gives the same order as comparing their code points.

The last property is easy to misread, so note the RFC's own caveat: it is "of limited interest since a sort order based on character numbers is almost never culturally valid". Code point order is not alphabetical order in any human language, and sorting names for a person needs more than a byte comparison.

## 2.3.3.4 When the bytes are not valid

A parser is also handed bytes that are not UTF-8, such as the Latin-1 `5a 6f eb` from section 2.3.1. The table says exactly why those fail, and the two languages report the failure in slightly different words. The three cases:

| Bytes | Python 3.12.3 | Rust 1.99.1 `Utf8Error` |
|---|---|---|
| `5a 6f eb` | `can't decode byte 0xeb in position 2: unexpected end of data` | `valid_up_to: 2, error_len: None` |
| `5a ff 6f` | `can't decode byte 0xff in position 1: invalid start byte` | `valid_up_to: 1, error_len: Some(1)` |
| `c0 80` | `can't decode byte 0xc0 in position 0: invalid start byte` | `valid_up_to: 0, error_len: Some(1)` |

Read each through the table. In the first, `eb` is `11101011`: three leading ones, a promise of a three-byte character, and then the input ends. Python says "unexpected end of data". Rust's `Utf8Error` has two fields: `valid_up_to`, the number of bytes at the start that decoded correctly (2, the `Zo`), and `error_len`, which is `None` when "the end of the input was reached unexpectedly" and `Some(n)` when an unexpected byte was found. In the second case `ff` is one of the values the RFC says never appear, so the error is at byte 1, `Some(1)`. In the third, `c0 80` is an **overlong** encoding, an attempt to write `U+0000` in two bytes where row 1 would use one. The RFC says decoders MUST protect against it, and warns that decoding invalid sequences "may have security consequences". Here is the kind of problem it means: a check that looks for the byte `00` would never see `c0 80`, yet a lax decoder would turn it into `U+0000`. Both languages reject it.

What should the service do with invalid input? There are three honest options. Reject the batch with an error that quotes `valid_up_to`. Decode with replacement, as `String::from_utf8_lossy` does, which turned `5a 6f eb` into `Zo�`, with U+FFFD, the replacement character, in place of the bad byte (Python offers the same with `errors="replace"`). Or tell the sender which encoding is expected. The dishonest option is to guess a different table quietly, which is how `ZoÃ«` was made.

## 2.3.3.5 The chunk that ends mid-character

The second question from the review meeting was about chunks. Suppose a socket read returns `5a 6f c3`, and the next read will return `ab`. Run the first chunk through a strict decoder and it reports an error. But look at which one: Rust's `from_utf8` on those three bytes returned `valid_up_to=2, error_len=None`, and the documentation says `None` means the end of input was reached unexpectedly, and that "if a byte stream (such as a file or a network socket) is being decoded incrementally, this could be a valid char whose UTF-8 byte sequence is spanning multiple chunks." The right response is to decode the first `valid_up_to` bytes (`Zo`), keep the leftover byte `c3`, and put it at the front of the next chunk. I checked the first half: `from_utf8(&part[..2])` gave `Ok("Zo")`.

Python packages the same logic as an incremental decoder. I fed it the two chunks:

```python
d = codecs.getincrementaldecoder("utf-8")()
d.decode(b"Zo\xc3")    # -> 'Zo'
d.decode(b"\xab")      # -> 'ë'
```

The decoder returned `'Zo'` for the first chunk, held the `c3` internally, and returned `'ë'` when the second arrived. This is not a corner case. Any service that reads text from a socket in chunks will cut some multi-byte character in two sooner or later, and a decoder that treats every chunk as a complete string will turn that into an error or into `�`.

## 2.3.3.6 What UTF-8 costs, and why it is chosen anyway

UTF-8 is not free. It has a variable width, so the n-th character is not at byte `n`: to find it, you scan from the start, counting leading bytes. UTF-32 does not have that problem, which is its entire advantage, and it pays four bytes per character. For text that is mostly ASCII, as protocol headers are, the other trade dominates. I encoded the header line `host: a.example` and counted:

```text
UTF-8:    15 bytes
UTF-16:   30 bytes
UTF-32:   60 bytes
```

That is 15 characters, so UTF-8 stays at one byte each. For text that is mostly Chinese or Japanese the balance moves: `山` is three bytes in UTF-8 and two in UTF-16. UTF-8 also needs no byte order mark and no byte-order agreement, since its unit is one byte (section 2.3.2.4). In Rust, the string types hold UTF-8 and nothing else. The documentation for `str` says Rust libraries "may assume that string slices are always valid UTF-8." That guarantee is the thing the next page builds on.

## 2.3.3.7 Try it yourself

1. Encode `é` (`U+00E9`) by hand in UTF-8, then `€` (`U+20AC`). Check both with `.encode().hex(" ")`.
2. Decode `e5 b1 b1` by hand back to a code point. Then say which byte offsets of `5a e5 b1 b1 6f` are character boundaries, and check with `is_char_boundary`.
3. What is the longest UTF-8 sequence, and what are the bytes of the highest code point, `U+10FFFF`? Which leading byte values can therefore never appear?
4. A chunk ends with `5a 6f c3`. Write what a chunk-aware parser should return and keep. What should it do if the stream ends and the leftover byte is still waiting?

**Solutions.**

1. `é`: `U+00E9` is `11101001`, padded to 11 bits `00011101001`, split `00011` and `101001`, giving `110 00011` = `c3` and `10 101001` = `a9`. Python printed `c3 a9`. `€`: `U+20AC` is `0010000010101100` (16 bits), row 3, split `0010`, `000010`, `101100`, giving `1110 0010` = `e2`, `10 000010` = `82`, `10 101100` = `ac`. Python printed `e2 82 ac`.
2. `e5 b1 b1` is `11100101 10110001 10110001`: strip the markers (`1110`, `10`, `10`) and the payload is `0101 110001 110001`, which is `0x5C71`, `山`. For `5a e5 b1 b1 6f` the program printed `boundaries=[0, 1, 4, 5]`: offset 0 is `Z`, 1 is the start of `山`, 4 is `o`, 5 is the end, and 2 and 3 are continuation bytes.
3. Four bytes. `U+10FFFF` encodes as `f4 8f bf bf`, as Python printed. A four-byte sequence therefore cannot start above `f4`, which is why `F5` to `FF` never appear.
4. It should return `Zo`, keep `c3`, and prepend `c3` to the next chunk. If the stream ends with `c3` still waiting, the input was truncated: treat it as an invalid-UTF-8 error (or a replacement character), and do not drop the byte silently.

## Closing thought

UTF-8 puts the length of each character in the first byte and a stamp on every following byte, so a reader can start anywhere and still find its footing. That one design is why it stays correct when the data is chopped into chunks, and why it is the encoding a language like Rust builds its text type on.

Next: what Python and Rust each do with that guarantee, and what "length" and "index" mean when the string holds more than ASCII.

## Sources

- [RFC 3629: UTF-8, a transformation format of ISO 10646](https://www.rfc-editor.org/rfc/rfc3629): the encoding table, the encode and decode procedures, the list of properties (ASCII compatibility, boundaries, bytes that never appear, sort order), the overlong-sequence security warning, and the byte order mark section.
- [std::str::Utf8Error](https://doc.rust-lang.org/std/str/struct.Utf8Error.html): the meaning of `valid_up_to` and `error_len`, including `None` for input that ends unexpectedly and the note on incremental decoding.
- [The Rust standard library, primitive type `str`](https://doc.rust-lang.org/std/primitive.str.html): that string slices are always assumed to be valid UTF-8, and `is_char_boundary`.
- [Python `codecs`: Incremental Decoding and Encoding](https://docs.python.org/3/library/codecs.html#incremental-encoding-and-decoding): the incremental decoder used for chunked input.

All Python outputs were produced by CPython 3.12.3 programs and all Rust outputs by `rustc` 1.99.1 (edition 2024). The hand encodings were computed first and then compared with the language outputs. The design-review scenario is hypothetical and follows the ingest-service scenario of section 1.1.

Verified on: 2026-12-12
