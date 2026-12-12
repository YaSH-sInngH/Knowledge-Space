import asyncio, resource, socket, sys, threading, time
PORT = 18770
mode, n = sys.argv[1], int(sys.argv[2])
peak_alive = 0
def fetch():
    with socket.create_connection(("127.0.0.1", PORT)) as s:
        s.sendall(b"hi\n"); s.recv(16)
async def afetch():
    r, w = await asyncio.open_connection("127.0.0.1", PORT)
    w.write(b"hi\n"); await w.drain(); await r.read(16); w.close()
base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
t = time.perf_counter()
if mode == "threads":
    ts = [threading.Thread(target=fetch) for _ in range(n)]
    for x in ts:
        x.start(); peak_alive = max(peak_alive, threading.active_count())
    [x.join() for x in ts]
else:
    async def run(): await asyncio.gather(*[afetch() for _ in range(n)])
    asyncio.run(run())
el = time.perf_counter() - t
vm = [l for l in open("/proc/self/status") if l.startswith("VmPeak")][0].split()[1]
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(f"{mode:8} n={n:5}: {el:.2f}s, alive at once {peak_alive:5}, peak RSS {peak/1024:.0f} MiB (start {base/1024:.0f}), VmPeak {int(vm)/1048576:.1f} GiB")
