# 2.4.1 Processes and Threads

The ingest service forwards every batch to a backend that takes about 200 milliseconds to answer. One worker handles ten batches in two seconds, and the queue is getting longer. Someone proposes "run more workers." Someone else asks the question that decides what that means: more of what? Another copy of the program, or more lines of execution inside the same program? The two behave differently in ways that matter for memory, for crashes, and for speed, and this page measures the differences. The next two pages use the same service to look at what a worker does while it waits.

All Rust output below came from `rustc` 1.99.1 (edition 2024) and all Python output from CPython 3.12.3, on one x86-64 Linux machine with 12 cores (`os.cpu_count()` printed 12).

## 2.4.1.1 A process has a private address space

A **process** is a running instance of a program. The Linux manual page for `fork` states the property that matters: the operating system creates a new process by duplicating an existing one, and "the child process and the parent process run in separate memory spaces. At the time of `fork()` both memory spaces have the same content. Memory writes ... performed by one of the processes do not affect the other."

That separate memory space is the address space from [section 2.1.1](QA-2.1.1-bytes-addresses-and-pointers.md): a process sees its own map of numbered bytes, and the numbers mean nothing outside it. I tested what that implies with a Python program that creates a list, forks, and lets the child change its list:

```python
data = [1, 2, 3]
pid = os.fork()
if pid == 0:
    data.append(99)
    print(f"child  pid={os.getpid()} data={data} id={id(data):#x}")
    os._exit(0)
os.waitpid(pid, 0)
print(f"parent pid={os.getpid()} data={data} id={id(data):#x}")
```

`os.fork()` returns twice: in the parent it returns the child's process id, and in the child it returns 0, so the `if pid == 0` branch runs only in the child. `os.waitpid` makes the parent wait for the child to finish. I got:

```text
child  pid=837393 data=[1, 2, 3, 99] id=0x717647dad200
parent pid=837350 data=[1, 2, 3] id=0x717647dad200
```

Look at the two `id` values. They are the same number. In CPython the `id` of an object is its address, so two different lists appear to live at one address, and one of them has 99 in it. There is no contradiction, because the address is only meaningful inside one process. The child inherited the parent's address space with the list at `0x717647dad200`, wrote to its own copy, and the parent's list, at the same address in a different space, did not change. The child also has its own pid: `837393` against `837350`.

This is the strongest isolation the operating system offers. A crash in the child cannot corrupt the parent's memory. It is also the reason that processes cannot share a Python list: any data one process wants the other to see has to be sent through something the operating system provides, such as a socket or a pipe, as bytes (section 2.3), and received on the other side.

## 2.4.1.2 Threads share the address space

A **thread** is a line of execution inside a process. A process always has at least one, the main thread, and can start more. The Linux `pthreads` manual states the division of what is shared: threads in one process "share the same global memory (data and heap segments), but each thread has its own stack (automatic variables)."

Section 2.1.2 gave us the vocabulary to check that sentence. Each thread needs its own stack because each one calls functions independently, and frames of one call chain would be corrupted by another's. The heap is shared because it belongs to the process. I wrote a Rust program that starts two threads and prints the address of a local variable in each, along with the address of the heap block of a shared vector. `Arc` is a shared pointer that lets several threads hold the same value; Chapter 36 explains it, and here it only gives each thread a handle to one `Vec`:

```rust
let shared = Arc::new(vec![10u8, 20, 30]);
// in each thread (and in main):
let local = i as u8;
format!("thread{i} local {:p}  shared heap {:p}", &local, s.as_ptr())
```

```text
main    local 0x7ffef9939f9f  shared heap 0x631ada19cd60
thread0 local 0x7dab4f7fed4f  shared heap 0x631ada19cd60
thread1 local 0x7dab4f5fdd4f  shared heap 0x631ada19cd60
```

The `shared heap` address is identical in all three: one block, visible to every thread. The locals are in three different places, one per stack. The two spawned threads' locals differ by `0x201000`, which is 2,101,248 bytes. The standard library documentation says the default stack for a spawned thread is currently 2 MiB (2,097,152 bytes) on Tier-1 platforms, so the stacks sit about that far apart, with 4,096 bytes of difference that I did not investigate. The main thread's stack is at an address that starts `0x7ffe`, the region we saw labelled `[stack]` in section 2.1.1.

```text
      process A                     process B
  +-------------------+         +-------------------+
  | heap  (shared by  |         | heap              |
  |  A's threads)     |         |                   |
  |  stack t1 | t2    |         |  stack t1         |
  +-------------------+         +-------------------+
   A and B cannot see each other's memory without
   the operating system's help (sockets, pipes, files)
```

The Python experiment showed the same difference from the other side. After the fork, I started a thread that appended `7` to `data`, and the main thread saw it: `parent data=[1, 2, 3, 7]`. A thread's write to shared data is visible to the others immediately, which is what makes threads convenient and what makes them dangerous. Two threads changing the same data at once is a **data race**, one of the bugs Rust is designed to rule out (section 1.1), and Chapters 40 to 46 return to it.

## 2.4.1.3 Which one gets you speed?

Back to the service. We want ten batches to finish faster than two seconds, and we have 12 cores. The service's real work is waiting, which the next page measures. First, though, a control experiment answers the question "more of what?" for work that does compute, using a loop with no waiting. I wrote a Python function `burn` that adds `i & 3` to a total for each `i` in a loop of 15 million passes (`for i in range(n): x += i & 3`) and ran four copies of it four ways:

