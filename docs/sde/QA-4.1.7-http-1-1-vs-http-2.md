<a id="topic-4-1-7"></a>
# 4.1.7 HTTP/1.1 vs HTTP/2

The dashboard downloads a large Guide representation while asking whether its processing job has finished. The job status is tiny, but it arrives late behind the document response. Reusing a connection saved another setup handshake; it also made unrelated application work share an ordering boundary.

This hypothetical service finishes [4.1.7](README.md#topic-4-1-7) by separating HTTP semantics from the way messages share a connection. Use [4.1.1](QA-4.1.1-http-methods-and-status-codes.md#topic-4-1-1) for methods/statuses and [4.1.6](QA-4.1.6-tcp-dns-and-tls-basics.md#topic-4-1-6) for TCP's ordered stream and TLS protocol negotiation. The executable experiment uses actual HTTP/2 frames in memory; it does not measure a production network speedup.

## 4.1.7.1 Reuse an HTTP/1.1 connection without changing its order

An ordinary HTTP/1.1 message starts with a request/status line, follows with header field lines, then uses the applicable framing rules to delimit its body. A known Content-Length can describe the body length; chunked transfer coding can delimit a body whose size is not supplied up front. Some response types have no body, and connection closure can delimit certain responses. An implementation must apply the rules to the method and status, not assume every message ends at the next socket read.

HTTP/1.1 supports persistent connections. A client can reuse one TCP connection for several exchanges rather than establish a new connection for every request. Reuse requires consuming or otherwise safely managing the preceding response's framing; abandoning an unread body and treating its remaining bytes as a new response corrupts the conversation.

A client can also pipeline requests: send several before receiving the earlier responses. The server may process eligible requests concurrently, but responses on that connection must follow request order. It cannot insert an unrelated complete status response in the middle of Guide's response body and expect the client to identify it. The ordered response queue creates application-level head-of-line blocking: a later response waits behind the earlier response's delivery.

```text
HTTP/1.1, one pipelined connection:
requests:  [Guide] [job status]
responses: [Guide body................] [job status]
```

Clients can use multiple HTTP/1.1 connections to obtain parallelism, at the cost of more connection setup/state and other limits. Therefore “HTTP/1.1 cannot do concurrent work” is false. The narrower limitation is that an ordinary single HTTP/1.1 connection does not multiplex interleaved response bodies with stream identities. Protocol upgrades and tunnels are separate cases, not a way to reinterpret arbitrary response bytes.

The same framing boundary can become a security problem if a frontend proxy and backend disagree about where a request ends. Conflicting length/transfer metadata and malformed fields need standards-compliant rejection and consistent parsing. Request smuggling means exploiting such disagreement to make different components interpret different requests. Avoid hand-rolled production parsers; our small fixed-length lab in 4.1.6 intentionally does not implement a general HTTP/1.1 frontend.

## 4.1.7.2 Give each exchange a stream identity

HTTP/2 retains HTTP methods, status semantics, and representation meaning while changing their expression on the connection. A stream is a logical bidirectional sequence of protocol frames within one connection. Frames are bounded protocol units carrying a type, length, stream identifier, and payload according to that frame's rules.

HEADERS frames carry encoded header blocks, while DATA frames carry body bytes. Some header blocks span CONTINUATION frames, with ordering restrictions; arbitrary frame interleaving is not valid inside every partially sent block. Stream zero is reserved for connection-level protocol information. Client-initiated request streams use odd-numbered identifiers, so our two requests use 1 and 3. Identifiers distinguish exchanges; they are not priorities or database job IDs.

```text
HTTP/2, one connection:
HEADERS s1 | HEADERS s3 | DATA s1 | DATA s3 END
                       | DATA s1 | DATA s1 END

s1 = Guide response; s3 = job-status response
```

The receiver routes each body fragment by stream ID. A completed status response no longer has to wait for Guide's whole body just to preserve HTTP response framing. END_STREAM marks an end of one sending direction; half-closed and closed stream states help the protocol track which messages can still arrive. A stream is not an independently established TCP connection.

HTTP/2 expresses request control data using pseudo-header fields such as `:method`, `:scheme`, `:authority`, and `:path`; responses use `:status`. Ordinary field names are lowercase on the HTTP/2 wire. This representation change does not make HTTP field names semantically case-sensitive at the application level. HTTP/1.1 connection-specific fields and chunked transfer coding do not carry over as if they were HTTP/2 framing. DATA frames delimit transmitted content, and a supplied Content-Length must still agree with the content where applicable.

HPACK is HTTP/2's header compression format. It uses defined tables/encodings, including connection-associated dynamic state, to avoid repeatedly transmitting complete field names/values. For a conceptual trace, imagine that the first header block establishes a reusable entry for `accept: application/json`; a later block can refer to an entry rather than repeat the whole field. The receiver must interpret that reference using the same table state, so silently discarding an earlier table update can break a later block. This describes the mechanism, not an asserted byte encoding or table index from our run. This is not compression of a JSON body and not TLS encryption. Compression-state consistency is another reason a proxy must handle the protocol correctly even when it is merely forwarding application information.

## 4.1.7.3 Keep independent streams inside shared resource budgets

Multiplexing does not make a receiver infinitely fast. HTTP/2 flow control limits DATA at both the stream and connection levels. A window is a byte allowance: sending applicable DATA consumes it, and a receiver grants more capacity with WINDOW_UPDATE. Header and control frames are not governed by this DATA window, so separate resource limits are still necessary.

If stream 1's available window is zero while stream 3 has five bytes and the connection has room, the sender can transmit five bytes on stream 3. If the connection's DATA allowance is zero, neither can send more DATA merely because a stream allowance remains. `local_flow_control_window` in our library reports the effective outbound allowance for a stream, accounting for the relevant shared limit.

A receiver should replenish capacity as data is processed or appropriate bounded buffering becomes available. Immediately acknowledging all network input while appending it to an unbounded Python list moves the overload into memory instead of solving it. Application backpressure must connect protocol consumption to bounded work, as developed in [2.3.6](QA-2.3.6-semaphores-queues-and-backpressure.md#topic-2-3-6).

SETTINGS can communicate an upper bound on concurrent streams accepted by a peer. This is not a global requests-per-second limit, a model-inference budget, or proof that the backend has enough database connections. One pooled connection can carry many active application requests. Count admitted work and occupied backend resources rather than treating a small socket count as evidence of low load.

TCP remains an ordered stream underneath ordinary HTTP/2. If TCP must recover missing earlier bytes, later bytes needed by several HTTP/2 streams cannot simply bypass that gap at the application. HTTP/2 removes the HTTP/1.1 ordered-response-body bottleneck; it does not eliminate TCP-level head-of-line blocking. Both streams also share connection failures, congestion conditions, and other connection state. The in-memory experiment below tests neither packet loss nor congestion.

## 4.1.7.4 Construct two peers and withhold one stream's capacity

We use hyper-h2, a Python protocol state machine. Calling `send_headers` or `send_data` changes local protocol state and queues encoded bytes. `data_to_send()` retrieves those bytes; `receive_data()` passes them through the peer's decoder and yields events. The library does not create sockets or perform TLS for us. This separation makes protocol decisions reproducible without a network scheduling assumption.

First create a client and server peer and exchange their connection prefaces and SETTINGS frames. The client advertises an initial response-stream DATA window of zero. The shared connection window still starts at the protocol's initial capacity. Next the client opens GET requests on streams 1 and 3 and ends their request directions. The server sends each response's headers, with a five-byte body length.

Attempting to send GUIDE on stream 1 must raise FlowControlError because that stream has no DATA allowance. This is a local API refusal to create an invalid outgoing frame, not an observed error response from a remote production server. Then the client grants five bytes only to stream 3:

```python
client.increment_flow_control_window(5, stream_id=3)
server.receive_data(client.data_to_send())
server.send_data(3, b'QUEUE', end_stream=True)
```

The client-side increment queues a WINDOW_UPDATE. Only after receiving its bytes does the server know it may send QUEUE. The peer receives response headers for both streams but a StreamEnded event only for 3. It can finish that exchange while stream 1 remains blocked. Granting five bytes to stream 1 then permits GUIDE and its end event.

`isinstance(event, StreamEnded)` selects completion events from the mixed event list. DataReceived carries body bytes and their stream ID. Merely receiving response headers is not completion of a five-byte body; the assertions deliberately distinguish those events. We inspect the pinned library's connection-window attribute to show shared byte accounting; that diagnostic attribute is not presented as a version-independent high-level API guarantee.

## 4.1.7.5 Execute the frame exchange

Save `h2_lab.py` and run it in a virtual environment with CPython 3.13.11. Install the tested packages with `python -m pip install h2==4.3.0 hpack==4.2.0 hyperframe==6.1.0`, then run `python h2_lab.py`. These are exercised versions, not a claim about the latest releases. Both peers are in memory, and the request's synthetic authority names no contacted service.

```python file=h2_lab.py
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, ResponseReceived, StreamEnded
from h2.exceptions import FlowControlError
from h2.settings import SettingCodes
import h2

client = H2Connection(config=H2Configuration(client_side=True,header_encoding='utf-8'))
server = H2Connection(config=H2Configuration(client_side=False,header_encoding='utf-8'))
client.initiate_connection()
server.initiate_connection()
# Client initially grants no response DATA capacity on any stream.
client.update_settings({SettingCodes.INITIAL_WINDOW_SIZE:0})
server.receive_data(client.data_to_send())
client.receive_data(server.data_to_send())
server.receive_data(client.data_to_send())

for stream,path in [(1,'/documents/guide'),(3,'/jobs')]:
    client.send_headers(stream,[(':method','GET'),(':scheme','http'),
        (':authority','api.example.test'),(':path',path)],end_stream=True)
server.receive_data(client.data_to_send())
for stream in (1,3):
    server.send_headers(stream,[(':status','200'),('content-length','5')])
assert server.local_flow_control_window(1) == 0
try:
    server.send_data(1,b'GUIDE',end_stream=True)
except FlowControlError:
    pass
else:
    raise AssertionError('DATA exceeded stream window')

client.increment_flow_control_window(5,stream_id=3)
server.receive_data(client.data_to_send())
assert server.local_flow_control_window(1) == 0
assert server.local_flow_control_window(3) == 5
initial_connection_window = server.outbound_flow_control_window
server.send_data(3,b'QUEUE',end_stream=True)
events = client.receive_data(server.data_to_send())
assert [e.stream_id for e in events if isinstance(e,ResponseReceived)] == [1,3]
assert [e.stream_id for e in events if isinstance(e,StreamEnded)] == [3]
assert [(e.stream_id,e.data) for e in events if isinstance(e,DataReceived)] == [(3,b'QUEUE')]
assert server.outbound_flow_control_window == initial_connection_window-5
print('stream 3 completed while stream 1 DATA window remained zero')

client.increment_flow_control_window(5,stream_id=1)
server.receive_data(client.data_to_send())
server.send_data(1,b'GUIDE',end_stream=True)
events = client.receive_data(server.data_to_send())
assert [e.stream_id for e in events if isinstance(e,StreamEnded)] == [1]
assert [(e.stream_id,e.data) for e in events if isinstance(e,DataReceived)] == [(1,b'GUIDE')]
assert server.outbound_flow_control_window == initial_connection_window-10
print('then stream 1 completed; shared connection DATA window:',initial_connection_window,'->',server.outbound_flow_control_window)
print('h2',h2.__version__)
```

The executed exchange completed stream 3 before stream 1, refused DATA while stream 1's window was zero, and then completed stream 1 after its update. The shared outbound DATA window decreased from 65,535 to 65,525 across the two unpadded five-byte bodies. These are measured protocol-state observations. There was no socket, TLS negotiation, proxy, network delay, or throughput measurement in this experiment.

The actual TLS lab in [4.1.6](QA-4.1.6-tcp-dns-and-tls-basics.md#topic-4-1-6) offered both h2 and http/1.1 but selected http/1.1 because that server supported only it. For HTTPS, ALPN negotiation of h2 identifies HTTP/2; do not send HTTP/2 frames merely because the client offered it. Cleartext HTTP/2 uses a deliberately supported establishment path such as prior knowledge and should not be assumed to work through ordinary browser or proxy configurations.

## 4.1.7.6 Follow cancellation and shutdown to the application

RST_STREAM terminates a stream at the protocol level. It can stop further response delivery, but does not reverse a committed credit deduction or guarantee that a model provider stopped computing. Propagate cancellation where supported and define what happens to accepted jobs when a caller disappears. HTTP version is not a cancellation transaction manager.

GOAWAY indicates connection shutdown and identifies the highest peer-initiated stream that might have been processed. Higher-numbered streams beyond the stated boundary can be treated as unprocessed on that connection under the protocol's rules; streams at or below it may have caused application actions. Clients must distinguish that evidence from an arbitrary connection drop. A lost connection without sufficient processing evidence leaves [4.1.2's retry uncertainty](QA-4.1.2-http-idempotency.md#topic-4-1-2) intact.

A reverse proxy may speak HTTP/2 to the browser and HTTP/1.1 to the application server. Multiplexing, flow control, buffering, idle limits, and negotiated protocol are then properties of each hop, not one end-to-end socket. Inspect both sides before diagnosing a delayed streamed answer. A buffering proxy can withhold application events despite successful HTTP/2 negotiation at its frontend.

| Property | HTTP/1.1 | HTTP/2 |
|---|---|---|
| Shared method/status meaning | HTTP semantics | Same semantics |
| Ordinary connection body delivery | Responses follow request order | Frames identify independent streams |
| Connection reuse | Supported | Supported with multiplexing |
| Header representation | Field lines | HPACK-encoded header blocks |
| DATA flow control | TCP plus application handling | Stream and connection windows plus TCP |
| Persistent failure concern | Framing, reuse, uncertain writes | Those semantics plus shared stream/connection state |

For an exercise, give stream 1 five bytes but leave the connection allowance at zero. Can it send GUIDE? **Explanation:** no. Both applicable allowances must permit the DATA. Raising only a stream window does not replenish the shared connection budget. A valid extension can exhaust connection capacity through another stream, then demonstrate that a connection-level WINDOW_UPDATE is required before an otherwise-permitted stream sends more.

For a second variation, put a slow model response on stream 1 and a short health response on stream 3, then claim a universal latency benefit from the experiment. **Solution reasoning:** the frame trace establishes that the short response can complete independently at the HTTP layer. To measure an actual latency effect, hold workload, body sizes, server execution, connection reuse, TLS, and proxy buffering conditions constant; record the negotiated protocol and latency distribution. Include loss and concurrency conditions if they are part of the claim. A protocol capability alone is not that benchmark.

Multiplexing removes one ordering constraint by naming each exchange independently. The resulting streams still share a transport and resource budgets, so the next engineering question is what they must wait for together.

## Sources

- [RFC 9112: HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112.html) — June 2022; framing, persistence, pipelining response order, and parsing/security boundaries.
- [RFC 9113: HTTP/2](https://www.rfc-editor.org/rfc/rfc9113.html) — June 2022; streams, frames, fields, flow control, SETTINGS, resets, GOAWAY, and protocol establishment.
- [RFC 7541: HPACK](https://www.rfc-editor.org/rfc/rfc7541.html) — May 2015; HTTP/2 header compression and shared compression-state rules.
- [hyper-h2: API](https://python-hyper.org/projects/hyper-h2/en/stable/api.html) and [hyper-h2 4.3.0 connection implementation](https://raw.githubusercontent.com/python-hyper/h2/v4.3.0/src/h2/connection.py) — public frame/event and flow-control APIs, plus the exact pinned-release implementation used for connection-window diagnostics. The stable documentation may describe a newer release; executable checks here use 4.3.0.

Verified on: 2026-12-12
