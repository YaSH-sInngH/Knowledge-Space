import json, subprocess, os, time, select
proc = subprocess.Popen(["rust-analyzer"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd="comp")
def send(obj):
    body = json.dumps(obj).encode()
    proc.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body); proc.stdin.flush()
def read(timeout=30):
    r,_,_ = select.select([proc.stdout],[],[],timeout)
    if not r: return None
    n = 0
    while True:
        line = proc.stdout.readline().strip()
        if not line: break
        if line.lower().startswith(b"content-length:"): n = int(line.split(b":")[1])
    return json.loads(proc.stdout.read(n))
root = os.path.abspath("comp"); uri = "file://"+root+"/src/main.rs"
def request(i, method, params):
    send({"jsonrpc":"2.0","id":i,"method":method,"params":params})
    while True:
        m = read(60)
        if m is None: return None
        if m.get("id") == i and "method" not in m: return m
        if "method" in m and "id" in m:   # server->client request: answer with null
            send({"jsonrpc":"2.0","id":m["id"],"result":None})
request(1,"initialize",{"processId":None,"rootUri":"file://"+root,"capabilities":{}})
send({"jsonrpc":"2.0","method":"initialized","params":{}})
text = open("comp/src/main.rs").read()
send({"jsonrpc":"2.0","method":"textDocument/didOpen","params":{"textDocument":{"uri":uri,"languageId":"rust","version":1,"text":text}}})
lines = text.split("\n")
ln = next(i for i,l in enumerate(lines) if "count_hosts(&lines)" in l and "fn " not in l)
col = lines[ln].index("count_hosts")+2
for attempt in range(20):
    m = request(100+attempt,"textDocument/definition",{"textDocument":{"uri":uri},"position":{"line":ln,"character":col}})
    res = m and m.get("result")
    if res: break
    time.sleep(1.5)
print("cursor at line", ln+1, "column", col+1, "->", json.dumps(res)[:300])
h = request(500,"textDocument/hover",{"textDocument":{"uri":uri},"position":{"line":ln,"character":col}})
print("hover:", json.dumps(h["result"]["contents"])[:300] if h and h.get("result") else h)
proc.terminate()
