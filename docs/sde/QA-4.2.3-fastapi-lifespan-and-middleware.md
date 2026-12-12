<a id="topic-4-2-3"></a>
# 4.2.3 FastAPI lifespan and middleware

Guide's generation stream fails on its first chunk: the handler returned successfully, but the database session it handed to the iterator has already closed. Another deployment leaks a model client because startup opened it and then failed while loading an index. Both bugs come from an owner ending before—or never cleaning up after—the work it owns.

This hypothetical service develops [4.2.3](README.md#topic-4-2-3). Use [4.2.1](QA-4.2.1-fastapi-dependency-injection.md#topic-4-2-1) for request dependencies and [2.5.5](QA-2.5.5-sync-and-async-client-lifecycles.md#topic-2-5-5) for paired resource cleanup. We will distinguish application startup/shutdown, request lifetime, handler execution, and response streaming rather than call all four “the request.”

## 4.2.3.1 Give a shared client one application owner

An application lifespan is the framework's managed startup/shutdown interval. A reusable async HTTP client or connection pool belongs to that interval when it is safely shareable across concurrent requests in the same process/event loop. A database transaction or tenant-scoped repository usually has a shorter owner. Putting a mutable request session on app.state would make the variable accessible, not make concurrent sharing correct.

The asynccontextmanager decorator turns an async generator into a context manager. Before yield, initialize resources and publish readiness; after yield, release them. FastAPI's lifespan parameter installs that owner. app.state supplies a namespace for objects owned by this application instance; it is not a distributed store across worker processes.

Start with one shared client, then add an index. If the index fails before yield, ordinary code placed only after yield would not necessarily clean the client. AsyncExitStack records each successfully entered context and exits them in reverse order even when later acquisition fails:

```python
async with AsyncExitStack() as stack:
    app.state.client = await stack.enter_async_context(owned('client'))
    await stack.enter_async_context(owned('index', fail))
    yield
```

`enter_async_context` awaits the manager's entry and registers its exit. The first resource must remain live while the second may depend on it, so shutdown closes index before client. Each resource manager is also responsible for its own partial acquisition. Our owned helper surrounds its simulated acquisition failure with finally, making even that incomplete resource's cleanup observable.

Readiness means the application has completed the initialization needed to accept its intended workload. It does not prove every future dependency call succeeds. Startup failures must reach the server's lifespan failure path; suppressing them and serving with an absent required client turns an initialization incident into intermittent request failures. Avoid doing network/model initialization merely by importing a module, especially before a worker process is created.

## 4.2.3.2 Keep a response iterator inside the right owner

A path-operation function can return a StreamingResponse before its iterator produces the body. Function return is therefore not the end of every resource use. The dependency may need to survive while the iterator reads a database cursor or a remote stream.

For FastAPI 0.121.0, a yield dependency with ordinary request scope stays alive through response handling. `scope='function'` ends it before the response is sent, after the path-operation function has finished. The same stream code can observe different resource state under those two scopes:

```text
request scope:
open -> handler returns -> headers -> body -> close

function scope:
open -> handler returns -> close -> headers -> body
```

Our stream yields the word open or closed according to the resource's state at iteration. The function-scoped route is a deliberate lifetime mismatch: it shows closed rather than attempting unsafe real database access. The appropriate repair is to choose an owner that spans iteration, materialize the needed data before closing, or acquire a dedicated streaming resource inside the iterator with explicit cleanup. Holding a session for a long model response also consumes capacity, so “keep everything open” is not a universal solution.

Once response headers have been sent, an error cannot simply replace the exchange with a new HTTP status and JSON error body. Define streaming completion/error events where the application protocol needs them and ensure resource cleanup on the framework's actual termination paths. This fixture tests successful iteration and startup failure, not production disconnect behavior; [2.3.7](QA-2.3.7-sse-websocket-polling-and-http.md#topic-2-3-7) develops transport interruption separately.

## 4.2.3.3 Observe the response at the boundary you mean

Middleware wraps an application operation to apply cross-cutting behavior such as tracing, timing, or response fields. With several wrappers, the outer wrapper runs first on entry and sees the inner result on return. Reordering authentication, error translation, CORS, or logging can change what each wrapper observes and which error responses receive its fields.

For precise streaming observations, our wrapper operates at ASGI, the Asynchronous Server Gateway Interface. ASGI is the server-to-application protocol, not the browser's HTTP wire format. The application receives a scope describing the connection/request, a receive callable for incoming events, and a send callable for outgoing events. [4.2.9](README.md#topic-4-2-9) will compare that interface with WSGI; only this small event vocabulary is needed here.

The trace wrapper passes non-HTTP scopes through unchanged so lifespan still reaches FastAPI. For HTTP, it intercepts `http.response.start`, which carries status/headers, and `http.response.body`, which carries body bytes and a completion flag. A response can emit several body events. Our fixture records the one nonempty body event, not socket packet boundaries.

The header-injection step copies the message and adds one field before forwarding it:

```python
message = {**message, 'headers': [
    *message.get('headers', []), (b'x-lab', b'trace')
]}
await send(message)
```

The double star copies mapping entries and the list expansion retains prior fields. ASGI's raw header pairs use bytes. The added value is a fixed fixture marker; a real request identifier needs bounded generation/validation and safe logging. Request-specific state should live in the current call, not mutable attributes shared by concurrent invocations of a middleware instance.

This distinction also repairs a common timing mistake. Returning a response object from a convenience middleware's call-next function need not mean the body has finished streaming. Time to response start, full-body duration, dependency cleanup, and application return answer different operational questions. Instrument the intended event rather than label every measured interval “request latency.”

## 4.2.3.4 Execute both scopes and a failed startup

Save `lifespan_lab.py`, install `fastapi==0.121.0 starlette==0.49.3 pydantic==2.12.4 httpx==0.28.1` in a virtual environment, and run `python lifespan_lab.py`. The program was executed with CPython 3.13.11. Resource objects only remember whether they closed; no actual model, database pool, or network client is loaded. This isolates lifetime order without claiming a particular external client's thread or cancellation behavior.

TestClient is used as a context manager so startup and shutdown execute. The trace list records application events; its printed body observation is not a browser first-byte or network timing measurement. The outer Trace wrapper must delegate lifespan scopes for this setup to work.

```python file=lifespan_lab.py
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import Annotated
from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient


@dataclass
class Resource:
    closed:bool = False


def build(fail=False):
    events = []
    @asynccontextmanager
    async def owned(name,broken=False):
        value = Resource()
        events.append('open:'+name)
        try:
            if broken:
                raise RuntimeError('startup failed')
            yield value
        finally:
            value.closed = True
            events.append('close:'+name)

    @asynccontextmanager
    async def lifespan(app):
        async with AsyncExitStack() as stack:
            app.state.client = await stack.enter_async_context(owned('client'))
            await stack.enter_async_context(owned('index',fail))
            events.append('ready')
            yield
        events.append('stopped')

    app = FastAPI(lifespan=lifespan)
    async def request_resource():
        async with owned('request') as value:
            yield value

    def stream(value):
        async def chunks():
            yield b'closed' if value.closed else b'open'
        return StreamingResponse(chunks(),media_type='text/plain')

    @app.get('/request')
    async def request_route(value:Annotated[Resource,Depends(request_resource)]):
        return stream(value)

    @app.get('/function')
    async def function_route(value:Annotated[Resource,Depends(request_resource,scope='function')]):
        return stream(value)  # Deliberate lifetime mismatch for investigation.

    class Trace:
        def __init__(self,app):
            self.app = app
        async def __call__(self,scope,receive,send):
            if scope['type'] != 'http':
                return await self.app(scope,receive,send)
            events.append('enter')
            async def observed(message):
                if message['type']=='http.response.start':
                    events.append('start')
                    message = {**message,'headers':[*message.get('headers',[]),(b'x-lab',b'trace')]}
                elif message['type']=='http.response.body' and message.get('body'):
                    events.append('body')
                await send(message)
            try:
                await self.app(scope,receive,observed)
            finally:
                events.append('exit')

    return app,Trace(app),events


if __name__ == '__main__':
    app,wrapped,events = build()
    with TestClient(wrapped) as client:
        assert events==['open:client','open:index','ready']
        events.clear()
        result = client.get('/request')
        assert result.text=='open' and result.headers['X-Lab']=='trace'
        assert events==['enter','open:request','start','body','close:request','exit']
        print('request scope:',events)
        events.clear()
        assert client.get('/function').text=='closed'
        assert events==['enter','open:request','close:request','start','body','exit']
        print('function scope:',events)
        assert app.state.client.closed is False
    assert app.state.client.closed and events[-3:]==['close:index','close:client','stopped']
    _,broken,failed = build(fail=True)
    try:
        with TestClient(broken):
            raise AssertionError('failed startup admitted requests')
    except RuntimeError as error:
        assert str(error)=='startup failed'
    assert failed==['open:client','open:index','close:index','close:client']
    print('shutdown order and partial-startup cleanup verified')
```

The executed request-scoped trace was enter, open request, response start, body, close request, exit. Function scope moved close request ahead of response start and returned closed. The application client stayed open across both requests, then closed after index during shutdown. The broken startup entered client and index acquisition, closed both in reverse order, and never reached ready.

## 4.2.3.5 Try measuring the wrong end

A dashboard reports that a 30-second generated answer “completed” after two milliseconds because middleware timed only until a response object was returned. What should the measurement say? **Explanation:** it describes response preparation or header availability at that boundary, not completion of body delivery. Add separate observations for response start, final body event, and cleanup. Do not infer user-visible timing through a buffering proxy from an in-process event trace.

For a substantial variation, replace the simulated client with a real async client's context manager and make the second initialization step fail. **Solution reasoning:** retain the exit stack, confirm the first client's close path is awaited, and test readiness failure without admitting a request. Then test normal shutdown and one startup per application process. Do not hold a request's open transaction on app.state to make this test easier; the ownership question must remain the same.

An owner's lifetime must cover the last real use of what it owns. Middleware makes that use observable only when it watches the event that actually marks it.

## Sources

- [FastAPI 0.121.0: Lifespan events](https://raw.githubusercontent.com/fastapi/fastapi/0.121.0/docs/en/docs/advanced/events.md) — pinned lifespan context and startup/shutdown pattern.
- [FastAPI 0.121.0: Dependencies with yield](https://raw.githubusercontent.com/fastapi/fastapi/0.121.0/docs/en/docs/tutorial/dependencies/dependencies-with-yield.md) — request/function exit timing used by the experiment.
- [Starlette 0.49.3: Middleware](https://raw.githubusercontent.com/encode/starlette/0.49.3/docs/middleware.md) — pure ASGI wrappers, event interception, ordering, and middleware state cautions.
- [ASGI: Lifespan protocol](https://asgi.readthedocs.io/en/latest/specs/lifespan.html) — startup readiness, failure, cleanup, and event-loop ownership boundaries.

Verified on: 2026-12-13
