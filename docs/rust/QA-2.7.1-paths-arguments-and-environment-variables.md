# 2.7.1 Paths, Arguments, and Environment Variables

The ingest team writes its first Rust command-line tool, `ingest-check`, which reads a batch file and reports the hosts named in it. On a developer's laptop it works. In the nightly CI job it prints `No such file or directory` for a file that is plainly in the repository. A teammate tries it with a glob, `ingest-check batches/*.txt`, and the tool reports that it saw one file when there were three. A third engineer sets the backend address in a shell variable before running it, and the tool behaves as though the variable did not exist.

None of these is a bug in the tool's logic. Each comes from something the terminal does before or around the program, and the program never sees it happen. This page covers three of them: the directory the program runs in, how a command line becomes a list of arguments, and the table of environment variables a process inherits. The next page covers the standard streams and exit codes and builds the tool itself. The Rust outputs came from `rustc` 1.99.1 (edition 2024) and the shell outputs from bash on Linux.

## 2.7.1.1 Where the program is running

Every process has a **current working directory**: the folder that relative paths are measured from. A path that starts at the root, such as `/home/dev/ingest/batches/one.txt`, is an **absolute path** and means the same thing from anywhere. A **relative path** such as `batches/one.txt` has no root, so its meaning depends on the working directory of whoever is using it. Two shorthand names are always available in relative paths: `.` is the current directory and `..` is its parent.

The CI failure is a relative-path problem. I reproduced it with the standard `cat` command, which prints a file, from two different directories. In the project directory, `batches/one.txt` exists. From inside `batches/`, the same relative path points to `batches/batches/one.txt`, which does not:

```text
$ cat batches/one.txt          (run from the project directory)
host: a.example
body 1

$ cd batches
$ cat batches/one.txt          (run from inside batches/)
cat: batches/one.txt: No such file or directory
$ cat one.txt
host: a.example
body 1
```

The program and the file are the same in all three runs. The only difference is the process's working directory, which is inherited from the shell that started it. A CI system often starts jobs in a different directory from the one a developer is sitting in, which explains why a path that worked on the laptop failed in CI. A tool can print where it is, so that this is visible in a log. Rust's `std::env::current_dir()` returns it, and Python's `os.getcwd()` does the same; in the experiments below, my test program printed `cwd = /tmp/.../t27` before anything else.

## 2.7.1.2 How a command line becomes a list of arguments

When you type `ingest-check batches/*.txt`, the program does not receive the text `batches/*.txt`. A program receives a list of strings, called its **arguments**, and the shell builds that list from what you typed. To see what the list looks like, I wrote a small Rust program that prints each argument. `std::env::args()` is the Rust function that yields them, and `enumerate` numbers them from 0:

```rust
for (i, a) in std::env::args().enumerate() {
    println!("arg[{i}] = {a:?}");
}
```

The `{a:?}` asks for the quoted debug form, so that spaces and special characters are visible. Then I ran it in four ways, each exposing something the shell did first.

**Globs are expanded by the shell.** The directory `batches/` held three files. Unquoted, `*` was replaced before the program started:

```text
$ ./args batches/*.txt
arg[0] = "./args"
arg[1] = "batches/my batch.txt"
arg[2] = "batches/one.txt"
arg[3] = "batches/two.txt"
```

With quotes, the shell left the star alone, and the program received the literal pattern:

```text
$ ./args 'batches/*.txt'
arg[0] = "./args"
arg[1] = "batches/*.txt"
```

So a program that wants to understand `*` itself must be given it quoted. Most tools never do, because the shell has already done the work. This also explains the teammate's glob: `ingest-check batches/*.txt` handed the tool three arguments, and a tool that reads only the first argument sees one file.

**Spaces split arguments unless quoted.** One of the files was named `my batch.txt`. Quoted, the program received it as one argument. Unquoted, the shell split it at the space:

