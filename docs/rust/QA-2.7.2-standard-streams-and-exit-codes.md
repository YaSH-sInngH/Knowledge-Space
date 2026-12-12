# 2.7.2 Standard Streams and Exit Codes: Building `ingest-check`

The CI job from [section 2.7.1](QA-2.7.1-paths-arguments-and-environment-variables.md) has two more complaints. The first: when `ingest-check` finds a batch with no host header it prints a complaint, but the CI step is marked green and the bad batch ships anyway. The second: another team pipes the tool's output into `wc -l` to count hosts, and their count is polluted by the tool's error messages. Both are about how a program talks to the outside: it says something to a person or another program through streams, and it says whether it succeeded through a single number.

This page builds the tool in explained pieces and uses it to explain both. The Rust code and every output came from programs compiled with `rustc` 1.99.1 (edition 2024) and run under bash on a Linux machine; Python equivalents are noted where they differ.

## 2.7.2.1 Three streams

Every program starts with three open channels. The Linux manual page for `stdin(3)` describes them: "one for input, one for output, and one for printing diagnostic or error messages", called standard input, standard output and standard error. The page adds that they are "typically attached to the user's terminal ... but might instead refer to files or other devices, depending on what the parent process chose to set up." The operating system names them with numbers: "the integer file descriptors associated with the streams stdin, stdout, and stderr are 0, 1, and 2, respectively."

The reason for two output streams is that a program usually produces two kinds of output. There is the result, which another program may want to read, and there are messages about the run itself, which a person wants to see. If both went to the same stream, a downstream program would have to tell them apart. With two streams the caller can send the result one place and the messages another. In Python the three are `sys.stdin`, `sys.stdout` and `sys.stderr`, and `print(..., file=sys.stderr)` writes to the last one. In Rust, `println!` writes to standard output and `eprintln!` writes to standard error.

## 2.7.2.2 Building the tool

A note on names: the tool is called `ingest-check` in prose and in its messages, and the compiled file in my commands is `ingest_check`, because the source file is `ingest_check.rs` and `rustc` names the executable after it. `ingest-check` has a clear job. Given a batch, from a file named on the command line or from standard input when no file is named, print each host named by a `host:` line, one per line, to standard output. If the file cannot be read, say so on standard error and fail. If no host header exists, say so on standard error and fail differently. Here it is in pieces.

**Piece 1: get the arguments.** `std::env::args()` yields the arguments, as section 2.7.1 showed, and `.collect()` gathers them into a `Vec<String>`, the growable list of section 2.1.2:

```rust
let args: Vec<String> = std::env::args().collect();
```

The element at index 0 is the program's name, so the file argument, if any, is at index 1. `args.get(1)` asks for it without risk: it returns `Some(&path)` when the index exists and `None` when it does not, where indexing with `args[1]` would panic on a missing argument.

**Piece 2: get the text, from a file or from standard input.** We need a `String` to hold the batch, which will be filled in by one of two paths. A variable that will be changed after it is created is declared with `mut`. A `match` chooses a branch on the shape of a value, here whether an argument exists:

```rust
let mut text = String::new();
match args.get(1) {
    Some(path) => match std::fs::read_to_string(path) {
        Ok(contents) => text = contents,
        Err(e) => {
            eprintln!("ingest-check: cannot read {path}: {e}");
            return ExitCode::from(2);
        }
    },
    None => {
        std::io::stdin().read_to_string(&mut text).unwrap();
    }
}
```

`std::fs::read_to_string(path)` reads a whole file and returns either `Ok(contents)` or `Err(e)`, an error value that describes what went wrong. The inner `match` handles both. On success it moves the contents into `text`. On failure it prints on standard error and returns early with the number 2, which we come back to. In the `None` branch there is no file, so it reads standard input: `read_to_string(&mut text)` appends everything arriving on stdin to `text`, and `&mut text` hands over a mutable reference so it can write into the variable (section 2.2). The `.unwrap()` means "stop the program with a panic if this failed", which is acceptable in a first version and is replaced by proper handling in Chapter 22.

