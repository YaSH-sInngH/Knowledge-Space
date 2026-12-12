import json, subprocess, sys, os
proc = subprocess.Popen(["rust-analyzer"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd="comp")
def send(obj):
    body = json.dumps(obj).encode()
    proc.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body); proc.stdin.flush()
def read():
    n = 0
    while True:
        line = proc.stdout.readline().strip()
        if not line: break
        if line.lower().startswith(b"content-length:"): n = int(line.split(b":")[1])
    return json.loads(proc.stdout.read(n))
root = os.path.abspath("comp")
send({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"processId":None,"rootUri":"file://"+root,"capabilities":{}}})
while True:
    m = read()
    if m.get("id") == 1: break
r = m["result"]
print("serverInfo:", r["serverInfo"])
caps = r["capabilities"]
for k in ["completionProvider","definitionProvider","referencesProvider","hoverProvider","renameProvider","documentFormattingProvider","codeActionProvider"]:
    print(f"{k:28}", "yes" if caps.get(k) else "no")
print("number of capability entries:", len(caps))
body=b'{"jsonrpc":"2.0","method":"exit"}'
send({"jsonrpc":"2.0","id":2,"method":"shutdown"});
proc.terminate()
