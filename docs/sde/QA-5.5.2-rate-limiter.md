<a id="topic-5-5-2"></a>
# 5.5.2 Tier 1 (first): rate limiter

Acme's batch import begins while Beta's users are asking live Guide questions. A per-tenant request limit looks fair, yet the shared model pool fills and both tenants wait. Adding a global request rate helps until model calls slow down and remain active much longer. This design must combine tenant fairness, shared capacity, and recovery without charging one policy when another refuses the request.

## 5.5.2.1 Define the resource being admitted

A rate limiter answers whether work may begin under a traffic policy. It does not automatically enforce simultaneous execution, monetary budget, or user permission. A request can satisfy one constraint and fail another. Start by naming the counted action: our limiter admits a new logical model operation, while a separate edge policy may count every incoming network attempt, including retries and abusive invalid traffic.

The **control plane** distributes policy configuration; the **data plane** makes individual admission decisions. Trusted authentication supplies tenant identity before the policy lookup. Client-chosen tenant headers cannot safely select another tenant's allowance. Policy changes need a version and rollout behavior: a capacity decrease must not accidentally mint new credit on every gateway restart.

The admission interface accepts tenant, logical operation identity, and an estimated weight. It returns admitted, an existing admission receipt, rate refusal, or capacity refusal. A completed admission replay does not authorize another model call; the caller resumes or retrieves the original logical operation.

```text
request -> identity/authorization -> atomic admission
                                     |        |
                                  refused   admitted
                                              |
                                          model work
                                              |
                                      release active slot
```

## 5.5.2.2 Combine a burst policy with an active-work policy

