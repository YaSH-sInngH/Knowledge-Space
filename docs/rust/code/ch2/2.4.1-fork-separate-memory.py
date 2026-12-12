import os, threading
data = [1, 2, 3]
pid = os.fork()
if pid == 0:
    data.append(99)
    print(f"child  pid={os.getpid()} data={data} id={id(data):#x}", flush=True)
    os._exit(0)
os.waitpid(pid, 0)
print(f"parent pid={os.getpid()} data={data} id={id(data):#x}")
t = threading.Thread(target=lambda: data.append(7))
t.start(); t.join()
print(f"after a thread appended: parent data={data}")
