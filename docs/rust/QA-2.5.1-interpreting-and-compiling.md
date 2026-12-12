# 2.5.1 Interpreting and Compiling: From Source to Instructions

The ingest team will ship its first Rust service next month, and the platform engineer who runs deployments has one question for the developers. "For Python, I copy the source and the interpreter runs it. What do I copy for Rust? And where does `cargo build` go to find out whether your code is correct?" The answer to the second question arrives in section 2.5.1.3: the checks happen inside `rustc`, on an intermediate form called MIR, and `cargo check` stops after them. The honest answer needs a picture of what happens between a line of source and an operation performed by the processor. Without it, "Rust is compiled" is a slogan.

This page builds the picture from the bottom up, starting with the only thing a processor can actually run, then looking at how CPython gets from a function to that point, and then at what `rustc` does with the same function. The linking step that follows is the next page. Python output came from CPython 3.12.3 and Rust output from `rustc` 1.99.1 (edition 2024) on an x86-64 Linux machine.

## 2.5.1.1 What a processor can run

A processor does not read `x + 3`. It reads **machine code**: a sequence of numbers, each one an instruction such as "add these two registers" or "return to the caller", where registers are the few storage slots inside the processor itself. The numbers are specific to a family of processors, which is why a program built for one family does not run on another (section 2.6).

Here is the smallest function with a visible result, `add3`, which adds 3 to a 32-bit number:

```rust
#[unsafe(no_mangle)]
pub fn add3(x: u32) -> u32 {
    x.wrapping_add(3)
}
```

The attribute `#[unsafe(no_mangle)]` keeps the function's name as plain `add3` in the output, so we can find it, and `wrapping_add` is addition that wraps around instead of checking for overflow. I compiled it with `rustc` and disassembled the result. The whole function is these four bytes, shown with what the processor does for each:

```text
 8d 47 03     lea  0x3(%rdi),%eax    eax = rdi + 3
 c3           ret                    return to the caller
```

On this processor family, the argument `x` arrives in a register called `rdi`, and the result goes back in `eax`. The instruction `lea` computes an address-style sum, here `rdi + 3`, which is a compact way to add. That is the entire function: two instructions and four bytes. When the service calls `add3`, the processor executes those bytes directly.

Python source cannot be executed that way. Someone has to translate it, and there are two broad strategies for who translates and when. A **compiler** translates the whole program into machine code before it runs, and the processor then executes the result with no translator present. An **interpreter** is itself a program that reads the program's steps while it runs and performs them on its behalf. Neither word describes a language by itself; they describe how a particular implementation runs it.

## 2.5.1.2 What CPython does

CPython, the standard Python implementation, uses both ideas in sequence. It first compiles the source into **bytecode**, a compact list of simple instructions for an imaginary machine, and then an interpreter, a loop written in C, executes those instructions one at a time. The `dis` module shows the bytecode. For the same function:

```python
def add3(x):
    return x + 3
```

```text
  3           2 LOAD_FAST                0 (x)
              4 LOAD_CONST               1 (3)
              6 BINARY_OP                0 (+)
             10 RETURN_VALUE
```

(One extra line, `RESUME`, which sets up the function, is omitted.) The four instructions say: push `x` on the interpreter's own stack, push the constant 3, add the top two values, return the result. The bytes are in `add3.__code__.co_code`: twelve of them, `97 00 7c 00 64 01 7a 00 00 00 53 00`, which include bytes the interpreter reserves for its own use. These bytes are not instructions for the processor. They are instructions for the interpreter, and the processor runs the interpreter.

Two consequences follow, and both show in measurements. The first is that every Python instruction costs the interpreter's own work: fetch the next bytecode, decide which one it is, and carry it out. The second is that `BINARY_OP (+)` cannot be a single processor addition, because at the moment the function is compiled nothing says what `x` is. It could be an integer, a string or a list, and `+` means something different for each. The interpreter must look at the actual type of `x` every time the instruction runs. That is the price of the dynamic typing that makes Python pleasant to write.

CPython also saves the bytecode. When a module is imported, the compiled form is cached in a `.pyc` file under `__pycache__`, so the next run can skip the translation step. For a two-line module, `py_compile` produced `__pycache__/mod.cpython-312.pyc` of 219 bytes. The cache saves translation time and does not change how the bytecode runs.

