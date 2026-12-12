# 2.4.2 Blocking I/O and the Cost of Waiting

Ten batches, each forwarded to a backend that answers after 200 milliseconds, took two seconds in the ingest service's single worker. Adding threads, as [section 2.4.1](QA-2.4.1-processes-and-threads.md) showed, does not speed up Python code that computes. But this work does not compute. It sends a request and waits. So the question for this page is what a program is doing while it waits, because the answer decides whether more threads can help, how many are worth having, and what they cost.

The programs below talk over real local TCP connections to a small server that sleeps 200 milliseconds before replying; the sleep is a stand-in for a slow backend. The server is an `asyncio` program, so it can hold many connections at once, and the clients are the programs being measured. Python outputs came from CPython 3.12.3 on one 12-core x86-64 Linux machine.

## 2.4.2.1 One request, written as a blocking call

Start with the client for a single request, built in pieces. The first piece opens a connection to the backend. `socket.create_connection` takes an address and a port and returns a **socket**, the object through which a program sends and receives bytes over the network. The second piece sends a request line and the third reads the reply:

```python
def fetch():
    with socket.create_connection(("127.0.0.1", PORT)) as s:
        s.sendall(b"hi\n")
        return s.recv(16)
```

The `with` statement closes the socket when the block ends. `sendall` hands the bytes to the operating system. `s.recv(16)` asks for up to 16 bytes of the reply, and here is the property this page is about: **`recv` blocks.** It does not return until at least one byte has arrived (or the connection closes or fails). If the backend takes 200 milliseconds, the call takes 200 milliseconds, and the line after it does not run until it is finished. Calls that behave this way are **blocking calls**, and the I/O they perform is **blocking I/O**.

Ten of these in a row is the two-second worker:

```text
10 requests, one after another: 2.01s
```

The number is almost exactly `10 × 0.2`. Nothing in the program is slow, the loop is not heavy, and the processor is not busy. The program is simply doing ten waits in sequence.

## 2.4.2.2 What a blocked thread is doing

It is worth confirming that the thread is not working. The distinction is between **wall time**, the time that passes on a clock on the wall, and **CPU time**, the time the processor spends running this program's code. A call that waits has a large wall time and a small CPU time. I measured a blocking `recv` on a socket where the other end sends after half a second:

```text
blocking recv            got b'ready': wall 0.50s, cpu 0.000s
```

Half a second passed and the program used essentially no processor time. While a thread is blocked in `recv`, the operating system takes it off the processor and marks it as waiting for data on that socket. The kernel runs other threads and other programs on the core in the meantime, and puts the thread back when the data arrives. A blocked thread consumes no computation, but it is not free: it still exists, with a stack and an entry in the kernel's tables.

That changes what "more workers" can mean. The processor was idle for almost all of those two seconds, so there is plenty of processor available. What the single worker lacks is a second thread of execution to issue the next request while the first one waits. Threads are cheap ways to get that. The timeline for four requests makes the difference visible:

```text
 one thread, four requests (0.8s)
   |req1 wait ..|req2 wait ..|req3 wait ..|req4 wait ..|
   0           0.2          0.4          0.6          0.8

 four threads, four requests (0.2s)
   t1 |req1 wait ..|
   t2 |req2 wait ..|
   t3 |req3 wait ..|
   t4 |req4 wait ..|
   0           0.2
```

The four waits overlap. Each still takes 0.2 seconds, but they happen at the same time, so the total drops to one wait's length.

## 2.4.2.3 Measuring the overlap

I started one thread per request with Python's `threading.Thread`, and then joined them all (`join` waits for a thread to finish). I also tried fixed-size pools of threads working through the same ten requests, using `ThreadPoolExecutor`:

```text
10 requests, pool of  1: 2.01s
10 requests, pool of  4: 0.61s
10 requests, pool of 10: 0.20s
```

Each row follows from the arithmetic of the timeline. A pool of 4 handles the ten requests in three rounds, 4 then 4 then 2, and three rounds of 0.2 seconds is 0.6, which the measurement confirmed with 0.61 seconds. A pool of 10 does them all at once for 0.2 seconds. These results can look like a contradiction of section 2.4.1, where four Python threads made no progress on computation. They are not: the glossary says the GIL "is always released when doing I/O", so a thread waiting in `recv` does not hold the lock, and the other threads proceed.

## 2.4.2.4 How far can this go?

Ten threads is small. The service might hold thousands of connections at once, each waiting on a slow backend. My first attempt at measuring this was flawed, and the flaw is worth knowing about. I started one thread per request against the 200-millisecond server and ran 1,000, 5,000 and 10,000 of them. Those threads finished and exited while later ones were still starting, so far fewer than 10,000 were ever alive together. A reviewer reproducing the run counted a peak of about 1,800 threads alive at once for the 10,000-request case. The numbers described a rolling population, not ten thousand simultaneous waits.

The corrected experiment makes the waits long enough that every thread is still alive when the last one starts. The server now waits 4 seconds before replying, and the client records the largest thread count it saw (`threading.active_count()` after each start). "Peak RSS" is the **resident set**, the physical memory the process held at its highest point. "VmPeak" is its peak **virtual** size, the address space it reserved, which can be far larger than what is in use:

| Threads (requests) | Alive at once | Time | Peak RSS | VmPeak |
|---:|---:|---:|---:|---:|
| 1,000 | 1,001 | 4.22 s | 39 MiB | 13.8 GiB |
| 5,000 | 5,001 | 5.58 s | 119 MiB | 45.1 GiB |
| 10,000 | 8,724 | 9.39 s | 195 MiB | 74.3 GiB |