```text
$ ./args "batches/my batch.txt"
arg[1] = "batches/my batch.txt"

$ ./args batches/my batch.txt
arg[1] = "batches/my"
arg[2] = "batch.txt"
```

**Tilde is expanded too.** `./args ~` printed `arg[1] = "/home/<user>"`, the user's home directory (the user name is replaced here), and `./args '~'` printed `arg[1] = "~"`. A program never sees the tilde unless it is quoted.

**The first argument is the program itself.** `arg[0]` is `"./args"`, exactly as typed. The Rust documentation says the first element is "traditionally the path of the executable", though it can be set to anything. That is why the arguments a tool cares about start at index 1.

One more property comes from section 2.3. Arguments are bytes, and Rust's `env::args()` requires them to be valid Unicode. The documentation says the iterator "will panic during iteration if any argument to the process is not valid Unicode", and offers `args_os` for the case where you cannot assume that. I passed the byte `0xFF`, which is not valid UTF-8:

```text
$ ./args $'\xff'
cwd = /tmp/.../t27
arg[0] = "./args"

thread 'main' panicked at .../library/std/src/env.rs:878:51:
called `Result::unwrap()` on an `Err` value: "\xFF"
```

Python has the same boundary with a different policy: given the same byte, `sys.argv` held `'\udcff'`, a lone surrogate character that stands in for the bad byte, so no error is raised. File names on Linux are also bytes, with no promise of being UTF-8, which is why Rust has a separate `OsString` type for them, and Chapter 21 returns to it.

## 2.7.1.3 Environment variables

The third source of surprise is the **environment**: a table of `NAME=value` strings that every process carries. A new process receives a copy of its parent's table. The bash manual describes what the shell puts in that copy: the shell's initial environment, "less any pairs removed by the `unset` and `export -n` commands, plus any additions via the `export` and `declare -x` commands."

The word "export" in that sentence is what the third engineer missed. A shell has two kinds of variables, plain shell variables that only the shell can see and exported variables that are copied into the environment of the programs it starts. My test program reads `INGEST_BACKEND` and reports what it finds:

```rust
match std::env::var("INGEST_BACKEND") {
    Ok(v) => println!("INGEST_BACKEND = {v}"),
    Err(e) => println!("INGEST_BACKEND: {e:?}"),
}
```

`std::env::var` returns a result that is either the value (`Ok`) or an error (`Err`), and the `match` prints whichever arrived. I ran it four ways:

```text
$ ./args
INGEST_BACKEND: NotPresent

$ INGEST_BACKEND=b.example ./args
INGEST_BACKEND = b.example

$ INGEST_BACKEND=shell-only        (a plain shell variable)
$ ./args
INGEST_BACKEND: NotPresent

$ export INGEST_BACKEND
$ ./args
INGEST_BACKEND = shell-only
```

A variable that is merely set in the shell was invisible to the program, `NotPresent`, until it was exported. Putting an assignment before a command, as in the second line, is the manual's third case: such assignments "affect only the environment seen by that command".

The copy also runs only one way. A child process cannot change its parent's environment. I wrote a script `child.sh` that exports `INGEST_BACKEND=from-child` and prints it, and ran it from a shell where the variable was unset:

```text
$ ./child.sh
child sees: from-child
$ echo "parent after child: [${INGEST_BACKEND-unset}]"
parent after child: [unset]
```

The child saw its own change, and the parent never did. This explains a common confusion: a script that "sets" a variable does so for itself and the programs it starts, and never for the terminal you launched it from. The Python equivalents are `os.environ.get("INGEST_BACKEND")` and `os.environ["INGEST_BACKEND"] = ...`, with the same inheritance rules.

The error `NotUnicode` connects this page back to section 2.3. The Rust documentation lists two ways `env::var` can fail: `NotPresent` if the variable is unset, and `NotUnicode` "if the variable's value is not valid Unicode", with `var_os` as the alternative. I started the program with the value `0xFF` for the variable, and it reported `INGEST_BACKEND: NotUnicode("\xFF")`. The environment is bytes, and getting text out of it is a decoding step that can fail.

