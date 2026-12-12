# 2.5.2 Linking: Static and Dynamic

The deployment plan for the ingest service's first Rust build is simple: build on a developer's laptop, copy the executable into a minimal container image, run it. The platform engineer tries it, and the container prints an error like `error while loading shared libraries`, followed by the name of a file the image does not have. The executable is complete. The compiler succeeded, and the file runs on the laptop. Yet it is not self-contained, and the reason is a step that the previous page deliberately left out.

[Section 2.5.1](QA-2.5.1-interpreting-and-compiling.md) ended with an object file: machine code for one compilation unit, with no way to run it by itself. This page covers what turns object files into an executable, called **linking**, the two ways the pieces can be joined, and what Rust does by default. C programs and the dynamic libraries that Python itself loads illustrate the mechanism most clearly, so they appear here alongside Rust. Outputs are from `gcc` 13.3.0, `rustc` 1.99.1 (edition 2024) and CPython 3.12.3 on an x86-64 Linux machine with glibc 2.39.

## 2.5.2.1 Why an object file is incomplete

A program is never one piece of code. The service's `main` calls a function `greet` that is in another file, which calls `puts`, a function in the C library. When the compiler translates `main`, it knows that a call to `greet` goes somewhere, but not where, because `greet` is compiled separately and has no address yet. So the object file contains the call with a hole in it and a note saying what belongs in the hole.

I made the smallest example in C: `main.c` calls `greet()`, and `greet.c` defines `greet`, which calls `puts`. `nm` lists the **symbols** in an object file, the names it defines or needs:

```text
$ nm main.o
                 U greet
0000000000000000 T main

$ nm greet.o
0000000000000000 T greet
                 U puts
```

`T` means "defined here, in the code section" and `U` means "undefined: needed from somewhere else". `main.o` defines `main` and needs `greet`. `greet.o` defines `greet` and needs `puts`. Disassembling `main.o` with relocation entries shows the hole:

```text
   8:  e8 00 00 00 00      call   d <main+0xd>
          9: R_X86_64_PLT32   greet-0x4
```

The bytes `e8 00 00 00 00` are a call instruction whose four-byte target is zero. The second line is a **relocation**: a note to the linker saying that the four bytes at offset 9 must be filled in with the address of `greet`. The **linker** is the program that reads all the object files, matches each undefined symbol with a definition, and fills in the holes. After linking `main.o` and `greet.o` together, the same call reads `e8 07 00 00 00`, a call to `115d <greet>`: the hole is now a real distance.

Rust follows the same scheme, with `rustc` running a linker at the end of a build. Each crate is compiled separately, the pieces refer to each other by symbols, and linking joins them.

## 2.5.2.2 Static linking: copy the code in

For symbols that live in a library, there are two ways to supply the definition. The first is **static linking**: the linker copies the needed code out of the library and into the executable. A static library on Linux is an archive of object files with the extension `.a`. I packed `greet.o` into `libgreet.a` and linked `main.c` against it:

```text
$ gcc main.c -L. -l:libgreet.a -o app_static_lib
$ ./app_static_lib
host: a.example
$ ldd app_static_lib
        linux-vdso.so.1
        libc.so.6 => /lib/x86_64-linux-gnu/libc.so.6
        /lib64/ld-linux-x86-64.so.2
```

The `ldd` command lists the dynamic libraries an executable needs, and `libgreet` is not among them, because its code is now inside the executable. I then moved the library away and ran the program again:

```text
$ mv libgreet.a libgreet.a.gone
$ ./app_static_lib
host: a.example
```

It still ran, because after linking the archive is not needed. The executable carries its own copy of `greet`. The price is that the executable is larger and that it holds a frozen copy: if `greet` is fixed in the library, this executable keeps the old code until it is linked again.

`ldd` still lists `libc.so.6` for this program. Only `greet` was linked statically, and the C library, where `puts` lives, was linked the other way.

## 2.5.2.3 Dynamic linking: find it at startup

The second way is **dynamic linking**. The executable does not contain the library's code. It records the name of the library it needs, and a program called the **dynamic loader** finds that library and wires up the calls each time the program starts. A dynamic library on Linux is a **shared object** with the extension `.so`. I built `greet` as one, linked `main.c` to it, and ran it:

