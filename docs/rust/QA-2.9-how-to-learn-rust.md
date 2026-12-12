# 2.9 How to Learn Rust: Read Errors Slowly, Type the Code, Let the Compiler Teach

A new engineer joins the ingest team and writes a ten-line Rust function on their first afternoon. The compiler answers with eighteen lines of text, much of it indented, with arrows and labels, and the engineer does what years of Python trained them to do with a traceback: look for the line number, skim the last line, change something nearby, and run again. Three rounds later the function still does not compile, and the error is different each time, which feels like progress and is not.

The habit is reasonable for Python, whose traceback is a record of where a running program died and whose last line is usually the point. It works against you in Rust. A Rust error comes before the program ever runs, and it was written to be read from the top as an explanation. The whole language is built around checks that the compiler performs, so the compiler's messages are a major part of how the language is taught. This last section of the chapter turns that into three working habits: read errors slowly, type the code yourself, and let the compiler's refusals tell you what to study next. Every message below was produced by `rustc` 1.99.1 (edition 2024) on programs written for this page.

## 2.9.1 Reading an error as a document

Start with an error that tells a complete story. This program declares a number inside a block, stores a reference to it in a variable outside the block, and uses the reference after the block ends. Do not worry yet about why Rust objects; read how the message is built.

```rust
fn main() {
    let r;
    {
        let x = 5;
        r = &x;
    }
    println!("{r}");
}
```

```text
error[E0597]: `x` does not live long enough
 --> e2.rs:5:13
  |
4 |         let x = 5;
  |             - binding `x` declared here
5 |         r = &x;
  |             ^^ borrowed value does not live long enough
6 |     }
  |     - `x` dropped here while still borrowed
7 |     println!("{r}");
  |                - borrow later used here

error: aborting due to 1 previous error

For more information about this error, try `rustc --explain E0597`.
```

The message has parts, and each has a job.

The first line is the **header**: the level (`error`, as opposed to a `warning`), a **code** in brackets (`E0597`), and a one-sentence summary. The code is a stable name for this kind of mistake that you can look up. The second line, beginning with an arrow, is the **location**: file, line and column where the compiler first noticed the problem. After it comes an **excerpt** of your own code, with line numbers down the left edge. Marks such as `-` and `^^` underline the parts of the code that matter, and each carries a **label**.

Now read the labels in line-number order, because here they tell the story in time order. Line 4: the variable `x` is declared here. Line 5: this is a borrow of `x` (the `&x`), and the compiler says it "does not live long enough". Line 6: `x` is dropped, meaning its memory is released, at the closing brace, "while still borrowed". Line 7: the borrow is "later used here". Put together: you borrowed `x`, `x` was released, and then you used the borrow. That is a dangling reference, the problem of [section 1.1](QA-1.1-the-three-goals-safety-speed-concurrency.md) and [section 2.1.1](QA-2.1.1-bytes-addresses-and-pointers.md), caught before the program ran. The four labels hold the whole explanation, and none of them is in the summary line. This is what skimming for the line number misses.

The last line gives the next step: `rustc --explain E0597`. Every error code has a longer write-up, which `rustc --explain` prints in the terminal. For a different code, `E0382`, it opened with "A variable was used after its contents have been moved elsewhere", followed by an erroneous example and an explanation of why: "outside of workarounds like `Rc`, a value cannot be owned by more than one variable." The explanation then showed corrected code. That text is the same material as the Rust error index, which [section 1.11.2](QA-1.11.2-lookup-resources.md) lists, and having it a command away keeps you in the terminal.

## 2.9.2 One cause, several errors

A second habit is to read the first error first and to ask what is causing it, because one mistake often produces more than one message. I wrote a function named `count_host` and called it twice under the name `count_hosts`:

```rust
fn count_host(line: &str) -> usize {
    line.len()
}

fn main() {
    let a = count_hosts("host: a.example");
    let b = count_hosts("host: b.example");
    println!("{a} {b}");
}
```

The compiler printed two errors, one for each call, both `error[E0425]: cannot find function `count_hosts` in this scope`, each with the note `similarly named function `count_host` defined here`, and finished with `error: aborting due to 2 previous errors`. It is one slip of spelling, and the count of errors is the count of places it was used. It can be fixed in one place, by renaming the function so that its definition matches the calls, or in two places, by changing both calls. Either way, the right response to a pile of errors is to fix the first, recompile, and look again. Trying to fix all of them at once usually makes you edit lines that were fine.

Warnings are part of the same conversation. The compiler may add a warning to an error, and the warning often comes from the same mistake. For this program:

```rust
fn main() {
    let x = 5;
    x = 6;
    println!("{x}");
}
```

the compiler gave an error, `E0384: cannot assign twice to immutable variable `x``, and a warning:

```text
warning: value assigned to `x` is never read
 --> e1.rs:2:13
  |
2 |     let x = 5;
  |             ^ this value is reassigned later and never used
3 |     x = 6;
  |     ----- `x` is overwritten here before the previous value is read
```

The error says the program tries to change a variable that Rust treats as unchangeable by default (Chapter 7). Its help suggests `let mut x = 5;`, which would make it compile. The warning says something more: the first value, 5, is never used. So the mistake may not be a missing `mut` at all; if you only ever wanted 6, the better fix is `let x = 6;`. The two messages are best read together.

## 2.9.3 Treat suggestions as hypotheses

