# 2.4.3 Non-Blocking I/O and Readiness

[Section 2.4.2](QA-2.4.2-blocking-io-and-the-cost-of-waiting.md) ended with a service that gives every waiting connection its own thread, and with an observation: each of those threads exists only to be told "bytes arrived." That suggests a different shape. If the operating system can say when a socket has data, perhaps one thread could hold thousands of sockets and handle each when it becomes ready, so that nothing waits except the one place that waits for anything.

This is the idea behind non-blocking I/O, and it is what `asyncio` in Python and `async` code in Rust are built on. This page builds the idea from its smallest piece, a call that refuses to wait, and then assembles it into a loop that serves several connections from one thread. The Python output below came from CPython 3.12.3 and the Rust output from `rustc` 1.99.1 (edition 2024), on a 12-core x86-64 Linux machine.

## 2.4.3.1 A call that refuses to wait

The first piece is simply a socket that does not block. In section 2.4.2 a call to `recv` on an empty socket did not return until data arrived. A socket can be switched into **non-blocking mode** with `setblocking(False)`, and the same call then behaves differently. I asked a non-blocking socket, with nothing sent to it, for data:

```python
a, b = socket.socketpair()
a.setblocking(False)
a.recv(16)
```

```text
BlockingIOError(11, 'Resource temporarily unavailable')
```

`socket.socketpair()` makes two connected sockets inside the same process, which is convenient for a test with no network. The call returned at once, with an exception. The error code 11 on Linux is "try again later". It is not a failure of the socket; it is the operating system saying "no bytes yet, and I am not going to make you wait." Rust's standard library reports the same condition, by an error kind named `WouldBlock`, after `set_nonblocking(true)`:

```text
WouldBlock: Resource temporarily unavailable (os error 11)
```

That is the whole mechanism of a non-blocking read: the call returns immediately, either with data or with a "not ready" answer. What is left is the question of what to do on "not ready".

## 2.4.3.2 The first attempt: ask again

The obvious answer is to ask again, in a loop. I measured that, side by side with the blocking call from last time, for a socket where the other end sends after half a second:

```python
def busy_poll(a):
    a.setblocking(False)
    while True:
        try:
            return a.recv(16)
        except BlockingIOError:
            pass                 # nothing yet: ask again at once
```

```text
blocking recv            got b'ready': wall 0.50s, cpu 0.000s
non-blocking busy loop   got b'ready': wall 0.50s, cpu 0.500s
```

Both took half a second of wall time, and they differ in the second figure. The loop kept the processor busy for the whole half second, because it spent the wait asking a question whose answer was "no" millions of times. This is called **busy polling**, and it is worse than blocking: a blocked thread uses no processor, and a busy-polling thread uses a full core. Switching the socket to non-blocking mode is only half of the idea. The other half is a way to wait that does not burn the processor.

## 2.4.3.3 The second piece: ask the kernel to wake us

The operating system already knows when a socket has data, since it is the one receiving the bytes. What a program needs is a way to hand the kernel a list of sockets and say: "put me to sleep, and wake me when any of these is ready." That interface is called **I/O multiplexing**, or readiness notification. On Linux the mechanism is `epoll`. The `epoll(7)` manual page describes it as performing a task similar to `poll`, "monitoring multiple file descriptors to see if I/O is possible on any of them", and says it "scales well to large numbers of watched file descriptors". A file descriptor is the number the operating system uses to name an open file or socket.

Python wraps this in the `selectors` module, whose `DefaultSelector` is documented as "using the most efficient implementation available on the current platform". On this machine it printed `EpollSelector`. The pattern is three steps: create a selector, register each socket with the event you care about (`EVENT_READ` means "tell me when there is data to read"), and call `select()`, which sleeps until something is ready and returns the ready sockets. Using it on a single socket reproduces the half-second wait without the cost:

```text
non-blocking + selector  got b'ready': wall 0.50s, cpu 0.000s
```

Same wall time as the blocking call and the same cpu time, 0.000 seconds. The thread slept inside `select()`, and the kernel woke it. The difference from blocking `recv` shows up only when there is more than one socket.

## 2.4.3.4 One thread, three connections

Here is the payoff. I made three socket pairs and had a timer send a reply on each at a different delay: 0.3 seconds for the first socket, 0.1 for the second and 0.2 for the third. One thread registers all three with a selector and loops:

The setup first. `socket.socketpair()` makes each connected pair, `threading.Timer` sends the reply after a delay from a separate thread (it plays the part of a slow backend), and `start` records when the clock began so that each event can print its elapsed time:

```python
pairs = [socket.socketpair() for _ in range(3)]
delays = [0.3, 0.1, 0.2]
start = time.perf_counter()
for (a, b), d in zip(pairs, delays):
    threading.Timer(d, lambda b=b, d=d: b.send(f"reply after {d}s".encode())).start()
```

Then the single thread that waits for all three:

```python
sel = selectors.DefaultSelector()
for i, (a, b) in enumerate(pairs):
    a.setblocking(False)
    sel.register(a, selectors.EVENT_READ, data=i)   # data=i: a label

remaining = len(pairs)
while remaining:
    for key, _ in sel.select():            # sleeps until something is ready
        sock = key.fileobj
        print(f"{time.perf_counter()-start:.2f}s socket {key.data} ready: {sock.recv(32)!r}")
        sel.unregister(sock)
        remaining -= 1
```

The `data=i` argument attaches a label to each registration, and `select()` returns each ready socket together with its label, so the loop knows which connection woke it. `remaining` counts how many replies are still outstanding, so the loop ends when all have arrived. The output:

```text
0.10s socket 1 ready: b'reply after 0.1s'
0.20s socket 2 ready: b'reply after 0.2s'
0.30s socket 0 ready: b'reply after 0.3s'
cpu used by the waiting thread: 0.001s
```

Trace what happened. At the start no socket has data, so `select()` puts the thread to sleep. At 0.10 seconds the second socket's reply arrives, the kernel wakes the thread, `select()` returns that socket, the thread reads it, prints, and unregisters it, and the loop sleeps again. Then 0.20 for the third socket, then 0.30 for the first. The replies were handled in the order they arrived, not the order the sockets were created, and the thread spent only one millisecond of processor time in the whole 0.3-second run. One thread served three connections that were all waiting at once, with no threads per connection.

This loop has a name: an **event loop**. It waits for events, runs the code that goes with each one, and goes back to waiting. Python's `asyncio` is an event loop of this kind with a layer on top that lets you write the "code that goes with each event" as a function that appears to pause: `await` marks a point where a function gives control back to the loop until the thing it is waiting for is ready. Rust's `async` and `await` work on the same plan, with runtimes such as Tokio providing the loop; Chapters 47 to 54 develop it.

## 2.4.3.5 What it buys, measured honestly

With the thread-per-request results from section 2.4.2 in hand, it is fair to ask whether this is faster. I ran the same corrected experiment with `asyncio` as the client, one thread handling every request, against the same server that waits 4 seconds before replying, so that all the waits overlap:

| Requests | Threads: time / peak RSS / VmPeak | `asyncio`: time / peak RSS / VmPeak |
|---:|---|---|
| 1,000 | 4.22 s / 39 MiB / 13.8 GiB | 4.24 s / 27 MiB / 0.0 GiB |
| 5,000 | 5.58 s / 119 MiB / 45.1 GiB | 5.39 s / 58 MiB / 0.1 GiB |
| 10,000 | 9.39 s / 195 MiB / 74.3 GiB | 7.59 s / 95 MiB / 0.1 GiB |

At 1,000 requests the two are equal in time, and `asyncio` uses less memory. At 5,000 the times are close. At 10,000 the single-threaded loop was faster, 7.6 seconds against 9.4, and used about half the resident memory and a thousandth of the virtual size. These are single runs on one machine with a local server, so the exact figures will move, but the direction is consistent across the sizes: as the number of simultaneous waits grows, the thread-per-wait design pays more in memory and in start-up work, and the event loop pays less. Neither design hit the 4-second ideal at the largest size, and in the `asyncio` case I did not investigate where the extra 3.6 seconds went.

The structural differences matter as much as the numbers. The event loop does not use one operating system thread per wait, so it is not limited by the thread ceiling (`ulimit -u` printed 54,036 here). Tasks that all run on one thread cannot cause data races on shared data, though they can still interleave at each `await` and produce logical races of their own. These are reasons to choose the model, and the table is evidence only for this setup. A different server, a slower network or a different workload could shift it. The Rust async chapters measure their own cases.

## 2.4.3.6 The one rule an event loop imposes

The structure has one weakness that the thread model does not, and it follows directly from "one thread." If the single thread blocks, nothing else runs, and the loop cannot notice that other sockets are ready. I wrote two coroutines that each wait 0.2 seconds, one with the loop's sleep and one with a plain `time.sleep`, and ran ten of each at once:

```python
async def good(): await asyncio.sleep(0.2)
async def bad():  time.sleep(0.2)          # a blocking call
```

```text
10 x await asyncio.sleep(0.2): 0.20s
10 x time.sleep(0.2):          2.00s
```

`await asyncio.sleep` hands control back to the loop, so the ten waits overlap and finish in 0.2 seconds. `time.sleep` blocks the one thread, so the loop cannot switch, and the ten waits run one after another for 2.0 seconds: the sequential worker of section 2.4.2, reproduced inside an event loop. The same rule holds in Rust's async code: a blocking call inside an async task holds up every other task on that thread, and the later chapters on Tokio show how to move such work elsewhere.

This is the practical meaning of the two words in this section's title. **Blocking** calls wait on the thread that calls them. **Non-blocking** designs never let the thread wait except at one deliberate point, where it asks the kernel to wake it for any of many events. Mixing the two, a blocking call inside code that expects to be non-blocking, is the most common mistake.

## 2.4.3.7 Try it yourself

1. In the three-socket demo, change the delays to `[0.2, 0.2, 0.2]` and predict the order and the elapsed times printed. Does the loop handle them one at a time or at once?
2. Why does `busy_poll` use half a second of CPU where `selector` uses none, even though both are non-blocking and both wait 0.5 seconds?
3. In the `asyncio` experiment, what would the second line of the output be with 20 coroutines instead of 10, and what does that say about adding more blocking calls?
4. A Rust service handles connections with `async` and one of its handlers calls a function that reads a large file with the standard blocking `read`. What would you expect to happen to the other connections during that read, and why?

**Solutions.**

1. All three replies become ready at about 0.20 seconds, and `select()` can return several ready sockets in one call, so the inner `for` loop handles them one after another within the same wake-up, and the three lines print at about 0.20 seconds each. They are handled by one thread with no waiting between them, because all the data was already there. I ran it: all three lines printed at `0.20s`, in socket order `0, 1, 2`.
2. `busy_poll` never sleeps. It calls `recv` over and over and each call returns immediately with "not ready", so the processor runs flat out for the whole wait. The selector version asks the kernel to wake it, so the thread is asleep, not running. Non-blocking mode only changes what `recv` does, and a way to wait without running is a separate need.
3. About 4.0 seconds; I ran it with 20 coroutines and the blocking line printed `4.00s`. Each blocking `time.sleep(0.2)` holds the thread for 0.2 seconds, and nothing overlaps, so the total is `20 × 0.2`. Every blocking call added to an event loop adds its full duration to everyone's latency.
4. They stall for the duration of the read, because the handler holds the only thread that would otherwise run them. This is the same effect as the `time.sleep` coroutines, since the cause is a blocking call on a thread the loop depends on.

## Closing thought

Blocking I/O makes a thread wait, and non-blocking I/O lets the program choose where to wait: in one place, for many things, asleep and not spinning. The price of that arrangement is a rule, never block the one thread, which is the rule that the later Rust chapters on `async` spend a good deal of effort keeping you from breaking.

Next, the question that sits underneath all of this: what turns source code into the program that the operating system runs.

## Sources

- [Python `socket`: Notes on socket timeouts (non-blocking mode)](https://docs.python.org/3/library/socket.html#notes-on-socket-timeouts): `setblocking(False)` and the non-blocking behavior used here.
- [Python `selectors`](https://docs.python.org/3/library/selectors.html): `DefaultSelector` as the most efficient implementation available, `EpollSelector`, and high-level I/O multiplexing.
- [epoll(7), Linux manual page](https://man7.org/linux/man-pages/man7/epoll.7.html): the description of epoll as monitoring multiple file descriptors for I/O readiness, scaling to many watched descriptors.
- [Python `asyncio`](https://docs.python.org/3/library/asyncio.html): the event loop and `await`, whose `asyncio.sleep` and blocking-call behavior the experiment shows.
- [std::io::ErrorKind::WouldBlock](https://doc.rust-lang.org/std/io/enum.ErrorKind.html#variant.WouldBlock): the Rust error kind for an operation that would block, used in the non-blocking read demonstration.

All outputs came from single runs of CPython 3.12.3 programs, and the one Rust program (the `WouldBlock` read), on one 12-core x86-64 Linux machine. The measurement table combines the runs described in section 2.4.2 with `asyncio` runs of the same client against the same local 200-millisecond server, and the 10-request row repeats a single run for each. The ingest service is a hypothetical scenario continuing from section 2.4.2.

Verified on: 2026-12-12