[5.3.15](QA-5.3.15-token-bucket-rate-limiting.md#topic-5-3-15) developed bounded saved credit. [5.3.17](QA-5.3.17-sliding-window-rate-limiting.md#topic-5-3-17) offered an exact rolling count. Choose from the required traffic shape: token buckets suit a bounded burst plus replenishment; exact rolling windows require timestamp retention; a shaper delays rather than immediately rejecting.

For this model, each tenant has capacity three admission credits and replenishes one per second. The shared bucket has capacity six and replenishes two per second. A separate global constraint allows at most two active operations. These are deliberately small teaching settings, not provider quotas.

If calls average four seconds and the shared active limit is two, ideal steady throughput cannot exceed about `2/4 = 0.5` completions per second under those assumptions, even though the rate bucket can refill two starts per second. The active constraint dominates. Little's law connects mean active work, throughput, and mean occupancy time under stable conditions; it is not a hard tail-latency guarantee.

A production policy must also prevent one tenant consuming every active slot indefinitely. Per-tenant concurrency caps or a fair queue can complement global capacity. Our small fixture limits aggregate work but does not implement a scheduler or promise perfect fairness among waiting callers.

## 5.5.2.3 Make all-or-nothing admission a stored decision

Suppose the global bucket is debited first, then Acme's depleted bucket refuses. If every refused request burns global credit, Acme can exhaust other tenants' allowance without starting useful work. Separate “check then debit” operations can also let concurrent callers overdraw the last credit.

The transaction must compute all proposed balances, confirm all policies, and only then commit the balances and admission identity together. This partial code builds changes without applying them yet:

```python
if credit < cost*1000:
    return 'rate_exceeded'
updates.append((credit-cost*1000, now_ms, name))
```

Credits are thousandths of a token. `elapsed_ms * rate` preserves fractional replenishment without a timer. After checking both buckets, `executemany` applies the proposed rows and the admission record commits in the same local transaction. The active count is derived from retained admissions rather than an unrelated counter that could drift.

Completion releases only the active-work reservation. It does not refund the rate credit: an operation that started still consumed a start allowance. Financial reservation settlement is a different ledger with different semantics.

## 5.5.2.4 Trace refusal without partial debit

Acme admits `a` and `b` at time zero, filling both active slots. Beta's `c` is refused for concurrency and its three credits remain untouched. Finishing `a` frees a slot; `c` can now begin. Replaying `a` returns historical admission rather than consuming another slot, even though `a` is finished.

After all active work is finished, Acme has one rate credit left. A weight-two operation `d` is refused. At 1,000 milliseconds, one more tenant credit has accrued, so `d` can begin. The global bucket must independently have enough credit too.

Runnable file: [admission_service.py](code/5.5.2/admission_service.py). From `docs/sde`, run `python code/5.5.2/admission_service.py`. The complete file is reproduced below.

```python file=admission_service.py
"""Transactional multi-policy admission; local SQLite, supplied logical time."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE buckets(name TEXT PRIMARY KEY,credit INTEGER,last_ms INTEGER,
                             capacity INTEGER,rate INTEGER);
        INSERT INTO buckets VALUES ('global',6000,0,6,2),('Acme',3000,0,3,1),('Beta',3000,0,3,1);
        CREATE TABLE admissions(tenant TEXT NOT NULL,key TEXT NOT NULL,cost INTEGER,active INTEGER,
                                PRIMARY KEY(tenant,key));
        ''')


def admit(path, tenant, key, now_ms, cost=1):
    if tenant not in {'Acme', 'Beta'} or type(cost) is not int or not 1 <= cost <= 3:
        raise ValueError('invalid trusted policy input')
    if type(key) is not str or not key:
        raise ValueError('nonempty admission identity required')
    if type(now_ms) is not int or now_ms < 0:
        raise ValueError('invalid time')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT cost FROM admissions WHERE tenant=? AND key=?', (tenant, key)).fetchone()
            if prior:
                if prior != (cost,):
                    raise ValueError('admission identity conflict')
                return 'replay'
            if db.execute('SELECT count(*) FROM admissions WHERE active=1').fetchone()[0] >= 2:
                return 'concurrency_full'
            updates = []
            for name in ('global', tenant):
                credit, last, capacity, rate = db.execute('SELECT credit,last_ms,capacity,rate '
                    'FROM buckets WHERE name=?', (name,)).fetchone()
                if now_ms < last:
                    raise ValueError('clock moved backward')
                credit = min(capacity*1000, credit+(now_ms-last)*rate)
                if credit < cost*1000:
                    return 'rate_exceeded'
                updates.append((credit-cost*1000, now_ms, name))
            db.executemany('UPDATE buckets SET credit=?,last_ms=? WHERE name=?', updates)
            db.execute('INSERT INTO admissions VALUES (?,?,?,1)', (tenant, key, cost))
        return 'admitted'


def finish(path, tenant, key):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('UPDATE admissions SET active=0 WHERE tenant=? AND key=?', (tenant, key))


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'limits.db'; setup(path)
        assert admit(path, 'Acme', 'a', 0) == 'admitted'
        assert admit(path, 'Acme', 'b', 0) == 'admitted'
        assert admit(path, 'Beta', 'c', 0) == 'concurrency_full'
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT credit FROM buckets WHERE name='Beta'").fetchone() == (3000,)
        finish(path, 'Acme', 'a')
        assert admit(path, 'Beta', 'c', 0) == 'admitted'
        assert admit(path, 'Acme', 'a', 0) == 'replay'
        finish(path, 'Acme', 'b'); finish(path, 'Beta', 'c')
        with closing(sqlite3.connect(path)) as db:
            before = db.execute("SELECT credit,last_ms FROM buckets WHERE name='global'").fetchone()
        assert admit(path, 'Acme', 'd', 0, cost=2) == 'rate_exceeded'
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT credit,last_ms FROM buckets WHERE name='global'").fetchone() == before
        assert admit(path, 'Acme', 'd', 1000, cost=2) == 'admitted'
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM admissions WHERE active=1').fetchone() == (1,)
    print('atomic global/tenant budget, active slots, refusal, refill, and replay passed')


if __name__ == '__main__':
    main()
```


The file was executed with CPython 3.13.11 and SQLite 3.45.1. Assertions check unchanged Beta credit after capacity refusal, active-slot release, historical replay, weighted rejection, and time-based refill. This is one local serialized authority, not a distributed gateway benchmark or a tested provider enforcement service. The supplied clock represents trusted ordered time; clients must not supply policy time in a deployment.

## 5.5.2.5 Scale the authority without losing its promise

If each of four gateways keeps a full independent bucket of three credits, the tenant can get twelve immediate admissions. Sharing state makes the aggregate rule meaningful, but introduces a dependency on the admission authority. Redis can execute a short multi-step decision without interleaving on one server. Cluster key placement, persistence, failover state loss, script errors, and clock behavior still determine the actual guarantee.

A global key can become a throughput bottleneck. Allocating bounded sub-budgets to gateways reduces central traffic but requires fencing and expiry rules for reclaimed allocation; a disconnected gateway must not spend a budget that has been reassigned elsewhere. Approximate enforcement may be a valid traffic-protection choice, but name its error bound rather than claiming a strict global ceiling.

Decide fail-open or fail-closed per resource. A public read route may tolerate temporary approximate admission; a strict financial or safety-sensitive constraint may not. Amazon API Gateway's HTTP API throttles are documented as best-effort targets, illustrating why product terminology must be checked before treating a gateway as a hard spending authority.

Active reservations introduce recovery. A dead worker can leave an active row forever; expiring it blindly can let a still-running provider call coexist with a replacement. Use operation-status reconciliation, cancellation guarantees, or conservative limits appropriate to the provider. An expiry clock cannot force external work to stop.

## 5.5.2.6 Try an adversarial tenant

Change the implementation to debit the global balance before checking Acme. Then repeatedly submit weight-two Acme requests while its balance is one. What happens to Beta?

It can lose shared admission credit even though no Acme operation started. Keep policy decisions atomic or define an explicit reservation/rollback protocol with recoverable state.

For another exercise, use the rate limiter as a monthly invoice cap. Its credits refill and its weights are estimates, so it cannot represent actual retained billed usage. Keep traffic admission, active capacity, and financial accounting as distinct cooperating decisions.

A limiter is useful only when its credits correspond to the resource it claims to protect. Fair traffic, bounded active work, and retained cost become reliable together when each has an explicit authority and no refusal leaves an accidental partial charge.

## Sources

- [Redis Lua scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/) — Noninterleaved server-side decisions; not a cross-cluster durability proof.
- [AWS HTTP API throttling](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-throttling.html) — Documented best-effort targets versus strict ceilings.
- [RFC 6585, section 4](https://www.rfc-editor.org/rfc/rfc6585.html#section-4) — HTTP 429 traffic-policy refusal semantics; April 2012.

Verified on: 2026-12-15