**Piece 3: scan for hosts.** `text.lines()` splits the text into lines. For each one, `line.strip_prefix("host: ")` returns `Some(rest)` if the line starts with that prefix, where `rest` is the line without it, and `None` otherwise. `if let Some(host) = ...` runs its block only for `Some`:

```rust
let mut hosts = 0;
for line in text.lines() {
    if let Some(host) = line.strip_prefix("host: ") {
        hosts += 1;
        println!("{host}");
    }
}
```

Trace the first test batch, whose two lines are `host: a.example` and `body 1`. For the first line the prefix matches, so `host` is `a.example`, `hosts` goes from 0 to 1, and `a.example` is printed on stdout. For the second line the prefix does not match, `strip_prefix` returns `None`, and the block is skipped. After the loop `hosts` is 1.

**Piece 4: report success or failure.** If `hosts` is still 0 after the loop, complain on standard error and return a different number:

```rust
if hosts == 0 {
    eprintln!("ingest-check: no host header found");
    return ExitCode::from(1);
}
ExitCode::SUCCESS
```

The whole program, with the function signature and imports, is:

```rust
use std::io::Read;
use std::process::ExitCode;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().collect();

    let mut text = String::new();
    match args.get(1) {
        Some(path) => match std::fs::read_to_string(path) {
            Ok(contents) => text = contents,
            Err(e) => {
                eprintln!("ingest-check: cannot read {path}: {e}");
                return ExitCode::from(2);
            }
        },
        None => {
            std::io::stdin().read_to_string(&mut text).unwrap();
        }
    }

    let mut hosts = 0;
    for line in text.lines() {
        if let Some(host) = line.strip_prefix("host: ") {
            hosts += 1;
            println!("{host}");
        }
    }

    if hosts == 0 {
        eprintln!("ingest-check: no host header found");
        return ExitCode::from(1);
    }
    ExitCode::SUCCESS
}
```

`use std::io::Read` brings the `read_to_string` method for stdin into scope, and `fn main() -> ExitCode` says that `main` returns the number the process will exit with. The Rust documentation describes `ExitCode` as "the status code the current process can return to its parent under normal termination".

## 2.7.2.3 What the exit code is for

The number a program returns when it finishes is its **exit status**, or exit code. By convention, zero means success and anything else means failure. The bash manual puts it this way: "a command which exits with a zero exit status has succeeded", and a non-zero status indicates failure, "a variety of ways to indicate various failure modes". The caller reads it, in a shell, from the special variable `$?`. This is the CI job's missing piece: a CI step is green when the command exits 0 and red otherwise, so a tool that prints a complaint and exits 0 passes, and one that prints the same complaint and exits 1 fails the build.

I ran the tool through its cases:

| Command | Output | Exit |
|---|---|---:|
| `./ingest_check batches/one.txt` | stdout: `a.example` | 0 |
| `./ingest_check batches/nope.txt` | stderr: `ingest-check: cannot read batches/nope.txt: No such file or directory (os error 2)` | 2 |
| `./ingest_check batches/bad.txt` (a file with only `body only`) | stderr: `ingest-check: no host header found` | 1 |
| `printf 'host: c.example\n' \| ./ingest_check` | stdout: `c.example` | 0 |

Each row is a decision. Exit 2 means the tool could not do its job at all and 1 means it did the job and the data failed, so a script can tell "fix the path" apart from "reject the batch". Those two numbers are this tool's own choice, and the shell ascribes meaning to only a few. The bash manual defines 127 for a command that is not found, 126 for one that is found but cannot be executed, and, for a command killed by a signal numbered N, the status `128+N`. In the runs behind this chapter I saw several of these, and they now explain themselves:

