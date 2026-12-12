import selectors, socket, threading, time

def run(label, wait):
    a, b = socket.socketpair()
    threading.Timer(0.5, lambda: b.send(b"ready")).start()
    w0, c0 = time.perf_counter(), time.process_time()
    data = wait(a)
    w1, c1 = time.perf_counter(), time.process_time()
    print(f"{label:24} got {data!r}: wall {w1-w0:.2f}s, cpu {c1-c0:.3f}s")

def blocking(a):
    return a.recv(16)                    # the thread sleeps inside the kernel

def busy_poll(a):
    a.setblocking(False)
    n = 0
    while True:
        try: return a.recv(16)
        except BlockingIOError: n += 1   # nothing yet: ask again at once

def selector(a):
    a.setblocking(False)
    sel = selectors.DefaultSelector()
    sel.register(a, selectors.EVENT_READ)
    sel.select()                          # sleep until the kernel says "readable"
    return a.recv(16)

a, b = socket.socketpair(); a.setblocking(False)
try: a.recv(16)
except BlockingIOError as e: print("non-blocking recv on an empty socket:", repr(e))
print("default selector:", selectors.DefaultSelector.__name__)
run("blocking recv", blocking)
run("non-blocking busy loop", busy_poll)
run("non-blocking + selector", selector)
