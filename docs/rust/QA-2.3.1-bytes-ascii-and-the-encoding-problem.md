# 2.3.1 Bytes, ASCII, and the Encoding Problem

Batches arriving at the ingest service carry a header such as `owner: Zoe`. A customer named Zoë signs up, and her header reads `owner: Zoë`. The service accepts the batch. A few minutes later someone searching the logs sees `owner: ZoÃ«`, two characters where there should be one, and a support engineer asks whether the customer typed it wrong.

The customer typed it correctly. Nothing was lost on the network, and no one's keyboard is broken. Some code along the way read bytes that meant one thing as though they meant another. To see how that is possible, and how to stop it, we need to start below the level of characters: what a computer holds when it holds "text" at all. This page covers the first half of the answer, from bytes to ASCII to the habit of every country making its own table. The Python outputs below were produced by CPython 3.12.3 programs run for this page.

## 2.3.1.1 Memory holds numbers, so letters need a table

Section 2.1.1 described memory as numbered boxes that each hold a byte, a number from 0 to 255. There is no letter-shaped box. For a program to store the word `Zoe`, someone has to decide which numbers stand for which letters, and everyone who reads the data later has to use the same decision. That decision is a **character set** (a table from numbers to characters), and the rule for turning numbers into bytes and back is an **encoding**. For the oldest and simplest case, the two are almost the same thing.

That case is **ASCII**, the American Standard Code for Information Interchange. RFC 20, the 1969 document that described it for network use, defines "the standard 7-bit character representation": seven bits per character, which allows 128 distinct codes, from 0 to 127. Its own worked example is the letter K. The RFC writes its bits as `1 0 0 1 0 1 1`, and Python agrees when asked:

```python
print(ord('K'), hex(ord('K')), f"{ord('K'):07b}")
```

```text
75 0x4b 1001011
```

`ord` is Python's function from a character to its number, and `f"{...:07b}"` prints that number as seven binary digits. So in ASCII, K is the number 75, which is hexadecimal `4b`, binary `1001011`. A byte has eight bits and ASCII uses seven, so every ASCII text fits in bytes with the top bit unused. `Zoe` is three bytes: `5a 6f 65`. I printed those from a run, and the same bytes appear in later sections.

ASCII is more orderly than its table looks. Capital A is 65, lowercase a is 97, and the digit `0` is 48. Notice that `A` and `a` differ by exactly 32, a single bit. I checked with the exclusive-or operator `^`, which flips the bits that two numbers disagree on: `ord('A') ^ ord('a')` is 32, which is binary `100000`. So changing a lowercase letter to uppercase in ASCII means clearing one bit: `ord('z') & ~32`, where `~32` is every bit set except that one and `&` keeps only the bits both sides have, printed `90`, which is `Z`. The trick works only for the letters ASCII contains.

## 2.3.1.2 The eighth bit, and everyone's different table

ASCII has 128 codes, and a byte has room for 256. The extra 128 values were too tempting to leave empty. A French or German or Spanish program wanted `é`, `ü` and `ñ`; a Greek program wanted Greek letters; a Russian program wanted Cyrillic. Each used the upper half of the byte differently. The result was many tables that agree on the lower 128 values, which are ASCII, and disagree on the upper 128.

One of those tables is **Latin-1**, also called ISO 8859-1, which covers Western European languages. Python names it `latin-1`, and in it each byte value from 0 to 255 stands for the character with the same number. I verified that for all 256 values with `all(bytes([i]).decode('latin-1') == chr(i) for i in range(256))`, which printed `True`. In Latin-1 the letter ë is the single byte `eb`, and `"Zoë".encode("latin-1")` printed `b'Zo\xeb'`: three bytes, three characters.

This is where the support engineer's puzzle starts, because the same byte means different things in different tables. The byte `eb` is `ë` in Latin-1. I decoded the same byte with three other Python codecs and got `λ` from `iso8859-7` (Greek), `ы` from `iso8859-5` (Cyrillic) and `л` from `cp1251` (a Windows Cyrillic table). In the encoding that most of the internet uses today (UTF-8, section 2.3.3), a lone `eb` is not valid at all. Python can show that last case. I fed it Zoë's Latin-1 bytes and told it they were UTF-8:

```python
b"Zo\xeb".decode("utf-8")
```

```text
UnicodeDecodeError: 'utf-8' codec can't decode byte 0xeb
  in position 2: unexpected end of data
```

The error is Python refusing to guess. The bytes carry no label saying which table they were written with, so the reader has to be told, and a reader that is told wrongly either fails loudly, as here, or, worse, succeeds with the wrong letters.

## 2.3.1.3 How `ZoÃ«` is made

The loud failure is the good case. The quiet one explains the log line. Suppose the customer's client sends the header in UTF-8, which writes `ë` as the two bytes `c3 ab` (section 2.3.3 shows why). Somewhere in the service a library assumes every byte is a Latin-1 character, a common default for old code. It reads `c3` and looks it up in the Latin-1 table, finds `Ã`, then reads `ab` and finds `«`. Python reproduces the whole step:

```python
raw = "Zoë".encode("utf-8")
print(raw.hex(" "))
print(raw.decode("latin-1"))
```

```text
5a 6f c3 ab
ZoÃ«
```

Four bytes came in and four characters came out, none of them wrong as a *byte* and all of them wrong as *text*. This garbling has a name borrowed from Japanese, **mojibake**, and it is the signature of an encoding mismatch: text that was encoded one way and decoded another. Its look is a fingerprint. `Ã` followed by a symbol is a recognizable pattern of UTF-8 text decoded as Latin-1: UTF-8's two-byte sequences for the accented letters in Latin-1's upper half start with `c2` or `c3`, and Latin-1 shows those two bytes as `Â` and `Ã`.

