import socket, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
PORT = 18766
srv = subprocess.Popen([sys.executable, "srv.py", str(PORT)]); time.sleep(0.5)
def fetch(_=None):
    with socket.create_connection(("127.0.0.1", PORT)) as s:
        s.sendall(b"hi\n"); return s.recv(16)
try:
    for workers in (1, 4, 10):
        t = time.perf_counter()
        with ThreadPoolExecutor(workers) as ex: list(ex.map(fetch, range(10)))
        print(f"10 requests, pool of {workers:2}: {time.perf_counter()-t:.2f}s")
    t = time.perf_counter()
    ts = [threading.Thread(target=lambda: None) for _ in range(10000)]
    [x.start() for x in ts]; [x.join() for x in ts]
    print(f"start+join 10000 do-nothing threads: {time.perf_counter()-t:.2f}s")
finally:
    srv.terminate()
