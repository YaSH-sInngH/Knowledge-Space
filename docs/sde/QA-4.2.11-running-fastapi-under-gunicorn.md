<a id="topic-4-2-11"></a>
# 4.2.11 Running FastAPI under Gunicorn

The service team runs `gunicorn fastapi_service:app` and sees a listening socket. The first request still returns 500: Gunicorn's default synchronous worker is trying to call an ASGI app as WSGI. Replacing the command gets requests working, but now startup resources, proxy identity, and shutdown need to be checked under the actual process manager rather than assumed from TestClient.

This hypothetical deployment rehearsal covers [4.2.11](README.md#topic-4-2-11). Build on [4.2.9's interface contract](QA-4.2.9-wsgi-vs-asgi.md#topic-4-2-9), [4.2.10's worker ownership](QA-4.2.10-gunicorn-uvicorn-and-pre-fork-behavior.md#topic-4-2-10), and [4.2.3's lifespans](QA-4.2.3-fastapi-lifespan-and-middleware.md#topic-4-2-3). The objective is one concrete, tested stack—not a claim that Gunicorn is required for every production ASGI deployment.

## 4.2.11.1 Select an ASGI worker explicitly

Gunicorn 23.0.0's default sync worker expects the WSGI calling convention. FastAPI supplies an ASGI callable with scope, receive, and send. A compatible worker must bridge Gunicorn's process supervision to an ASGI server that invokes that callable correctly.

The separate uvicorn-worker package provides UvicornWorker and a pure-Python UvicornH11Worker variant. For this rehearsal we subclass UvicornH11Worker so the execution choices are explicit: the asyncio event loop and h11 HTTP/1.1 parser. This avoids depending on optional acceleration libraries for the experiment. Neither name implies HTTP/2 frontend support; a reverse proxy may use another protocol on a different hop.

Older examples use uvicorn.workers.UvicornWorker inside the Uvicorn package. The deployment documentation marks that module deprecated and directs users to the separate uvicorn-worker package. Pin and test a compatible set rather than copying an old import path or assuming every new Gunicorn/Uvicorn release has identical worker integration.

```text
Gunicorn master -> forked worker -> Uvicorn server
                                      |
                                   FastAPI
                                      |
                           worker-owned lifespan client
```

The master owns supervision; the worker owns its event loop and the FastAPI lifespan running there. A listening socket alone proves none of the application initialization, request interface, or trusted-proxy settings are correct.

## 4.2.11.2 Map configuration to the component that consumes it

Gunicorn options such as worker count, preload, and manager timeouts are not identical to Uvicorn CLI options. Passing a Uvicorn-only flag directly to Gunicorn can fail parsing rather than configure the server. A worker subclass can pass verified Uvicorn configuration through CONFIG_KWARGS, while the integration also maps selected Gunicorn settings.

Our subclass retains the H11 worker's choices and adds these settings:

```python
CONFIG_KWARGS = {**UvicornH11Worker.CONFIG_KWARGS,
    'lifespan': 'on',
    'limit_concurrency': 8,
    'timeout_graceful_shutdown': 2}
```

The double-star expansion preserves the inherited loop/parser settings. Lifespan on makes startup participation explicit. limit_concurrency is this server's connection/task admission guard, not a promise that eight model operations can run safely with a given database/GPU budget. The two-second graceful server shutdown budget is a fixture setting; it is distinct from Gunicorn's three-second graceful worker budget and ten-second worker-silence timer.

These values are chosen to make a local finite rehearsal bounded, not as production sizing advice. Derive production values from the operation deadline, maximum admitted work, upstream behavior, shutdown/drain requirements, and resource budget. One process can have many active async requests, and a rollout can briefly multiply worker-owned pools/resources.

Preload remains false. The app module constructs routing/metadata cheaply; the resource is initialized in lifespan after the worker starts. Even if a future deployment preloads safe import-time metadata, it must keep process-bound clients under an appropriate post-fork owner rather than open them in the master merely to reduce startup time.

## 4.2.11.3 Check what the proxy is allowed to say

A reverse proxy can terminate TLS and forward requests to a local application server. Forwarded scheme/client fields are useful only when the immediate peer is trusted to set them correctly and untrusted clients cannot bypass that boundary. Blind trust can let a caller spoof secure scheme or source identity.

The direct-loopback fixture trusts no forwarded peer: forwarded_allow_ips is an empty string. A request carrying invented X-Forwarded-Proto and X-Forwarded-For must therefore still appear as local HTTP from 127.0.0.1. A real proxy deployment should configure its actual trusted peer path and verify how headers are overwritten/forwarded there; do not turn the fixture's empty trust list into a claim that an HTTPS proxy needs no configuration.

A wildcard trust policy is not a substitute for network isolation. Host validation, authentication, tenant authorization, TLS policy, upload limits, and rate/resource admission remain separate responsibilities. The diagnostic /info route exposes process details only for this local test and should not be copied into a public service as an unrestricted introspection endpoint.

## 4.2.11.4 Build an app with observable startup and shutdown

The lifespan creates a simulated client with the current worker PID and a random token. It records open and close events in a temporary per-worker file. Separate tokens prove separate worker initialization; the files let the harness verify cleanup after the manager exits. These are fixture resource markers, not an actual provider SDK or a durable business audit log.

The client is created before lifespan yields and closed in finally. A requested startup failure raises before yield but still executes cleanup. The stream emits Guide, pauses for a finite illustrative interval, then emits complete. That pause creates a bounded response to exercise shutdown behavior; it is not a latency benchmark.

Save these three files together. Use Linux, CPython 3.13.11, `fastapi==0.121.0 starlette==0.49.3 pydantic==2.12.4 gunicorn==23.0.0 uvicorn==0.38.0 uvicorn-worker==0.4.0`. Install those tested versions in a virtual environment. The example is direct loopback HTTP/1.1; production certificate, proxy, and model-service setup are deliberately outside this fixture.

```python file=fastapi_service.py
import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import secrets
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse


@asynccontextmanager
async def lifespan(app):
    directory = Path(os.environ['SDE_LESSON_AUDIT_DIR'])
    pid = os.getpid()
    path = directory/(str(pid)+'.jsonl')
    def record(event):
        with path.open('a') as stream:
            stream.write(json.dumps({'event':event,'pid':pid})+'\n')
    app.state.client = {'pid':pid,'token':secrets.token_hex(8),'closed':False}
    record('open')
    try:
        if os.environ.get('SDE_LESSON_FAIL_STARTUP')=='1':
            raise RuntimeError('fixture startup refused')
        yield
    finally:
        app.state.client['closed'] = True
        record('close')


app = FastAPI(lifespan=lifespan)


@app.get('/info')
async def info(request:Request):
    value = request.app.state.client
    return {'pid':value['pid'],'token':value['token'],'closed':value['closed'],
        'scheme':request.url.scheme,'client':request.client.host}


@app.get('/stream')
async def stream():
    async def chunks():
        yield b'Guide\n'
        await asyncio.sleep(0.3)  # Holds a finite response for the shutdown check.
        yield b'complete\n'
    return StreamingResponse(chunks(),media_type='text/plain')
```
```python file=lesson_worker.py
from uvicorn_worker import UvicornH11Worker


class LessonWorker(UvicornH11Worker):
    CONFIG_KWARGS = {**UvicornH11Worker.CONFIG_KWARGS,
        'lifespan':'on','limit_concurrency':8,'timeout_graceful_shutdown':2}
```
```python file=gunicorn_lesson.py
bind = '127.0.0.1:8000'
worker_class = 'lesson_worker.LessonWorker'
workers = 2
preload_app = False
timeout = 10
graceful_timeout = 3
keepalive = 2
forwarded_allow_ips = ''  # Direct-loopback fixture trusts no forwarded identity.
```

For an optional manual run from that directory, create an audit directory and supply its path to the process. Stop the server normally when finished; these commands are a local fixture invocation, not a production deployment manifest.

```bash
mkdir -p lesson-audit
SDE_LESSON_AUDIT_DIR="$PWD/lesson-audit" python -m gunicorn -c gunicorn_lesson.py fastapi_service:app
```

The main example below uses a temporary audit directory and an allocated inherited socket instead, avoiding conflicts with port 8000. It manages its own process group and applies bounded shutdown/forced-cleanup fallbacks to only the processes it starts.

## 4.2.11.5 Rehearse success and the wrong configurations

Save `deployment_lab.py` beside the three files and run `python deployment_lab.py`. It uses the standard library to contact a real Gunicorn-managed loopback server. Its first probe waits until two different worker PIDs have served requests, then checks both initialized clients are open and distinct.

The next request injects forwarding fields and verifies they are ignored under this direct-peer policy. For the shutdown path, the client reads Guide from a response, sends SIGTERM to the master, and receives the remaining complete body. Both worker audit files must then contain open followed by close, and the manager must exit normally. This verifies that one finite response completed across a termination request in this rehearsal, not that every possible in-flight request survives any rollout.

Finally two negative configurations are essential controls. Overriding the worker class to sync must reproduce HTTP 500 and a FastAPI callable-signature error without any successful lifespan initialization. Enabling the startup-failure flag under the correct worker must cause a failed boot and clean any resource it opened. A success-only curl command would not distinguish these ownership and interface mistakes reliably.

```python file=deployment_lab.py
from contextlib import contextmanager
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


@contextmanager
def managed(directory,extra=(),fail=False):
    listener = socket.socket()
    listener.bind(('127.0.0.1',0)); listener.listen(128)
    port,fd = listener.getsockname()[1],listener.fileno()
    log = tempfile.TemporaryFile(mode='w+t')
    env = dict(os.environ,SDE_LESSON_AUDIT_DIR=str(directory),SDE_LESSON_FAIL_STARTUP='1' if fail else '0')
    command = [sys.executable,'-m','gunicorn','-c','gunicorn_lesson.py','fastapi_service:app','--bind',f'fd://{fd}',*extra]
    process = subprocess.Popen(command,cwd=Path(__file__).parent,env=env,pass_fds=(fd,),start_new_session=True,stdout=log,stderr=subprocess.STDOUT)
    listener.close()
    try:
        yield process,port,log
    finally:
        if process.poll() is None:
            os.killpg(process.pid,signal.SIGTERM)
            try:
                process.wait(timeout=6)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL); process.wait(timeout=3)
        log.close()


def get(port,path='/info',headers=None):
    connection = http.client.HTTPConnection('127.0.0.1',port,timeout=2)
    try:
        connection.request('GET',path,headers=headers or {})
        response = connection.getresponse()
        return response.status,response.read()
    finally:
        connection.close()


def probe(process,port,predicate):
    deadline = time.monotonic()+12
    while time.monotonic()<deadline:
        assert process.poll() is None,'manager exited before readiness'
        try:
            result = get(port)
        except (OSError,http.client.HTTPException):
            time.sleep(0.02); continue
        if predicate(result):
            return result
        time.sleep(0.01)
    raise AssertionError('readiness observation deadline')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        with managed(directory) as (process,port,log):
            workers = {}
            def collect(result):
                status,body = result
                assert status==200
                value = json.loads(body)
                workers[value['pid']] = value
                return len(workers)==2
            probe(process,port,collect)
            assert all(not v['closed'] for v in workers.values())
            assert len({v['token'] for v in workers.values()})==2
            status,body = get(port,headers={'X-Forwarded-Proto':'https','X-Forwarded-For':'198.51.100.7'})
            value = json.loads(body)
            assert status==200 and value['scheme']=='http' and value['client']=='127.0.0.1'
            connection = http.client.HTTPConnection('127.0.0.1',port,timeout=4)
            try:
                connection.request('GET','/stream')
                response = connection.getresponse()
                assert response.status==200 and response.read(6)==b'Guide\n'
                process.send_signal(signal.SIGTERM)
                assert response.read()==b'complete\n'
            finally:
                connection.close()
            assert process.wait(timeout=6)==0
        assert len(list(directory.glob('*.jsonl')))==2
        for path in directory.glob('*.jsonl'):
            assert [json.loads(line)['event'] for line in path.read_text().splitlines()]==['open','close']
    with tempfile.TemporaryDirectory() as temporary:
        with managed(Path(temporary),extra=('--worker-class','sync','--workers','1')) as (process,port,log):
            status,_ = probe(process,port,lambda result:result[0]==500)
            assert status==500 and not list(Path(temporary).glob('*.jsonl'))
            log.seek(0)
            assert 'FastAPI.__call__' in log.read()
    with tempfile.TemporaryDirectory() as temporary:
        with managed(Path(temporary),fail=True) as (process,port,log):
            assert process.wait(timeout=12)!=0
            log.seek(0)
            assert 'fixture startup refused' in log.read()
            records = list(Path(temporary).glob('*.jsonl'))
            assert records
            for path in records:
                assert [json.loads(line)['event'] for line in path.read_text().splitlines()]==['open','close']
    print('ASGI worker + two per-worker lifespans; spoofed forwarding ignored; finite stream finished through TERM; clean shutdown; sync mismatch 500; failed startup refused')
```

All checks above were executed successfully. The positive configuration served through two worker-owned lifespans, ignored spoofed forwarding fields, finished the finite stream through the termination request, and recorded orderly cleanup. The wrong worker reproduced 500; the failing startup exited unsuccessfully and closed its simulated resource. No forced worker death, real provider request, shared database pool, proxy, TLS, or production-load rollout was tested.

## 4.2.11.6 Try a stream longer than the drain budget

Suppose a response can run for several minutes but the deployment gives it two seconds to drain. Does increasing Gunicorn's worker-silence timeout solve that mismatch? **Explanation:** it changes a different timer. Define whether long responses must finish, resume through durable state, or terminate under the application protocol. Align application cancellation, server drain, manager grace, and orchestrator termination budgets; verify the actual path rather than stretching unrelated timers.

For an independent variation, replace the simulated client with a reusable async provider client. **Solution reasoning:** construct it in each worker's lifespan, close it during that lifespan's exit, and bound per-request provider work separately. Verify startup failure after one acquisition, normal shutdown, request cancellation, and the provider's actual retry/accounting behavior. A per-worker token and orderly local close do not establish that an external generation stopped or was billed only once.

A correct launch command establishes the application interface, not the entire deployment contract. The service becomes reviewable when startup, ownership, trust, and shutdown have observable failure cases alongside the successful response.

## Sources

- [uvicorn-worker 0.4.0: README](https://raw.githubusercontent.com/Kludex/uvicorn-worker/0.4.0/README.md) and [Worker implementation](https://raw.githubusercontent.com/Kludex/uvicorn-worker/0.4.0/uvicorn_worker/_workers.py) — separate worker classes, Gunicorn configuration mapping, CONFIG_KWARGS, and startup behavior in the exercised integration.
- [Uvicorn: Deployment](https://uvicorn.dev/deployment/) — process-manager integration, legacy worker-module deprecation, configuration differences, and proxy trust considerations; current generic examples are interpreted alongside pinned code.
- [Uvicorn 0.38.0: Configuration](https://raw.githubusercontent.com/Kludex/uvicorn/0.38.0/uvicorn/config.py), [Proxy headers](https://raw.githubusercontent.com/Kludex/uvicorn/0.38.0/uvicorn/middleware/proxy_headers.py), and [Server](https://raw.githubusercontent.com/Kludex/uvicorn/0.38.0/uvicorn/server.py) — pinned admission/lifespan options, trusted-peer header handling, and graceful shutdown behavior.
- [Gunicorn 23.0.0: Configuration](https://raw.githubusercontent.com/benoitc/gunicorn/23.0.0/gunicorn/config.py) — worker selection, preload, timeout/grace, binding, and forwarded-peer options used by the fixture.

Verified on: 2026-12-13