There is no single place to blame. Decoding is a conversion that has to be done once, at the edge, with the encoding the data really has. Run it twice and you get a second layer of damage. I fed the garbled string back through the same mistake, encoding it as UTF-8 and decoding as Latin-1 again, and got `'ZoÃ\x83Â«'`, six characters, with an invisible control character in the middle. Garbling does not wear off with repetition; it compounds, which is why "fix it in the log viewer" never works.

Python's exceptions show the same boundary from the other side. Asking it to turn Zoë into ASCII fails, because ASCII has no `ë`:

```text
UnicodeEncodeError: 'ascii' codec can't encode character
  '\xeb' in position 2: ordinal not in range(128)
```

Decoding bytes that contain a value above 127 as ASCII fails in the same way: `bytes([0x80]).decode('ascii')` gives `can't decode byte 0x80 in position 0: ordinal not in range(128)`. Both messages say the same thing: the table has 128 entries, and this value is not one of them.

## 2.3.1.4 What this page leaves open

We now have the problem stated precisely. A **byte string** is only numbers. **Text** is numbers plus an agreement about what they mean, and when two sides do not share the agreement the result is an error or mojibake. Tables that stop at 256 values cannot hold all the world's writing, and every country's table for the upper half contradicted every other. Chinese, Japanese and Korean writing need far more than 256 characters, and no one-byte table can hold them. A mail message that mixes Greek and Russian cannot be written in either table.

What the ingest service needs is a single table big enough for every script, so that two machines never have to guess. That table exists, and it separates two things that ASCII blurred together: the number that stands for a character, and the bytes that spell that number in memory. Page 2.3.2 builds the table, and page 2.3.3 builds the bytes.

## 2.3.1.5 Try it yourself

1. Using the RFC's seven-bit layout, write the bits for `K`, then for the letter `k`, and say which single bit differs. Check with `ord`.
2. The bytes `43 61 66 e9` are a customer's city. Decode them as Latin-1 and as UTF-8. Which succeeds, and what is the city?
3. Predict the output of `"Zoë".encode("utf-8").decode("latin-1").encode("utf-8").decode("latin-1")` and its length. Run it and explain each step.
4. You must write a function that lowercases only ASCII letters in a byte string and leaves everything else alone, using the one-bit trick. What must the function check first, so that `Ã` (a byte above 127 in some table) is never altered?

**Solutions.**

1. `K` is 75, `1001011`. `k` is 107, `1101011`. The bit that differs is the sixth from the right (value 32), which is the same bit that separates `A` from `a`. `ord('K') ^ ord('k')` is 32.
2. As Latin-1 the bytes are `Café`, since `e9` is `é` in that table. As UTF-8 they fail with `can't decode byte 0xe9 in position 3: unexpected end of data`. Only the reader who knows the sender's table gets the right city.
3. Step by step: `"Zoë"` encodes in UTF-8 to `5a 6f c3 ab`. Decoding as Latin-1 turns those four bytes into `ZoÃ«`. Encoding that in UTF-8 gives `5a 6f c3 83 c2 ab`, six bytes, because `Ã` is U+00C3, which UTF-8 writes as `c3 83`, and `«` is U+00AB, written as `c2 ab`. Decoding those as Latin-1 gives `'ZoÃ\x83Â«'`, length 6. Each wrong decode adds characters.
4. It must check that the byte is in the range of ASCII letters, 65 to 90 for capitals, before setting the bit. Setting bit 32 on every byte would damage bytes that are not letters. In ASCII, `[` (`5b`) would become `{` (`7b`) and `@` (`40`) would become a backtick (`60`). It would also damage UTF-8 text: the two bytes of `ë`, `c3 ab`, would become `e3 ab`, which Python then refused to decode (`unexpected end of data`). In Latin-1 alone, `c3` to `e3` happens to turn `Ã` into its lowercase `ã`, so the damage depends on which table the bytes belong to. The trick is safe only on the two ranges of ASCII letters.

## Closing thought

A byte string has no meaning by itself; the meaning is the table the writer used, and the reader must be told which. The `ZoÃ«` in the logs was never a typo. It was an honest reading of four bytes with the wrong table.

Next, the single table that replaced all the others.

## Sources

- [RFC 20: ASCII format for Network Interchange](https://www.rfc-editor.org/rfc/rfc20): the 7-bit character representation and its bit layout, with the worked example for the letter K.
- [Python `codecs`: Standard Encodings](https://docs.python.org/3/library/codecs.html#standard-encodings): the `latin-1` and `ascii` codec names used in the experiments.
- [Python Unicode HOWTO](https://docs.python.org/3/howto/unicode.html): encoding and decoding between `str` and `bytes`, and the `UnicodeEncodeError` and `UnicodeDecodeError` exceptions.
- [RFC 3629: UTF-8, a transformation format of ISO 10646](https://www.rfc-editor.org/rfc/rfc3629): that a plain ASCII string is also a valid UTF-8 string, used here only to explain why the lower 128 values agree across tables.

All outputs came from CPython 3.12.3 programs (two long error messages are wrapped to fit the page). The Latin-1 identity check covers all 256 byte values. The customer named Zoë and the garbled log line are a hypothetical scenario written for this page, following the ingest-service scenario of section 1.1.

Verified on: 2026-12-12