(At 10,000 some early threads had already finished before the last one started, so 8,724 is the peak that the client observed, and the real peak may be a little higher.) The process started at about 20 MiB resident. The ideal time for these runs is the 4-second wait itself, since every request waits at the same time. Up to 1,000 threads the ideal was met (4.22 s). At 5,000 it took 5.6 s and at 10,000 it took 9.4 s, so starting and scheduling that many threads added more than the wait. A separate test that started and joined 10,000 threads doing nothing took 0.69 seconds, so thread creation alone does not explain all of that, and I did not measure what accounts for the rest.

Memory shows a different picture from the first attempt. Resident memory grew from 39 to 195 MiB, about 18 KiB more per thread than the idle baseline at 10,000, which is modest. Virtual size grew to 74 GiB, because each thread reserves address space for a stack; I did not separate that reservation from other per-thread reservations the C library may make, and the 1,000-thread figure of 13.8 GiB is already well above 1,000 times 8 MiB. Whatever the split, a service that holds ten thousand waiting threads reserves tens of gigabytes of address space and a couple of hundred megabytes of real memory, which is workable on this machine and would be a real constraint on a small container.

There are also hard ceilings. The Linux `getrlimit` manual describes `RLIMIT_NPROC` as a limit on the number of existing processes or, on Linux, threads for a user, and says that once it is reached, `fork` fails. On this machine the shell reports that limit, through `ulimit -u`, as 54,036. A service that gives every connection its own thread cannot hold more connections than the number of threads its operating system will give it, however idle those threads are.

## 2.4.2.5 What we have and what is missing

We have a working answer for the ingest service: run each batch's forwarding on its own thread, or in a pool, and the waits overlap. That is a respectable design and plenty of real services use it. What we paid for it is worth listing, because it motivates the next page. Each waiting connection occupies a whole operating system thread, with its stack and its kernel entry, to do nothing but wait. The threads share memory, so any data they update together needs the coordination that section 2.4.1 flagged. The number of threads has a ceiling set outside our program.

Notice also what the thread is waiting *for*. It is waiting for the kernel to say "bytes arrived on this socket." One thread could in principle ask the kernel about thousands of sockets at once and only wake when one is ready. Whether the operating system lets you do that, and what the code looks like when you do, is the next page.

## 2.4.2.6 Try it yourself

1. A backend takes 0.35 seconds per request. How long do 12 requests take with a thread pool of 5? Compute it from the timeline, then say what it would be with a pool of 12.
2. A blocking `recv` waits 0.5 seconds. What are its wall time and CPU time, and why is the second one close to zero?
3. In the corrected experiment the 10,000-thread run took 9.39 seconds although every request waits only 4. Name two costs that could account for the difference, and say which one the page measured.
4. Python threads helped here but did not help with the `burn` computation in section 2.4.1. What is the one difference between the two workloads that explains it?

**Solutions.**

1. Twelve requests with five workers take three rounds (5, 5 and 2 requests), so `3 × 0.35 = 1.05` seconds. With a pool of 12, all requests wait at the same time: 0.35 seconds. The same arithmetic matched the measured pool of 4: 3 rounds × 0.2 = 0.6, and the program printed 0.61.
2. Wall time is about 0.50 seconds and CPU time about 0.000 seconds, which is what the experiment printed. The operating system takes a blocked thread off the processor until the data arrives, so it uses no processor time while it waits.
3. Starting threads costs time: 0.69 seconds for 10,000 do-nothing threads, which the page measured. Opening 10,000 connections and the operating system's scheduling of that many threads could account for more, but the page did not measure them, so 0.69 seconds is the only cost it isolated.
4. The `burn` threads spend their time running Python bytecode, which only one thread can do at a time under the GIL. The request threads spend their time blocked in I/O, which releases the GIL, so the other threads can proceed.

## Closing thought

Waiting is not work. A blocked thread uses no processor, so a program that waits on many things can overlap the waits, and a thread per wait is a simple way to do it. The price is paid in threads, in kernel limits and in shared-memory care, which is the price the next approach tries to avoid.

Next, how one thread can wait on many connections without blocking.

## Sources

- [Python glossary: global interpreter lock](https://docs.python.org/3/glossary.html#term-global-interpreter-lock): that the GIL is always released when doing I/O.
- [Python `threading`](https://docs.python.org/3/library/threading.html): `Thread`, `join`, and the guidance that threads suit I/O-bound tasks.
- [Python `concurrent.futures`: ThreadPoolExecutor](https://docs.python.org/3/library/concurrent.futures.html#threadpoolexecutor): the thread pool used in the timing table.
- [Python `socket`](https://docs.python.org/3/library/socket.html): `create_connection`, `sendall` and `recv`.
- [getrlimit(2), Linux manual page](https://man7.org/linux/man-pages/man2/getrlimit.2.html): `RLIMIT_NPROC` as the limit on processes, and on Linux threads, for a user, and that `fork` fails when it is reached.

All timings are single runs on one 12-core x86-64 Linux machine with CPython 3.12.3. The "backend" is a local `asyncio` server that sleeps 200 ms, and the client and server share the machine, so the numbers show proportions and not network behavior. `ulimit -u` printed 54036 on this machine. The ingest service and its slow backend are a hypothetical scenario that continues from section 2.4.1.

Verified on: 2026-12-12
