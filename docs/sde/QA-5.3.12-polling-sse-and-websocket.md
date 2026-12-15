<a id="topic-5-3-12"></a>
# 5.3.12 Polling, SSE, and WebSocket

An editor submits an Acme revision and waits for ingestion. Refreshing the page every few seconds works, but often returns the same “extracting” state. The team proposes WebSocket because it sounds more immediate. First ask what information must move in each direction and what should happen when the browser disconnects halfway through.

## 5.3.12.1 Begin with repeated questions

**Polling** sends repeated requests asking for current state. A response can include the job's latest status and version. It is easy to retry because each request stands alone. If 1,000 open pages poll every five seconds, the illustrative average is 200 requests per second, before retries or synchronized bursts. That arithmetic is a planning estimate, not a measured Guide workload.

Long polling keeps a request pending until a change or timeout, then the client sends another request. It reduces empty responses at the cost of maintaining waiting requests. Both approaches still need authorization and a defined state identity. A job ID should not let one tenant inspect another tenant's progress.

For ingestion status, losing intermediate “extracting” updates may be harmless if the client later obtains the authoritative final state. For model output, losing a chunk can corrupt the displayed answer. These are different delivery requirements even though both look like live updates.

## 5.3.12.2 Push one way when one way is enough

**Server-sent events**, abbreviated SSE, carry a sequence of textual events from server to client over an HTTP response. Browser `EventSource` parses the `text/event-stream` format and reconnects according to the standard's rules. The client can still send ordinary HTTP requests for actions; one persistent two-way channel is not required simply because the screen updates live.

```text
browser -- submit revision --> API
browser -- subscribe -------> event service
browser <--- status events -- event service
browser -- cancel job ------> API
```

An SSE event has fields such as `id` and `data`, with a blank line completing the event. UTF-8 is the specified character encoding. An event ID can support reconnecting after a previously observed event. It is a cursor supplied by the application, not proof that the server retains the corresponding history forever.

Our ingestion history is `(1, accepted), (2, extracting), (3, ready)`. A reconnect after ID 1 should return IDs 2 and 3. If the browser already rendered 2 but reconnects with an older cursor, it may receive 2 again. Keep identity-based duplicate handling rather than pretending reconnection means exactly-once display.

## 5.3.12.3 Build the replay decision before the network service

The important selection is:

```python
return [(number, state) for number, state in history
        if number > last_id]
```

`last_id` remembers the client's resume point. Comparing IDs chooses the suffix after it. This fixture accepts only cursors in its retained integer range; a real service needs a policy for expired, foreign-job, or impossible cursors. It can return a fresh snapshot plus a new resume position rather than silently skipping unavailable history.

Encoding must preserve event boundaries:

```python
return f'id: {number}\ndata: {json.dumps(state)}\n\n'.encode('utf-8')
```

`json.dumps` turns a status value into JSON text, escaping an embedded newline rather than letting it introduce a new SSE field. The two actual newline characters at the end delimit the event. This is an encoder for this restricted event shape, not a complete SSE parser.

Save the self-contained Python 3.13 reference as `event_replay.py` and run it directly.

Runnable file: [event_replay.py](code/5.3.12/event_replay.py). Run from `docs/sde` with `python code/5.3.12/event_replay.py`. The complete file is reproduced below.

```python file=event_replay.py
import json

history = [(1, 'accepted'), (2, 'extracting'), (3, 'ready')]

def replay(last_id):
    if not isinstance(last_id, int) or not 0 <= last_id <= history[-1][0]:
        raise ValueError('unknown cursor: request a fresh snapshot')
    return [(number, state) for number, state in history if number > last_id]

def frame(number, state):
    # JSON escapes newlines inside the value; event framing stays intact.
    return f'id: {number}\ndata: {json.dumps(state)}\n\n'.encode('utf-8')

seen = set()
rendered = []
def receive(events):
    for number, state in events:
        if number not in seen:
            seen.add(number)
            rendered.append(state)

receive(replay(0)[:2])
receive(replay(1))  # reconnect from an older retained cursor
assert rendered == ['accepted', 'extracting', 'ready']
assert frame(3, 'ready') == b'id: 3\ndata: "ready"\n\n'
assert frame(4, 'a\nb').count(b'\n') == 3
try:
    replay(99)
except ValueError:
    pass
else:
    raise AssertionError('unknown cursor accepted')
print('cursor replay, duplicate suppression, and SSE framing passed')
```


The executed fixture resumes from an old cursor, suppresses a duplicate ID, rejects an unknown cursor, and checks framing. It does not start a browser or HTTP stream. Production verification must separately exercise reconnects, retained history limits, authentication expiry, proxy buffering, and slow readers. [2.3.7](QA-2.3.7-sse-websocket-polling-and-http.md#topic-2-3-7) provides the earlier transport discussion.

## 5.3.12.4 Choose two-way messages for a two-way need

**WebSocket** provides a framed, bidirectional message channel after a protocol handshake. It fits an interactive session where client actions and server updates both need frequent low-overhead messages. It does not inherently retain messages, replay missed output, authorize a tenant, or cancel an external model call when the network disappears.

A collaborative editor may justify it; ingestion status alone may not. Both SSE and WebSocket keep connection resources alive. A slow browser can make outgoing buffers grow unless the server bounds pending bytes or messages. This is **backpressure**: downstream inability to consume constrains upstream production. A safe policy may disconnect a slow status subscriber and let it resume from a snapshot. For token output, decide whether to retain output for resumption, drop the connection and retain a completed result, or cancel generation when supported.

| Need | Candidate | Remaining obligation |
|---|---|---|
| Occasional latest status | Polling | Choose interval and retry budget |
| One-way incremental events | SSE | Retain cursor history or snapshot fallback |
| Frequent two-way interaction | WebSocket | Define messages, limits, resume, and auth |

A heartbeat can keep some intermediaries from treating an idle stream as abandoned, but it is not proof that the user consumed the event. Request deadlines, idle timeouts, maximum session duration, and cancellation each measure a different condition. Test the complete deployed path; a working local event generator cannot prove the reverse proxy flushes chunks promptly.

## 5.3.12.5 Try choosing what to retain

A browser disconnects after displaying “extracting” and returns ten minutes later when the job is ready. Must Guide replay every intermediate percentage update?

Not if its product contract is latest job status. An authorized snapshot reporting “ready” and its current version is sufficient. A replay contract for an append-only answer requires different retention because missing text cannot be reconstructed merely from a status label.

For a second exercise, two jobs both use event ID 3. Can one global `seen` set safely deduplicate all subscriptions? No. Scope event identity to the stream or job, just as document identity includes the tenant. The fixture models one authorized stream; widening its scope requires widening its key.

A live channel changes how updates travel, not what survives a lost connection. Choose the channel from the direction of interaction, then design identity, retention, and recovery around the information the user cannot afford to miss.

## Sources

- [HTML Standard: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html) — EventSource framing, UTF-8, reconnection, and Last-Event-ID; living standard consulted on the verification date.
- [WebSocket Protocol, RFC 6455](https://www.rfc-editor.org/rfc/rfc6455.html) — Handshake and bidirectional framed communication; December 2011.

Verified on: 2026-12-15
