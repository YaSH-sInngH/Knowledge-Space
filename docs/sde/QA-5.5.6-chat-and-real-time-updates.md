<a id="topic-5-5-6"></a>
# 5.5.6 Tier 1 (first): chat / real-time updates

Alice sends “Did my import finish?” to an Acme support room. Her connection drops before the acknowledgement. She reconnects through another gateway and resends. Meanwhile the agent's reply was accepted on a different server. A persistent socket made delivery quick while it existed, but it did not tell either side what survived. We need a durable conversation before choosing its live transport.

## 5.5.6.1 Agree on what accepted means

For this service, a sent message is accepted when its tenant-scoped conversation record commits. It is not necessarily delivered to every device, displayed, or read. A client supplies an intent nonce reused when retrying that one send. The server returns a stable message identity and room sequence after acceptance.

A **conversation sequence** orders accepted messages within one room. It need not be a global order across every room, and it does not prove two independently composed messages causally depend on one another. Keeping the promise room-local makes storage partitioning and recovery easier to explain.

The minimal interfaces are send, authorized history/replay after a room cursor, and live subscribe. Typing and presence are ephemeral hints; the message body and acceptance receipt are durable business state. Losing a typing update is different from losing an accepted question.

```text
sender -> acceptance transaction -> conversation log
                    |                    |
               acknowledgement       fanout event
                                         |
                            live gateways -> devices
reconnect -----------------> authorized history suffix
```

## 5.5.6.2 Let the log survive gateway replacement

A stateless API or WebSocket gateway can disappear without erasing accepted messages if the log lives behind it. A per-room owner or a transactional database row can serialize sequence allocation. The primitive `MAX(seq)+1` is unsafe under independent concurrent reads unless a suitable lock or transaction protocol actually serializes the decision.

Our SQLite example uses `BEGIN IMMEDIATE` to serialize local writers and declares both `(tenant, room, seq)` and `(tenant, room, user, nonce)` unique. The latter makes Alice's repeated send return sequence 1 rather than create a second greeting. A changed body under `n1` is an intent conflict.

The partial branch is:

```python
if prior:
    if prior[1] != body:
        raise ValueError('client intent conflict')
    return prior[0]
```

`prior[0]` is the accepted room sequence; `prior[1]` is its immutable original body. Authorized edits should create a versioned change or tombstone event under a separate operation identity, not mutate the retry meaning of the original send silently.

Publish live fanout through retained intent or a recoverable change stream. If acceptance commits and event delivery fails, reconnect history still finds the message. The live path may have duplicates or gaps; client reconciliation and the log remain the source of accepted conversation state.

## 5.5.6.3 Choose transport from the direction of interaction