```text
1 job                  0.57s
4 jobs, one after      2.44s
4 jobs, 4 threads      2.73s
4 jobs, 4 processes    0.84s
```

Four jobs one after another took 2.44 seconds, about four times one job, as expected. Four processes took 0.84 seconds: the operating system ran them on separate cores at the same time. Four threads took 2.73 seconds, no faster than doing them one by one. On a machine with 12 cores, four threads of Python ran no faster than one.

The reason is a feature of CPython. The Python glossary defines the **global interpreter lock**, or GIL, as "the mechanism used by the CPython interpreter to assure that only one thread executes Python bytecode at a time", and notes that it comes "at the expense of much of the parallelism afforded by multi-processor machines." The `threading` documentation draws the practical conclusion: to use multiple cores for computation, "you are advised to use multiprocessing or `concurrent.futures.ProcessPoolExecutor`. However, threading is still an appropriate model if you want to run multiple I/O-bound tasks simultaneously." The glossary adds that "the GIL is always released when doing I/O", which is why the next page's threads do help. The documentation also says that as of Python 3.13 a free-threaded build can disable the GIL, but "this feature is not available by default". The interpreter I used is 3.12.3, which has no such option, so these numbers describe the GIL case.

The same experiment in Rust has no interpreter lock to wait for. I ran a loop of 400 million iterations four times in a row, and then on four threads:

```text
4 jobs one after another: 0.81s
4 jobs on 4 threads:      0.22s
```

Here four threads were about 3.7 times faster than running the jobs in sequence, which is close to the 4 cores that could be used at once. The jobs in the Python and Rust runs are different sizes, so compare each run against its own baseline, not the two against each other.

There is a cost on the process side that the timings hide. Each process has its own heap, so data both of them need must be copied or sent. Sixteen worker processes that each need the 2-million-entry routing cache from [section 1.2](QA-1.2-no-garbage-collector-what-it-buys-and-costs.md) need sixteen copies of it, unless the operating system shares pages between them (the `fork` manual page says Linux does this with copy-on-write pages, so that a copy is made only when one side writes). Threads share one copy outright. That is why the Rust side's threads are attractive, and why the cost is the data race problem above.

## 2.4.1.4 Try it yourself

1. In the fork experiment, why do the parent and the child print the same `id`, and what would you have to do to make the parent see the child's `99`?
2. Predict what happens to the parent's `data` if the child is started with `multiprocessing.Process(target=...)` instead of `os.fork()`, and the child appends `99`.
3. Two Rust threads print locals at `0x7dab4f7fed4f` and `0x7dab4f5fdd4f`. Subtract them and compare with the default stack size. What would you expect for a third thread?
4. Your Python service computes a SHA-256 hash of every incoming batch (a CPU-bound job that releases the GIL, according to the glossary, for hashing). Would you expect threads to help there, and what experiment would settle it?

**Solutions.**

1. They print the same `id` because `fork` duplicates the address space, so the list is at the same number in both, but each process has its own memory behind that number. The child's append went to the child's copy. For the parent to see it, the child would have to send it, for example as bytes through a pipe or socket, and the parent would have to read and rebuild the list.
2. The parent's `data` is unchanged: `multiprocessing` also uses separate processes, so the child appends to its own copy. The result is the same `[1, 2, 3]` for the parent as in the fork experiment. (I ran it: the parent printed `[1, 2, 3]`.)
3. The difference is `0x201000`, 2,101,248 bytes, close to 2 MiB. A third thread's stack would be expected about the same distance from the second, but I only measured two spawned threads, so this is a prediction and not a measurement.
4. The glossary says some extension modules release the GIL for computationally intensive tasks "such as compression or hashing", so threads can help. The experiment is the same as the page's: time the same hashing jobs sequentially and on threads on a multi-core machine, and compare the ratio.

## Closing thought

A process is a private world with its own numbering of memory, and a thread is a second line of execution inside one world. Processes give isolation at the price of copying, threads give sharing at the price of coordination, and an interpreter like CPython's can take away the parallelism you thought threads would give.

Next, what a thread is doing while it waits for a slow backend, and what that waiting costs.

## Sources

- [fork(2), Linux manual page](https://man7.org/linux/man-pages/man2/fork.2.html): that parent and child run in separate memory spaces with the same content at the time of the call, that writes by one do not affect the other, and that Linux implements `fork` with copy-on-write pages.
- [pthreads(7), Linux manual page](https://man7.org/linux/man-pages/man7/pthreads.7.html): that threads in a process share global memory (data and heap) but each has its own stack.
- [Python glossary: global interpreter lock](https://docs.python.org/3/glossary.html#term-global-interpreter-lock): the definition of the GIL, that it is released during I/O, and the Python 3.13 free-threaded build.
- [Python `threading`: GIL and performance considerations](https://docs.python.org/3/library/threading.html#gil-and-performance-considerations): the advice on multiprocessing for CPU-bound work and threads for I/O-bound work.
- [std::thread, Stack size](https://doc.rust-lang.org/std/thread/index.html): the default spawned-thread stack of 2 MiB on Tier-1 platforms.
- [The Rust Programming Language, 16.1 Using Threads](https://doc.rust-lang.org/book/ch16-01-threads.html): that Rust's standard library uses a 1:1 threading model, one operating system thread per language thread.

The Python timings used CPython 3.12.3 with `os.cpu_count()` equal to 12, timings from a single run each, and the Rust timings used `rustc` 1.99.1 with `-O`. They show proportions on one machine, not benchmarks. The ingest service and its 200-millisecond backend are a hypothetical scenario that continues from section 1.1.

Verified on: 2026-12-12
