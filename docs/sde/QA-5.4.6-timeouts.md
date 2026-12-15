<a id="topic-5-4-6"></a>
# 5.4.6 Timeouts

A Guide question has a two-second response budget. It waits one second for a pooled connection, one second to connect, and another second for its first response bytes. Every individual two-second timeout is satisfied, but the caller's two-second promise has already failed. Then the caller gives up while the provider continues generating an answer. We need to define both what the clock measures and what its expiry actually stops.

## 5.4.6.1 Name the wait before assigning its duration

A **timeout** bounds a specified wait or phase. A **deadline** identifies when the caller's overall useful interval ends. A connection-pool timeout limits waiting to borrow a connection; a connect timeout limits establishing one; a write timeout concerns sending data; a read timeout may limit inactivity while awaiting the next chunk rather than total body duration.

These definitions belong to the client implementation. HTTPX explicitly documents separate pool, connect, read, and write timeout categories. Its read timeout is a wait for a data chunk, so a stream sending one small chunk often enough can remain active for much longer than the configured read interval. Do not treat `timeout=2` as a universal total-request deadline across libraries.

```text
queue -> pool wait -> connect -> write -> read chunks
|-------------------------------------------------|
               one caller deadline
```

The phase limits constrain parts of this path. The overall deadline must include the relevant queueing, retries, processing, and response work. A timeout that begins only after an unbounded queue wait cannot protect an end-to-end latency promise.

## 5.4.6.2 Carry the remaining budget forward

Choose one monotonic clock for local elapsed time. A monotonic clock does not move backward due to ordinary wall-clock adjustment. Let d be the local deadline and t the current time; the remaining budget is `max(0, d-t)`. Each new stage receives at most that amount, optionally reduced by a margin for cleanup and returning the response.

