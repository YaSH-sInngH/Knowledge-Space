import selectors, socket, threading, time

pairs = [socket.socketpair() for _ in range(3)]
delays = [0.3, 0.1, 0.2]
start = time.perf_counter()
for (a, b), d in zip(pairs, delays):
    threading.Timer(d, lambda b=b, d=d: b.send(f"reply after {d}s".encode())).start()

sel = selectors.DefaultSelector()
for i, (a, b) in enumerate(pairs):
    a.setblocking(False)
    sel.register(a, selectors.EVENT_READ, data=i)

cpu0 = time.process_time()
remaining = len(pairs)
while remaining:
    for key, _ in sel.select():
        sock = key.fileobj
        print(f"{time.perf_counter()-start:.2f}s socket {key.data} ready: {sock.recv(32)!r}")
        sel.unregister(sock)
        remaining -= 1
print(f"cpu used by the waiting thread: {time.process_time()-cpu0:.3f}s")