How big is the interpreter's overhead? In section 2.4.1 I timed a loop, `x += i & 3` repeated 15 million times, and it took 0.57 seconds in CPython: about 38 nanoseconds per pass. The same loop written in Rust, 400 million passes, took about 0.20 seconds per run: about half a nanosecond per pass. That is a gap of roughly 75 times on this machine, in the same range as the measurements for the stats job in [section 1.3](QA-1.3-zero-cost-abstractions.md). The loops are not byte-for-byte identical and these are single timings, so treat the ratio as an order of magnitude and not a constant.

## 2.5.1.3 What `rustc` does

Rust takes the first strategy. `rustc` translates the program to machine code before it runs, which is called **ahead-of-time (AOT) compilation**. The translation passes through several forms, and `rustc` can write each one to a file with the `--emit` option, so we can follow `add3` the whole way. The forms are:

**MIR.** After parsing and type-checking, `rustc` lowers the program into the Mid-level Intermediate Representation. The Rust compiler guide describes it as "a radically simplified form of Rust" used "for certain flow-sensitive safety checks – notably the borrow checker!" and also for optimization and code generation. For `add3`:

```text
fn add3(_1: u32) -> u32 {      (abridged)
    bb0: {
        _0 = Add(copy _1, const 3_u32);
        return;
    }
}
```

The real output also contains a `debug x => _1;` line, a declaration of `_0`, and a note that `wrapping_add` was inlined, which I removed. `_1` is the argument and `_0` the return value. The whole function is one addition and a return. The checks that make Rust safe, ownership, borrowing and types, all happen on this form and before it. They are compile-time analyses, and the compiler can reject a program here. Chapters 12 and 13 are about what the checks demand.

**LLVM IR.** Next, the program is handed to a code generator. `rustc` can write out its input as LLVM IR, the intermediate language of the LLVM compiler framework, which does the final translation and further optimization:

```text
define noundef i32 @add3(i32 noundef %x) {
start:
  %_0 = add i32 %x, 3
  ret i32 %_0
}
```

This is the same function with explicit types: `i32` is a 32-bit integer.

**Assembly and object code.** Finally the code generator produces instructions for the target processor. In text form that is assembly, `leal 3(%rdi), %eax` and `retq`, and the object file holds the same instructions as bytes, `8d 47 03 c3`, the four bytes from the start of this page. The disassembler `objdump` read them back from the file as `lea 0x3(%rdi),%eax` followed by `ret`.

```text
  source  ->  MIR  ->  LLVM IR  ->  assembly  ->  object file
                                                  8d 47 03 c3
  (checks: types, ownership, borrows happen before LLVM IR)
```

The point of the chain is what is missing at the end. The object file has no types, no ownership, no borrow checker and no Rust runtime. They did their work during compilation and then left. This is what section 1.3 meant by "zero-cost": whatever the abstractions cost, they pay it in the compiler. A program that compiles has already been checked, and a program that does not compile never runs.

The optimization level changes the last steps. I compiled `add3` with `-C opt-level=0` (no optimization) and with `-C opt-level=3`. The unoptimized version used three instructions, `movl %edi, %eax`, `addl $3, %eax` and `retq`; the optimized one used two, `leal 3(%rdi), %eax` and `retq`. For a function this small the saving is trivial, and for the iterator chain in section 1.3 it was the difference between a function call per element and a fused loop. This is why measurements need a release build.

## 2.5.1.4 What each approach trades

The two designs make opposite trades, and the platform engineer's question is really about those trades.

An AOT-compiled program needs no translator at run time. You deploy the executable and nothing else, a program starts running its first instruction immediately, and no interpreter is between your code and the processor. The cost is paid earlier: a build takes time, often much longer than starting a Python script, and the output is built for one kind of processor and operating system (section 2.6). The compiler also refuses programs it cannot check, which the Python developer experiences as friction and the operations team experiences as fewer 3 a.m. surprises.

An interpreted program starts at once from source and can change while it runs, since new code can be loaded and types are decided as values appear. The same bytecode runs on any machine that has the interpreter, which is why you deploy Python by copying source and installing the same interpreter version. The cost is the interpreter's work on every instruction, and the late discovery of errors, which a test or a customer finds.