Suppose the two-second budget loses 0.4 seconds to local admission and 0.3 to retrieval. Only 1.3 seconds remain for provider work and returning the answer. Resetting a two-second provider timeout hides the earlier spending. [5.4.5](QA-5.4.5-retries-with-backoff-and-jitter.md#topic-5-4-5) applies the same arithmetic across retries and required backoff.

A process-local monotonic deadline cannot simply be transmitted as a globally meaningful timestamp to another host. Define a protocol for remaining duration or a trusted wall-clock deadline with skew handling, bound untrusted incoming budgets, and account for transit and queue time. Each hop must know what its number means. The fixture below stays within one event loop and makes no cross-host clock claim.

Choose timeout values from the workload's observed latency distribution, tolerated false timeouts, and user requirements. **p99 latency** is a value at or below which roughly 99% of observations fall in the measured population; it does not mean every caller finishes within that value. A provider's healthy warm distribution may omit cold connections, name lookup, handshake work, or regional distance. Test the actual path instead of copying one percentile into every phase.

## 5.4.6.3 Observe cancellation in the Python task that receives it

An asyncio **task** schedules a coroutine, a function that can suspend at `await`. Cancellation requests that it stop by raising `CancelledError` at a cancellation opportunity. It is cooperative: blocking synchronous code or code that swallows cancellation can delay completion or behave incorrectly.

In Python 3.13, `asyncio.timeout_at(deadline)` supplies a context around cooperative work. The partial use is:

```python
async with asyncio.timeout_at(deadline):
    await asyncio.sleep(0)
    await local_wait(released)
```

The first await represents an earlier stage. The second waits indefinitely on an event. When the deadline expires, cancellation reaches `local_wait`; its `finally` clause sets `released`, modeling resource cleanup. Outside the context, the caller catches `TimeoutError`. A `finally` block should release local resources, not quietly report the unfinished operation as successful.

This is a waiting bound implemented through cancellation, not a hard real-time preemption guarantee. Cleanup can take time. Thread-pool operations and external systems need separate cancellation and completion semantics; cancelling the waiting Python task cannot rewind their already accepted effects.

## 5.4.6.4 Demonstrate an effect after the caller gives up

We also start an independent task as an explicit stand-in for remote execution. `asyncio.shield(remote)` prevents cancellation of the caller's await from cancelling that task. We use shielding only to make the independence visible, not as a recommendation to shield every provider call.

A gate holds the effect until after the caller times out. At timeout, no effect has occurred and the independent task remains pending. Releasing the gate afterward commits the modeled effect. The caller's timeout has therefore established only that its wait ended; it has not established nonexecution.

Runnable file: [deadline_and_effect.py](code/5.4.6/deadline_and_effect.py). From `docs/sde`, run `python code/5.4.6/deadline_and_effect.py`. The complete file is reproduced below.

```python file=deadline_and_effect.py
"""Actual asyncio cancellation; independent task models external execution."""
import asyncio


async def local_wait(released):
    try:
        await asyncio.Event().wait()
    finally:
        released.set()


async def independent_effect(started, permitted, effects):
    started.set()
    await permitted.wait()
    effects.append('committed')
    return 'answer'


async def main():
    loop = asyncio.get_running_loop()
    released = asyncio.Event()
    deadline = loop.time() + 0.02
    try:
        async with asyncio.timeout_at(deadline):
            await asyncio.sleep(0)  # an earlier cooperative stage
            await local_wait(released)
    except TimeoutError:
        pass
    else:
        raise AssertionError('unbounded wait unexpectedly completed')
    assert released.is_set()

    started, permitted = asyncio.Event(), asyncio.Event()
    effects = []
    remote = asyncio.create_task(independent_effect(started, permitted, effects))
    try:
        await started.wait()
        try:
            async with asyncio.timeout(0.02):
                await asyncio.shield(remote)
        except TimeoutError:
            pass
        else:
            raise AssertionError('caller did not time out')
        assert not remote.done() and effects == []
        permitted.set()
        assert await remote == 'answer'
        assert effects == ['committed']
    finally:
        if not remote.done():
            remote.cancel()
        await asyncio.gather(remote, return_exceptions=True)
    print('local cancellation cleanup and effect after caller timeout passed')


if __name__ == '__main__':
    asyncio.run(main())
```


This file was executed with CPython 3.13.11. It uses actual event-loop timeout and cancellation behavior and asserts local cleanup plus eventual independent effect. The 20-millisecond intervals make the test quick; no exact wall-time performance bound is asserted. The effect is an in-memory task model, not a model-provider request, and the `finally` block reaps that task so the demonstration does not leak background work.

A deployed application must separately test its HTTP client's cancellation, proxy deadlines, database statement and lock waits, provider operation status, and cleanup. A local asyncio test cannot establish that a remote charge or generation stops. Retained request identity and reconciliation address the ambiguous outcome from [5.4.4](QA-5.4.4-closing-the-gap-between-job-success-and-acknowledgement.md#topic-5-4-4).

## 5.4.6.5 Give streams more than one notion of liveness

Guide can time out waiting for the first model token, during a long pause between tokens, or after a maximum overall generation duration. These conditions answer different questions. A heartbeat can keep an idle connection alive without making useful answer progress, so do not let heartbeats defeat an intended progress or total budget.

Resource admission also needs bounds. A request occupying a concurrency slot while waiting for a connection can exhaust the model-call pool even before useful work begins. Decide which resources are held in each phase and release them reliably on cancellation. A timeout that reduces user waiting but leaves unbounded background work can move overload out of sight rather than contain it.

## 5.4.6.6 Try diagnosing the apparently working timeout

An upstream sends one byte every second for ten minutes. The client has a two-second read-inactivity timeout. Must it stop after two seconds total?

No. Under that documented inactivity interpretation, data keeps resetting the per-chunk wait. Add a separate total deadline or useful-progress policy when the product requires it.

For a second exercise, retry a timed-out provider call with a fresh identity. The first operation may still complete, as the gated task demonstrated. Reuse the supported logical identity or reconcile the first operation; timeout is evidence about waiting, not a safe proof that no effect occurred.

A timeout tells the caller when to stop waiting under a particular rule. A reliable system also knows what is still running afterward, which resources were released, and how to discover an outcome that may arrive too late.

## Sources

- [Python 3.13 asyncio tasks](https://docs.python.org/3.13/library/asyncio-task.html#timeouts) — Timeout contexts, task cancellation, and shielding semantics used in the executed example.
- [HTTPX timeout documentation](https://www.python-httpx.org/advanced/timeouts/) — Pool/connect/read/write categories and read inactivity semantics; no HTTPX version-specific fixture or network test claimed.
- [AWS: Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) — Timeout selection, resource holding, and ambiguity of external side effects.

Verified on: 2026-12-15