One environment variable shapes everything above. When you type `ingest_check` with no path, the shell searches a list of directories named by the `PATH` variable, in order, for an executable of that name. My `PATH` began with three directories under my home folder, none of which held my test program, and the rest of the list did not either, so:

```text
$ ingest_check batches/one.txt
bash: ingest_check: command not found
$ echo $?
127
```

The bash manual says that when a command is not found, "the child process created to execute it returns a status of 127". The status is the next page's subject. The fix is to say where the program is, `./ingest_check` for the current directory, or to put its directory in `PATH`.

## 2.7.1.4 Try it yourself

1. Predict what `./args "batches/*.txt"` prints, and what `./args batches/*.txt` prints if `batches/` holds three files. Then explain which one a tool that reads only `args[1]` would handle in each case.
2. You export `INGEST_BACKEND=a.example` in one terminal tab and run the tool in a second tab. What does the tool see, and why?
3. In a script, you run `export INGEST_BACKEND=prod; ./tool`, then, after the script ends, run `./tool` again from your terminal. Which runs see `prod`?
4. A CI job runs `cd /build && ./tool data/in.txt`, and the data file is at `/repo/data/in.txt`. Give two ways to make the path unambiguous.

**Solutions.**

1. The quoted form delivers the single literal argument `batches/*.txt`, because the shell does not expand a quoted star. The unquoted form delivers three arguments, in the sorted order the shell produced (`batches/my batch.txt`, `batches/one.txt`, `batches/two.txt` in my run). A tool that reads only `args[1]` receives the literal pattern in the first case, which is not a file, and `batches/my batch.txt` in the second, ignoring the other two.
2. It sees nothing: `NotPresent`. A tab is a separate shell with its own environment, and the table is copied only from a parent to the children it starts, never between unrelated processes.
3. Only the run inside the script. The script's shell exported it into its own environment and passed a copy to `./tool`. When the script ends, that environment is gone, and the terminal that started the script was never changed. This is the `child.sh` result.
4. Use an absolute path, `/repo/data/in.txt`, or change into the directory the path is relative to before running, `cd /repo && ./tool data/in.txt`. Printing `current_dir()` at start-up in the tool's log would have shown the mismatch.

## Closing thought

A program is handed three things by the process that starts it: a working directory, a list of arguments, and a copy of an environment, and the shell does a good deal of the work of building them. When a tool "sees the wrong thing", look at what the shell gave it, because the program's code almost never sees what you typed.

Next, what a program does with its output, and how it tells its caller whether it worked.

## Sources

- [The Bash Reference Manual, Command Execution Environment and Environment](https://www.gnu.org/software/bash/manual/html_node/Environment.html): the contents of the environment a command inherits, how `export` and `unset` change it, and that assignments before a command affect only that command.
- [The Bash Reference Manual, Exit Status](https://www.gnu.org/software/bash/manual/html_node/Exit-Status.html): the exit status 127 for a command that is not found.
- [std::env::args](https://doc.rust-lang.org/std/env/fn.args.html): that the first argument is traditionally the executable path and that iteration panics on arguments that are not valid Unicode, with `args_os` as the alternative.
- [std::env::var](https://doc.rust-lang.org/std/env/fn.var.html): the `NotPresent` and `NotUnicode` errors and `var_os`.
- [std::env::current_dir](https://doc.rust-lang.org/std/env/fn.current_dir.html): returns the current working directory.
- [Python `os`: `getcwd` and `environ`](https://docs.python.org/3/library/os.html): the Python counterparts.

All shell and Rust outputs were produced on one Linux machine with bash and `rustc` 1.99.1, in a scratch directory that held three files in `batches/`. Paths are shortened where marked. The CI job, the three engineers and their commands are a hypothetical scenario that continues the ingest service; the behaviors they run into were each reproduced.

Verified on: 2026-12-12