Neither is better in general. The ingest service's hot loop is the place where the 75-fold gap matters, and its configuration and glue code are the place where Python's flexibility matters. Some runtimes add a third idea, compiling hot code while the program runs, which is a way of getting some benefit of both, but it is outside this chapter and nothing in Rust's design depends on it.

## 2.5.1.5 Try it yourself

1. Run `dis.dis` on `def f(x): return x * 2 + 1`. How many instructions does CPython 3.12 use, ignoring `RESUME`? Then write the same function in Rust, compile with `-C opt-level=3 --emit=asm`, and count instructions.
2. Compile `add3` at `-C opt-level=0` and `-C opt-level=3` and compare the assembly. What does the difference tell you about "debug" builds?
3. The Rust object file for `add3` is four bytes of code. Why is a whole Rust executable of "hello world" much larger than that?
4. A colleague says "Rust is compiled, so it can't be fixed after deployment the way a Python file can." What does that claim confuse?

**Solutions.**

1. CPython's bytecode was `LOAD_FAST x`, `LOAD_CONST 2`, `BINARY_OP *`, `LOAD_CONST 1`, `BINARY_OP +`, `RETURN_VALUE`: six instructions plus `RESUME`. The optimized Rust version, `x.wrapping_mul(2).wrapping_add(1)`, compiled to two instructions, `leal 1(,%rdi,2), %eax` and `retq`: the compiler folded the multiply and the add into a single address calculation.
2. The unoptimized version has three instructions, `movl %edi, %eax`, `addl $3, %eax`, `retq`, against the optimized two. Unoptimized builds keep the compiler's straightforward translation, with no merging and no inlining, so they are slower and are meant for debugging; section 1.3 measured the cost.
3. The executable also contains the parts of the standard library the program uses, startup code, and the code for printing. The four bytes are the function; the rest is what surrounds it, and the next page shows which of that is inside the file and which is borrowed from elsewhere when the program starts. I measured a hello-world Rust executable at 4,537,048 bytes before stripping symbols and 336,752 bytes after.
4. It confuses how the program is run with how it is changed. A compiled program is changed by editing the source and building again, and the new executable replaces the old one, which is how most deployments work in any language. What a compiled program cannot do is accept new source code from a file at run time, and a Python service that does that is also taking on the risks of running unreviewed code.

## Closing thought

A processor runs only machine code, so every language has to decide who translates, and when. Python translates a little at compile time and the rest on every pass of every loop; Rust translates everything once, checks the program on the way, and leaves behind instructions that carry no trace of the checking.

Next, the step that turns the compiler's output into one runnable file: linking.

## Sources

- [The Rust Compiler Development Guide, The MIR](https://rustc-dev-guide.rust-lang.org/mir/index.html): the description of MIR as a simplified form used for the borrow checker, optimization and code generation.
- [The Rust Compiler Development Guide, Overview of the compiler](https://rustc-dev-guide.rust-lang.org/overview.html): the stages of compilation and that `rustc` can emit LLVM IR in place of machine code.
- [The rustc book, Command-line arguments](https://doc.rust-lang.org/rustc/command-line-arguments.html) and [Codegen options](https://doc.rust-lang.org/rustc/codegen-options/index.html): `--emit`, used to write MIR, LLVM IR, assembly and object files, and `-C opt-level`, used to select the optimization level.
- [Python `dis`: Disassembler for Python bytecode](https://docs.python.org/3/library/dis.html): the bytecode instructions shown and that they are CPython implementation details.
- [Python `py_compile`](https://docs.python.org/3/library/py_compile.html): compiling a source file to a cached byte-code file.

All Rust outputs were produced by `rustc` 1.99.1, edition 2024, with `--emit=mir,llvm-ir,asm,obj` and read back with `objdump`; MIR, LLVM IR and assembly text are compiler-version-specific and the MIR header itself warns that its format is subject to change. The Python outputs used CPython 3.12.3. The 38 ns and 0.5 ns figures come from the section 2.4.1 timings (0.57 s for 15 million loop passes, and 0.81 s for four runs of 400 million), as single runs. The ingest team's deployment question is a hypothetical scenario.

Verified on: 2026-12-12
