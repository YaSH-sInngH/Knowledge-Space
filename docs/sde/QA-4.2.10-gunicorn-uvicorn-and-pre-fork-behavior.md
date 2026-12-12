<a id="topic-4-2-10"></a>
# 4.2.10 Gunicorn, Uvicorn, and pre-fork behavior

A model client opens while the application module imports. With one worker, everything appears healthy. With several, requests disagree about an in-memory job counter and an inherited connection starts behaving unpredictably. An engineer enables preload to “share the application,” but has not identified which state is copied, which operating-system resource is inherited, or when a client should open.

This hypothetical service develops [4.2.10](README.md#topic-4-2-10). Use [4.2.9's application interfaces](QA-4.2.9-wsgi-vs-asgi.md#topic-4-2-9), [4.2.3's resource owners](QA-4.2.3-fastapi-lifespan-and-middleware.md#topic-4-2-3), and [3.10.5's connection budgets](QA-3.10.5-connection-budgets-across-api-and-worker-replicas.md#topic-3-10-5). We will observe real process boundaries rather than infer them from the number of server sockets.

## 4.2.10.1 Separate supervising from serving

Gunicorn is a server/process manager built around a pre-fork worker model on its supported Unix environment. A master manages workers; workers handle application requests. The worker class determines the application/execution interface. Gunicorn 23.0.0's default sync worker hosts WSGI and handles one request at a time per worker. That statement does not describe every Gunicorn worker class.

Uvicorn supplies an ASGI server. It can run one process or use its own worker manager. The tested Uvicorn 0.38.0 manager uses Python multiprocessing spawn rather than Gunicorn's pre-fork startup. Uvicorn can also run inside a compatible Gunicorn worker, in which case Gunicorn manages the process boundary. “We use Uvicorn” alone does not identify who creates/supervises the workers.

An async worker can interleave suitable waiting requests in one event loop, but blocking code still prevents that loop from progressing. A synchronous worker's one-active-request model instead makes long operations occupy that worker. Threads, async tasks, database sessions, and remote provider requests are separate capacity dimensions. Process count is not an end-to-end concurrency budget.

## 4.2.10.2 Follow import through fork and spawn

Fork creates a child process from the parent's process state. Ordinary Python objects initially reflect the parent's state in the child, but later independent mutations are not a shared Python dictionary. Operating systems can use copy-on-write for memory pages, sharing physical pages until a write requires separation. That optimization does not turn object mutation into interprocess communication.

Gunicorn without application preload forks a worker and loads the application there. With preload enabled, the master imports the application before workers fork. We instrument import time with a process ID and a random token:

```text
Gunicorn, no preload:
master -> fork worker A -> import: token A
       -> fork worker B -> import: token B

Gunicorn, preload:
master -> import: token M -> fork A, copy token M
                         -> fork B, copy token M
```

A token that matches in both children means the import-created value was copied. It does not mean later global-counter increments are coordinated. When a worker is replaced, its volatile counter starts over in our fixture. Durable accepted jobs and idempotency records therefore belong in an authoritative shared store, not a module-level counter.

Spawn starts a fresh interpreter with the state needed to launch its target instead of exposing the same inherited application-object snapshot. In the tested standalone Uvicorn setup, each worker imports the application and runs its own lifespan startup. The import PID and startup PID both match that worker. Use an import string and a main guard for supported multiprocess/programmatic entry points; do not assume passing an already constructed app object has identical worker/reload behavior.

## 4.2.10.3 Treat inherited resources differently from copied values

A copied integer is one thing. An open database socket is another: inherited file descriptors can refer to the same underlying operating-system communication resource. Separate Python wrapper objects do not magically create separate server-side sessions. Locks, threads, event loops, pools, and native runtimes can also have assumptions that make pre-fork initialization unsafe.

Keep ordinary module imports cheap and avoid opening process-bound clients merely as an import side effect. Initialize such resources after the worker starts, using an application lifespan or a documented server/library hook. Where a library supports a specific fork reinitialization policy, follow that policy rather than guessing that a copied object is safe. Python also cautions about forking multithreaded processes; an import that silently starts a thread can matter even when the application code shows no explicit thread creation.

Preload can improve some startup/memory behaviors for safely loaded data, but the benefit depends on what remains shareable and what gets written. Do not promise that a large model becomes one shared model merely because all workers inherited the same Python reference. Native/GPU runtime process rules require their own verified setup. The experiment below uses harmless tokens and counters; it neither opens an unsafe shared database socket nor measures model/GPU memory.

Each worker-owned pool also contributes to the server-wide budget. As an illustrative calculation, four workers with up to eight connections each permit up to 32 connections per replica; three replicas permit up to 96 before other workers, administration, and rolling-deployment overlap. These are capacity arithmetic, not measured connection counts from this process experiment. Reconcile that bound with the database budget before increasing workers.

## 4.2.10.4 Distinguish deadlines from supervision timers

Gunicorn's timeout concerns a worker that is silent to its manager. Its effect depends on worker behavior; it is not a universal application request deadline. An async worker can remain alive and report while an individual upstream operation waits too long. Conversely, a blocked synchronous worker can be killed, leaving a caller uncertain about committed work.

Graceful shutdown has another timer: how long workers may finish before forced termination under the selected configuration. Keep-alive concerns idle reused connections, not how long a model may generate. A socket backlog concerns pending connection handling, not a durable business job queue. Raising all timers merely allows more time to wait; it does not add capacity or clarify which owner should cancel work.

Define an application deadline, bounded provider/database timeouts, and deployment drain policy intentionally. A killed worker is not a rollback manager for external effects. [4.1.2](QA-4.1.2-http-idempotency.md#topic-4-1-2) still governs uncertain acceptance when a response is lost during restart.

## 4.2.10.5 Execute import, serving, and replacement observations

Use Linux, CPython 3.13.11, Gunicorn 23.0.0, and Uvicorn 0.38.0. Install `gunicorn==23.0.0 uvicorn==0.38.0` in a virtual environment. Save the three files below together and run `python process_lab.py`. These are exercised versions, not recommendations about the newest or appropriate production patch release.

The WSGI app records its import PID/token and an in-memory counter. The ASGI app additionally records the PID at lifespan startup. Returning those fields is diagnostic fixture behavior, not a proposed public endpoint for exposing deployment details.

```python file=wsgi_fork_app.py
import json
import os
import secrets

IMPORT_PID = os.getpid()
TOKEN = secrets.token_hex(8)
count = 0


def application(environ,start_response):
    global count
    count += 1
    body = json.dumps({'pid':os.getpid(),'parent':os.getppid(),'import_pid':IMPORT_PID,'token':TOKEN,'count':count}).encode()
    start_response('200 OK',[('Content-Type','application/json'),('Content-Length',str(len(body)))])
    return [body]
```
```python file=uvicorn_process_app.py
import json
import os
import secrets

IMPORT_PID = os.getpid()
TOKEN = secrets.token_hex(8)
count = 0
startup_pid = None


async def app(scope,receive,send):
    global count,startup_pid
    if scope['type']=='lifespan':
        while True:
            message = await receive()
            if message['type']=='lifespan.startup':
                startup_pid = os.getpid()
                await send({'type':'lifespan.startup.complete'})
            elif message['type']=='lifespan.shutdown':
                await send({'type':'lifespan.shutdown.complete'})
                return
    else:
        assert scope['type']=='http'
        count += 1
        body = json.dumps({'pid':os.getpid(),'parent':os.getppid(),'import_pid':IMPORT_PID,'startup_pid':startup_pid,'token':TOKEN,'count':count}).encode()
        await send({'type':'http.response.start','status':200,'headers':[(b'content-type',b'application/json'),(b'content-length',str(len(body)).encode())]})
        await send({'type':'http.response.body','body':body})
```

The harness binds a loopback socket before starting each manager and passes that already-owned file descriptor to the child. This avoids finding a free port and then leaving a gap before the server binds it. pass_fds preserves only the requested descriptor for that launch; start_new_session gives this fixture's process tree its own process group for cleanup.

It probes until requests have actually reached two different worker PIDs. It does not assume round-robin distribution or equal request counts. After collecting observations, it sends SIGTERM to one known worker, leaves the master alive, and waits for a new worker PID to serve a request. SIGTERM is an operating-system termination request; the tested managers replace the terminated worker. Finally the harness terminates only its own process group, with a bounded forced-cleanup fallback.

```python file=process_lab.py
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time


def request(port):
    connection = http.client.HTTPConnection('127.0.0.1',port,timeout=1)
    try:
        connection.request('GET','/',headers={'Connection':'close'})
        response = connection.getresponse()
        assert response.status==200
        return json.loads(response.read())
    finally:
        connection.close()


def run_case(kind,preload=False):
    with tempfile.TemporaryFile(mode='w+t') as log:
        listener = socket.socket()
        listener.bind(('127.0.0.1',0)); listener.listen(128)
        port = listener.getsockname()[1]
        fd = listener.fileno()
        if kind=='gunicorn':
            command = [sys.executable,'-m','gunicorn','wsgi_fork_app:application','--workers','2',
                '--bind',f'fd://{fd}','--timeout','10','--graceful-timeout','3']
            if preload:
                command.append('--preload')
        else:
            command = [sys.executable,'-m','uvicorn','uvicorn_process_app:app','--workers','2','--fd',str(fd),'--log-level','warning']
        process = subprocess.Popen(command,cwd=Path(__file__).parent,pass_fds=(fd,),start_new_session=True,stdout=log,stderr=subprocess.STDOUT)
        listener.close()
        def probe(predicate,seconds=12):
            deadline = time.monotonic()+seconds
            while time.monotonic()<deadline:
                if process.poll() is not None:
                    log.seek(0); raise AssertionError(log.read()[-3000:])
                try:
                    value = request(port)
                except (OSError,http.client.HTTPException):
                    time.sleep(0.02); continue
                if predicate(value):
                    return value
                time.sleep(0.01)
            log.seek(0); raise AssertionError('observation deadline: '+log.read()[-2000:])
        try:
            workers = {}
            def collect(value):
                workers[value['pid']] = value
                return len(workers)==2
            probe(collect)
            values = list(workers.values())
            assert all(v['parent']==process.pid for v in values)
            if kind=='gunicorn' and preload:
                assert all(v['import_pid']==process.pid for v in values)
                assert len({v['token'] for v in values})==1
            else:
                assert all(v['import_pid']==v['pid'] for v in values)
                assert len({v['token'] for v in values})==2
            if kind=='uvicorn':
                assert all(v['startup_pid']==v['pid'] for v in values)
            old = set(workers)
            os.kill(next(iter(old)),signal.SIGTERM)
            replacement = probe(lambda value:value['pid'] not in old)
            assert replacement['count']==1
            assert process.poll() is None
            print(kind,'preload='+str(preload),'worker/import PIDs:',[(v['pid'],v['import_pid']) for v in values],
                'same token:',len({v['token'] for v in values})==1,'replacement:',replacement['pid'],'counter reset:',replacement['count'])
        finally:
            if process.poll() is None:
                os.killpg(process.pid,signal.SIGTERM)
                try:
                    process.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL); process.wait(timeout=3)


if __name__ == '__main__':
    run_case('gunicorn')
    run_case('gunicorn',preload=True)
    run_case('uvicorn')
```

The executed Gunicorn no-preload run observed import PID equal to each worker PID and different tokens. With preload, both workers reported the master as import PID and the same token. Standalone Uvicorn reported per-worker imports, distinct tokens, and per-worker lifespan startup. All three configurations replaced the selected worker while the manager remained running, and the replacement's first observed counter was one. Printed PID numbers are run-specific and carry no cross-run identity.

This verifies local process startup/replacement and volatile-state behavior. It does not establish zero request loss, restart latency guarantees, forced-crash recovery, model memory sharing, or safe fork behavior of a real database/provider client.

## 4.2.10.6 Try sharing the wrong thing

Two preloaded workers report the same import token. A proposal stores accepted job IDs in a module-level dictionary and concludes both workers will see later inserts. What is missing? **Explanation:** the token was copied before fork. The dictionary's later mutations occur in separate process state. Use a shared authoritative store and test requests reaching both workers; identical initial values do not prove shared writes.

For an independent variation, replace a worker after it records a new in-memory request but before the client receives its response. **Solution reasoning:** define a durable operation identity before injecting that interruption, then distinguish application acceptance from transport delivery. A restarted counter cannot tell the client whether the old process already committed an external operation. Add the appropriate shared-store and replay assertions rather than treating worker replacement alone as a successful recovery test.

A process manager can replace execution capacity; it cannot reconstruct unrecorded business memory. Decide what is copied, what is safely owned after startup, and what must survive elsewhere before tuning worker counts.

## Sources

- [Gunicorn 23.0.0: Design](https://raw.githubusercontent.com/benoitc/gunicorn/23.0.0/docs/source/design.rst) — pre-fork master/worker model, default sync behavior, and worker-class distinctions.
- [Gunicorn 23.0.0: Configuration definitions](https://raw.githubusercontent.com/benoitc/gunicorn/23.0.0/gunicorn/config.py) — preload, inherited-descriptor binding, worker timeout, and graceful-timeout behavior in the exercised release.
- [Uvicorn 0.38.0: Subprocess implementation](https://raw.githubusercontent.com/Kludex/uvicorn/0.38.0/uvicorn/_subprocess.py) and [Uvicorn: Deployment](https://uvicorn.dev/deployment/) — explicit spawn context, worker startup/socket handling, manager behavior, and import-string requirements. Pinned code and local execution take precedence over version-dependent general examples.
- [Python 3.13: os](https://docs.python.org/3.13/library/os.html) — process IDs, fork, signals, and multithreaded-fork qualifications used in the process reasoning.

Verified on: 2026-12-13