WebSocket provides bidirectional framed communication and is a natural candidate for frequent client messages plus server updates. SSE provides a server-to-client event stream while ordinary HTTP can carry sends. Polling can be adequate for infrequent status updates. [5.3.12](QA-5.3.12-polling-sse-and-websocket.md#topic-5-3-12) develops those protocol distinctions and framing.

None of these transports inherently implements durable history or exactly-once display. A reconnect cursor is meaningful only within its conversation and retention generation. If the server no longer has the required interval, return a defined snapshot/history fallback instead of pretending an incomplete suffix is complete.

Replay authorizes current membership, not just possession of an old cursor or a once-valid socket. A long-lived subscription needs an explicit revocation policy too. Checking membership at handshake and never again can let a removed member keep receiving private messages indefinitely. Define the ordering of a membership removal relative to new deliveries and test that boundary.

## 5.5.6.4 Execute acceptance and reconnect without hiding persistence

The complete Python 3.13 file uses a temporary SQLite log. It deliberately implements no socket protocol; it isolates the acceptance and authorized replay decisions that a transport adapter must preserve.

Runnable file: [conversation_log.py](code/5.5.6/conversation_log.py). From `docs/sde`, run `python code/5.5.6/conversation_log.py`. The complete file is reproduced below.

```python file=conversation_log.py
"""Durable conversation ordering/replay; no network transport implementation."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE members(tenant TEXT NOT NULL,room TEXT NOT NULL,user TEXT NOT NULL,PRIMARY KEY(tenant,room,user));
        INSERT INTO members VALUES ('Acme','support','alice');
        CREATE TABLE messages(tenant TEXT NOT NULL,room TEXT NOT NULL,seq INTEGER NOT NULL,user TEXT NOT NULL,nonce TEXT NOT NULL,body TEXT,
          PRIMARY KEY(tenant,room,seq),UNIQUE(tenant,room,user,nonce));
        ''')


def authorize(db, tenant, room, user):
    if db.execute('SELECT 1 FROM members WHERE tenant=? AND room=? AND user=?',
                  (tenant, room, user)).fetchone() is None:
        raise PermissionError('current room membership required')


def send(path, tenant, room, user, nonce, body):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            authorize(db, tenant, room, user)
            prior = db.execute('SELECT seq,body FROM messages WHERE tenant=? AND room=? AND user=? AND nonce=?',
                               (tenant, room, user, nonce)).fetchone()
            if prior:
                if prior[1] != body:
                    raise ValueError('client intent conflict')
                return prior[0]
            seq = db.execute('SELECT coalesce(max(seq),0)+1 FROM messages WHERE tenant=? AND room=?',
                             (tenant, room)).fetchone()[0]
            db.execute('INSERT INTO messages VALUES (?,?,?,?,?,?)', (tenant, room, seq, user, nonce, body))
            return seq


def replay(path, tenant, room, user, after):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN')
            authorize(db, tenant, room, user)
            return db.execute('SELECT seq,body FROM messages WHERE tenant=? AND room=? AND seq>? '
                              'ORDER BY seq', (tenant, room, after)).fetchall()


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'chat.db'; setup(path)
        assert send(path, 'Acme', 'support', 'alice', 'n1', 'hello') == 1
        assert send(path, 'Acme', 'support', 'alice', 'n1', 'hello') == 1
        assert send(path, 'Acme', 'support', 'alice', 'n2', 'status?') == 2
        assert replay(path, 'Acme', 'support', 'alice', 1) == [(2, 'status?')]
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute('DELETE FROM members')
        try:
            replay(path, 'Acme', 'support', 'alice', 0)
        except PermissionError:
            pass
        else:
            raise AssertionError('revoked member replayed history')
    print('durable send identity, room sequence, reconnect suffix, and revocation passed')


if __name__ == '__main__':
    main()
```


The executed trace stores “hello” once under `n1`, stores “status?” under sequence 2, and replays only `(2, status?)` after cursor 1. Removing membership prevents even historical replay. The explicit read transaction gives the local membership lookup and history query one SQLite snapshot; it does not establish instantaneous revocation across already-open network streams.

Execution used CPython 3.13.11 and SQLite 3.45.1. Browser reconnection, concurrent distributed room owners, transport parsing, and multi-device delivery were not tested. Message sizes, input schemas, and a bounded history page belong in an API adapter; the small fixture's history is intentionally finite.

## 5.5.6.5 Size fanout rather than only incoming messages

Assume 10,000 connected users, each producing one message per minute. That is roughly 167 accepted messages per second. If each message reaches 20 devices on average, outbound delivery is roughly 3,333 device messages per second before acknowledgements, reconnect replay, and protocol overhead. A large room with thousands of recipients can dominate even when incoming traffic is modest.

This motivates partitioning by room and separating durable acceptance from gateway fanout. A hot room may need batched or hierarchical distribution; adding storage shards does not by itself split one room's serialization constraint. For consumer groups, make sure independent gateways receive the intended fanout rather than accidentally competing for messages meant for all relevant recipients.

Bound each connection's pending bytes. A slow client must not grow an unbounded memory queue. Disconnect with a resumable cursor or apply a documented dropping policy only to expendable hints. If an agent is streaming an answer, decide whether its partial output is retained and resumable or whether the eventual complete answer is the recovery unit.

Presence commonly uses short-lived heartbeats because it tolerates approximation; it should not decide authorization or prove human attention. Read receipts require their own device/user semantics. Logging private message bodies in routine gateway diagnostics can create an unintended second transcript store.

## 5.5.6.6 Try the cursor from another room

Both Acme support and Beta support have sequence 2. Can a client deduplicate every received event using only that integer?

No. Scope identity by tenant and conversation, and by generation if retention/reset permits sequence reuse. A cursor is an address within a history, not a global credential or message name.

For another exercise, publish the fanout event before the acceptance transaction commits. A recipient can see a message that later rolls back. Use committed acceptance plus recoverable publication, and let the acknowledgement name that durable point rather than a successful socket write.

A live connection delivers the present; a durable conversation explains what the present must contain after the connection disappears. Good chat design lets those two paths agree without making either one pretend to provide the other's guarantees.

## Sources

- [WebSocket Protocol, RFC 6455](https://www.rfc-editor.org/rfc/rfc6455.html) — Bidirectional handshake/framing semantics; December 2011.
- [HTML Standard: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html) — EventSource reconnection and cursor fields; living standard consulted on the verification date.
- [Python 3.13 sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — Transactions and database calls used in the executed durable-log fixture.

Verified on: 2026-12-15