```text
$ gcc -shared -fPIC greet.c -o libgreet.so
$ gcc main.c -L. -lgreet -Wl,-rpath,. -o app_dyn
$ ./app_dyn
host: a.example
$ ldd app_dyn
        libgreet.so => ./libgreet.so
        libc.so.6 => /lib/x86_64-linux-gnu/libc.so.6
```

(`-fPIC` makes the library's code usable at any address, `-L.` and `-lgreet` name the library, and `-Wl,-rpath,.` tells the loader to look in the current directory.) Now `libgreet.so` is listed, found at startup. I moved it away and ran the same unchanged executable:

```text
$ mv libgreet.so libgreet.so.gone
$ ./app_dyn
./app_dyn: error while loading shared libraries:
  libgreet.so: cannot open shared object file:
  No such file or directory
$ echo $?
127
```

This is the error the platform engineer saw, reproduced. The executable is intact; what is missing is a file it depends on at start, and the exit status printed by `echo $?` was 127. The same mechanism has a second effect. I rebuilt the library from a modified `greet.c` that prints `host: b.example`, put it where the old one was, and ran `app_dyn` again with no relinking:

```text
$ ./app_dyn
host: b.example
$ ./app_static_lib
host: a.example
```

The dynamically linked program picked up the new code and the statically linked one did not. That is the trade in one demonstration. A shared library can be replaced without rebuilding the programs that use it, which is convenient for fixes and a hazard for reproducibility, and a statically linked program is only what you built.

Python is a dynamic-library program in this sense. Its standard library contains extension modules that are shared objects loaded when you import them. In my run, `_ssl` and `_json` printed paths such as `/usr/lib/python3.12/lib-dynload/_ssl.cpython-312-x86_64-linux-gnu.so`. The C extension from [section 1.1](QA-1.1-the-three-goals-safety-speed-concurrency.md) that crashed at 3 a.m. is the same kind of file, loaded into the Python process, which is why its memory error took the interpreter down with it. Python can also load a library at run time on request: with `ctypes.CDLL`, I opened the C math library and called its `sqrt` on 2.0, getting `1.4142135623730951`.

## 2.5.2.4 What Rust does by default

Now the Rust build. I compiled a hello-world program and asked what it depends on:

```text
$ readelf -d hello_dyn | grep NEEDED
 Shared library: [libgcc_s.so.1]
 Shared library: [libc.so.6]
 Shared library: [ld-linux-x86-64.so.2]
```

So the default Rust build for this target is dynamic with respect to the **C runtime**, glibc's `libc.so.6` and its companions, but not with respect to Rust itself. The Rust Reference explains the second half: Rust libraries are compiled to `rlib` files, "a 'static Rust library'", and this form "is used to produce statically linked executables". The standard library and every crate your program depends on, including those Cargo downloads, are copied into the executable. The Reference also says the C runtime is linked dynamically by default for most targets, with a list of exceptions that are static by default, including `x86_64-unknown-linux-musl`. A target that supports it can switch with the `crt-static` option, which I used:

```text
$ rustc -C target-feature=+crt-static hello.rs -o hello_static
$ ldd hello_static
        statically linked
```

The executable shows no dependencies at all, which is exactly what the minimal container needs. The cost shows in the file sizes. I measured the same hello-world program two ways, and a C hello-world for comparison:

| Program | Linked | Size | After `strip` |
|---|---|---:|---:|
| Rust | dynamic C runtime | 4,537,048 bytes | 336,752 bytes |
| Rust | `+crt-static` | 5,483,344 bytes | 1,210,032 bytes |
| C | dynamic | 15,960 bytes | 14,472 bytes |
| C | `-static` | 785,336 bytes | 706,576 bytes |

`strip` removes symbol names and debugging data, which are not needed to run. The Rust executables are large before stripping because they carry the standard library's symbols, and the numbers are specific to this toolchain. What the table shows is the direction: a fully static executable is bigger than its dynamic twin by roughly the size of the C library code, here about 0.9 MB for Rust and 0.7 MB for C.

There is one more thing the loader checks that explains why "builds on my laptop, fails elsewhere" is common. The dynamic Rust executable records not only which libraries it needs but which **versions** of the symbols it uses. I listed them with `objdump -T hello_dyn` and the highest version string was `GLIBC_2.34`, linked on a machine whose glibc is 2.39. The Rust platform support page lists glibc 2.17 or newer as the requirement for the `x86_64-unknown-linux-gnu` target, which is the project's stated floor for the standard library, and does not say what a binary linked on a newer system will demand. I did not run this executable on an older glibc, so I cannot say from my own run whether an older system would reject it. The practical question for the deployment is what the target image has, and a static build, or a build made on an image no newer than the target, removes the question.

## 2.5.2.5 Choosing, with the ingest service

For the service's deployment, the decision follows from the failure.

```text
                dynamic C runtime          +crt-static
  needs on      libc.so.6, libgcc_s,       nothing
  target        ld-linux (and versions)
  size          smaller                    larger (measured)
  libc fixes    pick up on restart         need a rebuild
  failure mode  "error while loading       none of that kind
                shared libraries"
```

The container image either ships those libraries or it does not. If it is a standard distribution image that has glibc, dynamic linking works and the executable is small. If it is a minimal image with no C library, a static build is the choice, and Rust's `-musl` targets are static by default. This is a deployment decision made with `ldd` on the executable you plan to ship, and the Rust Reference's own advice is to "inspect the resulting binary to ensure that it's linked as you would expect after the compiler succeeds".

## 2.5.2.6 Try it yourself

1. Run `ldd` on a Rust executable you built. Which libraries does it list? Now build it with `-C target-feature=+crt-static` and run `ldd` again. What changed, and what happened to the file size?
2. In the C example, what do `nm` letters `T` and `U` mean? Which one is `puts` in `greet.o`, and who supplies its definition?
3. After building `app_dyn`, you replace `libgreet.so` with a rebuilt version that prints something else. Predict what `app_dyn` and `app_static_lib` print, and say what this means for security patches.
4. A teammate wants to copy a Rust executable into an image with no C library. What check would you run first, and what are two ways to make it work?

**Solutions.**

1. On my machine the dynamic build listed `libgcc_s.so.1`, `libc.so.6` and the loader `ld-linux-x86-64.so.2`; the `+crt-static` build printed `statically linked`. The file grew from 4,537,048 to 5,483,344 bytes unstripped. A static build is larger because it contains the C runtime code that the dynamic one borrows.
2. `T` is a symbol defined in this file's code, and `U` is a symbol the file needs from elsewhere. In `greet.o`, `puts` is `U`. Its definition comes from the C library, which the linker joins in as a shared library at link time and the loader finds at startup.
3. `app_dyn` printed the new text, `host: b.example`, because the loader picked up the replacement library; `app_static_lib` still printed `host: a.example`. For security, a flaw fixed in a shared library is fixed for every dynamically linked program that is restarted, and a statically linked program has to be rebuilt to get the fix.
4. Run `ldd` on the executable. If it lists libraries, the image needs them. You can make it work by adding the needed libraries to the image, or by building statically with `-C target-feature=+crt-static` (or a `-musl` target) so that it needs none. (I verified the `ldd` output for both builds but did not run a container without a C library.)

## Closing thought

An object file is a sentence with blanks in it, and linking is the step that fills the blanks, either by copying the answers in or by promising to look them up at startup. Which you chose is what the executable carries around: everything it needs, or a list of things it expects the machine to have.

Next, why the machine matters so much: the processor and operating system an executable is built for, and how to name them.

## Sources

- [The Rust Reference, Linkage](https://doc.rust-lang.org/reference/linkage.html): `rlib` as a static Rust library used to produce statically linked executables, the static and dynamic C runtimes and the `crt-static` target feature, the list of targets that are static by default, and the advice to inspect the resulting binary.
- [The rustc book, Platform Support](https://doc.rust-lang.org/rustc/platform-support.html): the stated glibc 2.17+ requirement for `x86_64-unknown-linux-gnu`, and the musl targets.
- [ldd(1), Linux manual page](https://man7.org/linux/man-pages/man1/ldd.1.html): that `ldd` prints the shared objects (shared libraries) required by a program. The symbol, relocation and needed-library listings came from `nm`, `objdump` and `readelf` run locally.
- [Python `ctypes`](https://docs.python.org/3/library/ctypes.html): `CDLL`, used to load the C math library at run time.

The C examples used `gcc` 13.3.0 on Ubuntu with glibc 2.39, the Rust examples used `rustc` 1.99.1, and the Python examples used CPython 3.12.3. File sizes depend on the toolchain and are single measurements, and the `ldd` listings are shortened by removing load addresses. The loader error message is wrapped onto three lines to fit the page. The container, its missing library and the deployment story are a hypothetical scenario; the `error while loading shared libraries` message itself was reproduced locally with `libgreet.so`.

Verified on: 2026-12-12