That example is a general rule. The compiler's `help:` lines are proposals that make the code compile, and compiling is a lower bar than being right. The error from section 2.2.5, `E0382`, offered `help: consider cloning the value if the performance cost is acceptable`, and the suggestion, `s1.clone()`, would compile. It also copies the heap data, which section 2.2 spent a page explaining, and for a large `String` or a `Vec` of two million routes that is a decision that deserves a thought, not a reflex. The compiler's own wording hedges: "if the performance cost is acceptable". Ask whether the suggestion matches what you meant before you accept it.

## 2.9.4 Type the code

The second habit is about how you take in the examples. Type the code in this roadmap into a project of your own, even where it would be faster to paste it. The reason is the previous section: the errors are the teacher, and you only meet the errors you make. A pasted example compiles, and tells you nothing. A typed example, with the one-character slip that everybody makes, produces the exact message the lesson is about, while the idea is still in your head. This is advice about how to use the roadmap and not a result I measured, but it is the design behind Rustlings, the exercise collection that section 1.11.1 describes, where each exercise is a broken program whose fix you type.

A scratch project costs one command. `cargo new scratch` makes a directory with a `Cargo.toml` and a `src/main.rs` (and, as section 2.8.2 showed, a Git repository), and `cargo run` builds and runs it. For quick feedback while writing, `cargo check` is faster: the Cargo documentation describes it as compiling "without performing the final step of code generation, which is faster than running `cargo build`". The checks that produce errors like the ones above happen before that step. The documentation adds a caution that "some diagnostics and errors are only emitted during code generation", so a clean `cargo check` is not a promise that `cargo build` will succeed.

## 2.9.5 Let the compiler tell you what to study

The third habit turns errors into a curriculum. Each error is the compiler enforcing a rule that a later chapter teaches properly, so when a message baffles you, it is pointing at the chapter to read. I wrote one short program for each of five errors and collected the codes:

| Code | Program (the idea) | What the compiler said | Chapter |
|---|---|---|---|
| E0384 | `let x = 5; x = 6;` | cannot assign twice to immutable variable | 7: variables and mutability |
| E0308 | `let n: u32 = "5";` | mismatched types: expected `u32`, found `&str` | 8 and 9: types |
| E0382 | `let s2 = s1;` then use `s1` | borrow of moved value | 12: ownership |
| E0597 | reference outlives its variable (above) | `x` does not live long enough | 13: references |
| E0106 | `fn first(a: &str, b: &str) -> &str` | missing lifetime specifier | 25: lifetimes |

The last row's message was `expected named lifetime parameter`, with the help that "this function's return type contains a borrowed value, but the signature does not say whether it is borrowed from `a` or `b`". Read in this order, the table is almost the first part of this roadmap. You do not need to understand why a message is correct in order to use it as a signpost.

A way to turn this into practice is to predict before you compile. Write the program, write down whether it will compile and what the error will be, then compile. A wrong prediction is the most informative result you can get, because it marks exactly where your model of the language differs from the compiler's.

## 2.9.6 Try it yourself

1. For each program, predict whether it compiles, and if not, which of the five codes above it produces: (a) `let v = vec![1]; let w = v; println!("{v:?}");` (b) `let a = 3; let a = a + 1; println!("{a}");` (c) `let t: i32 = 3.5;` (d) the two-argument `first` function with its return type `&str`.
2. In the E0597 message, list the four labels in line order and say in one sentence what each one tells you.
3. Introduce one typo into a working function name and count the errors you get when it is called three times. What does the count tell you about the cause?
4. The E0384 error has a suggested fix that compiles. Name a situation where applying it is wrong.

**Solutions.**

1. (a) E0382, the same move error as in section 2.2.5. (b) It compiles and prints 4: the second `let a` declares a new variable that shadows the first (Chapter 7), which is not the same as changing it, so E0384 does not apply; I ran it and it printed `4`. (c) E0308, mismatched types: I ran it and the label read `expected `i32`, found floating-point number`. (d) E0106. I ran (a) and (d) as well.
2. Line 4: `x` is declared here. Line 5: the borrow `&x` happens here, and it does not live long enough. Line 6: `x` is dropped here while the borrow is still in use. Line 7: the borrow is used here, after the drop. In sequence they describe a reference outliving the thing it points to.
3. Three calls produce three errors, one per call, all reporting the same missing name. The count equals the number of uses, and the cause is a single misspelled name, so you fix the first and rerun. I saw this with two calls and two errors.
4. When the first value is never used, so the right change is to remove the first assignment, not to make the variable mutable. The warning `value assigned to `x` is never read` in the same output pointed at it.

## Closing thought

In Python, an error is a report on a program that already ran. In Rust, an error is a lesson delivered before it runs, written to be read top to bottom, and the cheapest way to learn the language is to make the mistake yourself and read what comes back.

That completes the groundwork. Chapter 3 begins with the first thing to do on a real machine: install the toolchain.

## Sources

- [The rustc book, Error codes (`rustc --explain`) and the Rust error index](https://doc.rust-lang.org/error_codes/E0382.html): the long explanations behind each error code, including the E0382 text quoted here.
- [The Cargo Book, `cargo check`](https://doc.rust-lang.org/cargo/commands/cargo-check.html): that `cargo check` compiles without the final code generation step, and the caution that some errors appear only during code generation.
- [The Cargo Book, `cargo new`](https://doc.rust-lang.org/cargo/commands/cargo-new.html): creating a new package.
- [Section 1.11.1](QA-1.11.1-learning-resources.md) of this roadmap, for Rustlings and the documents that teach through exercises.

All error messages were produced by `rustc` 1.99.1, edition 2024, on small programs written for this page; the file names in the locations are those of my scratch files. Rust's diagnostics change between releases, and the wording of a message on your toolchain may differ. The new engineer and their first afternoon are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