| Status | Where it appeared | Reason |
|---:|---|---|
| 0 | `ingest_check` on a good file | success |
| 101 | the `&s[0..3]` panic (section 2.3.4) and the broken pipe below | a Rust panic |
| 126 | running a WebAssembly file as a program (section 2.6) | found, not executable |
| 127 | the missing `libgreet.so` (2.5.2) and `ingest_check` not on the `PATH` (2.7.1) | the shell's "not found" status |
| 134 | the stack overflow (section 2.1.2) | `128 + 6`, signal 6, abort |
| 139 | `kill -SEGV` on a test process (this page's run) | `128 + 11`, signal 11, segmentation fault |

I checked the signal numbers with `kill -l 6 9 11`, which printed `ABRT KILL SEGV`. Status 139 is the 3 a.m. crash of [section 1.1](QA-1.1-the-three-goals-safety-speed-concurrency.md), a segmentation fault, seen from the outside: the process left no message, only the number a monitoring script would read. Python's own conventions are similar. In my runs an uncaught exception made the interpreter exit with 1, and `sys.exit(3)` exited with 3; a Python process killed by a signal appears to its Python parent as a negative number, `-6` for `os.abort()`, because Python reports the signal itself.

## 2.7.2.4 Streams in practice: redirection and pipes

With the tool built, the "polluted `wc -l`" complaint can be answered. The shell lets you connect each stream to something else before the program starts. `>` sends standard output to a file, `2>` sends standard error to a file, and `|` connects one program's standard output to the next program's standard input. I ran the failing batch through `wc -l`, which counts lines:

```text
$ ./ingest_check batches/bad.txt | wc -l
ingest-check: no host header found
0
```

The message reached the terminal, because standard error is not part of the pipe. The `0` is the count of lines on standard output, which was empty. That is the design working: data goes down the pipe and diagnostics go to the person. Two redirections together split the two kinds of output into files:

```text
$ ./ingest_check batches/one.txt > hosts.txt 2> errors.txt
$ cat hosts.txt
a.example
$ ./ingest_check batches/nope.txt > hosts.txt 2> errors.txt
$ cat errors.txt
ingest-check: cannot read batches/nope.txt:
  No such file or directory (os error 2)
```

On the first run `hosts.txt` held the hosts and `errors.txt` stayed empty; on the second, the reverse. To merge both into one place, `2>&1` copies the destination of descriptor 1 onto descriptor 2, and the order of redirections matters. The bash manual's example is `ls > dirlist 2>&1`, which sends both to the file, while `ls 2>&1 > dirlist` "directs only the standard output to file `dirlist`, because the standard error was made a copy of the standard output before the standard output was redirected to `dirlist`". I ran the second form on the missing file: the error message appeared on the terminal and the file was empty. Python and Rust programs need no change for any of this, because the streams are the operating system's.

A program can ask where its streams go. In Rust, the `IsTerminal` trait's `is_terminal()` method answers whether a stream is attached to a terminal, and Python's `isatty()` does the same, so a tool can print colors only for people. My command runner is not a terminal, so every stream reported `false` in my runs and I could not show the `true` case.

## 2.7.2.5 A failure unique to pipes

One more behavior in this area surprises people in both languages. I made a file of 200,000 host lines and piped the tool into `head -1`, which exits after reading one line:

```text
$ ./ingest_check big.txt | head -1
h0.example

thread 'main' panicked at .../std/src/io/stdio.rs:1168:9:
failed printing to stdout: Broken pipe (os error 32)
```

`head` read its line and exited, which closed its end of the pipe. The next `println!` in `ingest_check` had nowhere to write, and the operating system reported a broken pipe. The Rust documentation for `println!` says it "panics if writing to `io::stdout` fails", so the tool panicked, and `${PIPESTATUS[*]}` showed `101 0`: the tool exited with 101, `head` with 0. Python reacts with a `BrokenPipeError` exception instead of a panic; a small Python script printing 200,000 numbers into `head -1` raised it and exited with status 1. A tool meant to sit in pipelines needs a decision about this: treat a closed output as a normal end of work, not as a crash. `println!` leaves no room for that decision, and Chapter 22 on error handling gives the tools for handling a failed write instead of panicking.

## 2.7.2.6 Try it yourself

1. Predict the exit status of `./ingest_check batches/two.txt`, and of the same command on an empty file. Then run them.
2. Write a command line that saves the tool's hosts for `batches/one.txt` to `hosts.txt` and its error messages to `errors.txt`, and says what each file holds on success and on failure.
3. `./ingest_check big.txt | head -1` exits with status 101 in the tool. Explain it in terms of the streams.
4. Change the tool to accept many files, `./ingest_check batches/*.txt`, print `path: host` for every host, and exit with the worst status it saw, where 2 is worse than 1.

**Solutions.**

1. `batches/two.txt` holds `host: b.example`, so the tool prints `b.example` and exits 0. An empty file has no `host: ` line, so the tool prints `ingest-check: no host header found` and exits 1. My loop over every file in `batches/` reported `FAILED (1)` for `batches/my batch.txt`, which is empty, and for `batches/bad.txt`.
2. `./ingest_check batches/one.txt > hosts.txt 2> errors.txt`. On success `hosts.txt` holds `a.example` and `errors.txt` is empty. On a failing run, such as with `batches/nope.txt`, `hosts.txt` is empty and `errors.txt` holds the message, as in the page's runs.
3. `head -1` closes its end of the pipe after one line. The tool's next write to standard output fails with a broken pipe, and Rust's `println!` panics when a write fails, which gives exit status 101, the panic status. The status of `head` itself is 0.
4. A version that loops over `std::env::args().skip(1)` and keeps the worst status:

   ```rust
   use std::process::ExitCode;

   fn main() -> ExitCode {
       let mut status = 0u8;
       for path in std::env::args().skip(1) {
           let text = match std::fs::read_to_string(&path) {
               Ok(t) => t,
               Err(e) => {
                   eprintln!("ingest-check: cannot read {path}: {e}");
                   status = status.max(2);
                   continue;
               }
           };
           let mut hosts = 0;
           for line in text.lines() {
               if let Some(host) = line.strip_prefix("host: ") {
                   hosts += 1;
                   println!("{path}: {host}");
               }
           }
           if hosts == 0 {
               eprintln!("ingest-check: {path}: no host header found");
               status = status.max(1);
           }
       }
       ExitCode::from(status)
   }
   ```

   `status.max(2)` keeps the larger of the old status and 2, so a later success cannot hide an earlier failure, and `continue` skips to the next file after an unreadable one. I ran it on the four files in `batches/`: it printed `batches/one.txt: a.example` and `batches/two.txt: b.example` on standard output, two `no host header found` messages on standard error (for `bad.txt` and the empty `my batch.txt`), and exited 1. With `batches/one.txt batches/gone.txt` it printed the host, then a `cannot read` message, and exited 2.

## Closing thought

A command-line program has three streams and one number. Put the result on standard output, the commentary on standard error, and the verdict in the exit code, and every shell, pipeline and CI system knows how to use it without having to read your messages.

That finishes the terminal. The next section covers the tool a project uses to keep track of its own history: Git.

## Sources

- [stdin(3), Linux manual page](https://man7.org/linux/man-pages/man3/stdin.3.html): the three standard streams and that their descriptors are 0, 1 and 2.
- [The Bash Reference Manual, Redirections](https://www.gnu.org/software/bash/manual/html_node/Redirections.html): redirection of descriptors 1 and 2, `2>&1`, and why the order matters.
- [The Bash Reference Manual, Exit Status](https://www.gnu.org/software/bash/manual/html_node/Exit-Status.html): zero as success, 126 and 127, and `128+N` for fatal signals.
- [std::process::ExitCode](https://doc.rust-lang.org/std/process/struct.ExitCode.html): the status a process returns to its parent under normal termination.
- [`println!` in the Rust standard library](https://doc.rust-lang.org/std/macro.println.html): that it panics if writing to standard output fails.
- [std::io::IsTerminal](https://doc.rust-lang.org/std/io/trait.IsTerminal.html) and [`Stdout`](https://doc.rust-lang.org/std/io/struct.Stdout.html): checking for a terminal, and that standard output is line-buffered when attached to one.

All runs used `rustc` 1.99.1 (edition 2024) and bash on one Linux machine, with the 200,000-line `big.txt` generated for the broken-pipe test. The long panic location is shortened with `...`, and one error line in the redirection example is wrapped onto two lines. Python behaviors came from CPython 3.12.3 runs: `sys.exit(3)` gave 3, an uncaught exception gave 1 and `os.abort()` gave `-6`. The CI job and the other team's `wc -l` are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
