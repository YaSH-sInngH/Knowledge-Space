import multiprocessing as mp, threading, time, os, sys
def burn(n=15_000_000):
    x = 0
    for i in range(n): x += i & 3
    return x
def timed(label, f):
    t = time.perf_counter(); f(); print(f"{label:22} {time.perf_counter()-t:.2f}s")
def seq():
    for _ in range(4): burn()
def thr():
    ts=[threading.Thread(target=burn) for _ in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]
def prc():
    ps=[mp.Process(target=burn) for _ in range(4)]; [p.start() for p in ps]; [p.join() for p in ps]
if __name__=="__main__":
    print(sys.version.split()[0], "cores:", os.cpu_count())
    timed("1 job", burn)
    timed("4 jobs, one after", seq)
    timed("4 jobs, 4 threads", thr)
    timed("4 jobs, 4 processes", prc)
