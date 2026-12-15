<a id="topic-5-3-1"></a>
# 5.3.1 L4 vs L7 load balancers and balancing algorithms

Guide adds a second Python API instance. Half the new network connections go to each instance, yet Acme's questions still crowd instance A while B has room. One client holds a long-lived connection carrying many questions. Another sends only a status check. Equal connection counts have not produced equal work.

This hypothetical expansion follows [5.2.1](QA-5.2.1-dau-to-qps-storage-bandwidth-and-cache-size.md#topic-5-2-1): customer requests, backend calls, and active work are different populations. We need a component that chooses a destination, but first we must decide what unit it chooses and what information it can observe. A load balancer distributes eligible incoming work among backend instances, the application servers that ultimately handle it.

## 5.3.1.1 Follow a connection before choosing a layer

A client initially knows one service address. The balancer selects A or B, preserving a usable path for traffic and responses. The labels L4 and L7 refer to transport and application layers in the conventional networking model. At layer 4, a Transmission Control Protocol (TCP) connection is a transport conversation between endpoints. At layer 7, HTTP defines application requests and responses carried over such a conversation.

For a typical TCP layer-4 balancer, selection happens for a connection or flow using transport information such as addresses and ports. Subsequent packets belonging to that connection must follow the established flow handling; distributing arbitrary packets independently across unrelated application sockets would break the conversation. Implementations can forward packets or proxy transport connections, so L4 does not imply one specific forwarding technology or universal performance advantage.

```text
client TCP connection -> L4 flow selection -> API A
                         another connection -> API B
```

Here the choice concerns connections. It does not promise to spread the application requests inside a selected connection. HTTP/2 can multiplex multiple streams, independent exchanges sharing one connection. A busy client connection may therefore carry many simultaneous questions while another carries almost none. Counting client connections cannot reveal that difference by itself.

A layer-7 HTTP balancer interprets the application protocol and can choose using request information, such as an authorized routing policy for a host or path. It can terminate a client HTTP connection and use separate upstream connections to the API pool. Request-aware routing makes distribution at a finer granularity possible; the exact upstream reuse, multiplexing, and scheduling behavior still depends on the product and configuration.

```text
client HTTP connection -> L7 request handling
                              | request 1 -> API A
                              | request 2 -> API B
```

Neither diagram shows a complete deployed topology. Health selection, encryption, upstream pooling, and failure handling need explicit configuration. The diagrams explain why balancing a flow and balancing a request can produce different assignments for the same customer traffic.

## 5.3.1.2 Ask what the balancer can see

Guide now wants uploads and short status reads to use different application pools. A transport-only selector cannot inspect an HTTP path inside encrypted application data. An HTTP-aware endpoint can route `/documents` differently from `/jobs` once the relevant HTTP information is available to it.

Transport Layer Security, or TLS, protects data in transit. TLS termination means decrypting the client's connection at a particular endpoint; that endpoint then becomes part of the trust boundary for plaintext requests. It may establish a separately encrypted connection upstream. Saying “HTTPS reaches the balancer” does not specify whether TLS passes through to the application, ends at the balancer, or is re-established on the next hop. Some products also inspect limited handshake information without decrypting application requests; that is not equivalent to seeing their HTTP bodies or paths.

| Decision | Typical transport-level selection | HTTP-aware selection |
|---|---|---|
| Unit observed | A connection or transport flow | An application request, subject to implementation |
| Information for routing | Addresses, ports, and configured transport policy | Available HTTP host, path, and other request fields |
| Encrypted HTTP path | Unavailable without application decryption | Available where HTTP is decrypted and parsed |
| Important imbalance | A few very busy long-lived connections | Unequal request costs despite equal request counts |

This is a comparison of responsibilities, not a rule that all L4 systems are faster or every L7 system supplies authentication. A caller-controlled tenant header is still not permission to access that tenant. The application must preserve the authorization boundary from [4.9.1](QA-4.9.1-object-level-and-tenant-authorization.md#topic-4-9-1), even when a proxy helps route the request.

## 5.3.1.3 Start with rotation, then introduce unequal work

With two equally capable healthy instances and similarly sized work, round robin is an understandable attempt: choose A, then B, then repeat. A cursor remembers the next turn. In a simple implementation, `cursor % pool_size` wraps the increasing turn counter back to a valid position. The mechanism spreads selections; it does not measure the cost of those selections.

Now follow four synthetic arrivals at times 0, 1, 2, and 3. The first takes ten time units; each other request takes one. These durations are invented to expose state, not timings measured from Guide. Assume requests execute concurrently without additional slowdown or a queue. A remains busy with the first request until time 10. B finishes its time-1 request at time 2.

At time 2, round robin selects A because A owns the next turn, although B is idle. A least-outstanding policy instead counts unfinished requests and selects B. Completed work is removed before each decision; a request ending exactly at time 2 is no longer outstanding at that arrival.

| Arrival | Outstanding counts before selection, A/B | Round-robin choice | Least-outstanding choice |
|---:|---|---|---|
| 0 | 0/0 | A | A |
| 1 | 1/0 | B | B |
| 2 | 1/0 | A | B |
| 3 | 1/0 | B | B |

In this specific trace both policies have the same counts before the last decision: the short request assigned at time 2 has already finished at time 3. Least-outstanding avoids overlapping that short request with A's long request, but both traces still finish their last outstanding work at time 10. We have demonstrated a scheduling difference, not a measured latency or throughput improvement.

This partial update removes completed requests from the model:

```python
for name in running:
    running[name] = [end for end in running[name] if end > now]
```

`running` maps each backend name to completion times of requests assigned there. The new list retains only times strictly later than `now`. Keeping completed work would make a once-busy backend appear busy forever. Selection then uses the count, not the sum of remaining service time:

```python
chosen = min(healthy,key=lambda name:len(running[name]))
```

The `key` function tells `min` which quantity to compare. With counts A=1 and B=0, B wins. Ties follow the declared backend order because Python's `min` retains the first minimum. A real balancer may use a different tie policy, sampled candidates, or weighted accounting. This model does not reproduce a particular vendor's internal implementation.

## 5.3.1.4 Match the algorithm to the measured signal

Least connections counts active transport connections; least outstanding requests counts unfinished application work. They coincide only under additional assumptions about how work maps to connections. HTTP/2, idle reusable connections, and streaming responses can break those assumptions. NGINX documents a least-connections policy, while request-based policies in other implementations must be checked against their own definition of active work. Do not relabel the simulation below as an implementation of NGINX `least_conn`.

Weights encode another useful distinction. If a measured capacity assessment supports twice as much comparable work on A as B, weighted round robin can allocate roughly twice the selections to A. A simplified repeated sequence A, A, B illustrates the ratio; it is not a claim about a product's exact weighted scheduling order. Weights set a distribution target and can become wrong when workload cost or available capacity changes.

Random selection reduces dependence on a shared rotation cursor. A policy that samples two candidates and chooses the less loaded one can incorporate a load signal without scanning every backend. Whether it compares active requests, connections, or another quantity matters more than the catchy policy name. Measurements can also be stale, and independent balancer processes do not automatically share one exact global count.

Hash-based affinity deliberately keeps a routing identity near the same backend. This may help reuse local state but can concentrate a hot identity and redistribute traffic when membership changes. An IP-address-based identity can group many unrelated users behind one network address. Affinity is not durable session storage: when A fails, its private in-memory state is not transferred merely because a balancer chooses B. Shared authoritative state and appropriately scoped caches remain separate design decisions.

For Guide, long model calls make outstanding request counts a plausible signal to investigate. That does not make them a universal load metric: two requests can consume very different memory, CPU, or provider budgets. The account-wide model-call quota in 5.1.1 remains unchanged when incoming HTTP work is distributed across more APIs. Admission control must still respect that actual shared limit.

## 5.3.1.5 Remove a backend without inventing recovery

Selection should operate on an eligible pool. An active health check probes a backend; passive health observation learns from real traffic failures. Their intervals, thresholds, and what they test determine how quickly a failed instance is excluded. A process accepting a TCP connection can still fail application requests. Conversely, checking an optional dependency too aggressively can remove otherwise useful service capacity. Define what readiness means for the route being balanced.

Removing A from future selections does not migrate an established TCP conversation or a response already in progress. Graceful draining stops assigning new work while allowing existing work an opportunity to finish, within an operational deadline. Abrupt failure can still leave the caller unsure whether an accepted upload or paid provider operation happened. Retrying elsewhere needs the retained identities and recovery rules from [4.10.2](QA-4.10.2-crash-a-worker-after-an-external-side-effect.md#topic-4-10-2); a balancing algorithm cannot supply exactly-once side effects.

If no backend is eligible, the edge needs an explicit failure or bounded waiting policy. Sending everything to the last unhealthy instance is not recovery. Also consider the balancer's own availability, the capacity remaining after a failure, and reconnection bursts. Equal normal traffic distribution does not prove that one surviving instance can handle the entire peak.

## 5.3.1.6 Reproduce the assignment decisions

Save the complete standalone model as `balancing_trace.py` and run `python balancing_trace.py` with Python 3.13. It uses only the standard library. The pool is fixed for one run, backend names are distinct, and arrivals are ordered nonnegative integer time units with positive integer durations. The `healthy` argument is supplied fixture state, not a probe of real services.

Runnable file: [balancing_trace.py](code/5.3.1/balancing_trace.py). Run from `docs/sde` with `python code/5.3.1/balancing_trace.py`. The complete file is reproduced below.

```python file=balancing_trace.py
"""Request-assignment model, not a TCP/HTTP proxy. Python 3.13."""

def simulate(policy, arrivals, healthy=('A','B')):
    if policy not in ('round_robin','least_outstanding') or not healthy:
        raise ValueError('choose a supported policy and a nonempty pool')
    running = {name:[] for name in healthy}
    cursor = 0
    rows = []
    previous = 0
    for now, duration in arrivals:
        if now < previous or duration <= 0:
            raise ValueError('ordered nonnegative arrivals and positive durations required')
        previous = now
        for name in running:
            running[name] = [end for end in running[name] if end > now]
        if policy == 'round_robin':
            chosen = healthy[cursor % len(healthy)]
            cursor += 1
        else:
            chosen = min(healthy,key=lambda name:len(running[name]))
        before = tuple(len(running[name]) for name in healthy)
        running[chosen].append(now+duration)
        rows.append((now,chosen,before,now+duration))
    return rows


def main():
    arrivals = [(0,10),(1,1),(2,1),(3,1)]
    rr = simulate('round_robin',arrivals)
    least = simulate('least_outstanding',arrivals)
    assert rr == [(0,'A',(0,0),10),(1,'B',(1,0),2),
                  (2,'A',(1,0),3),(3,'B',(1,0),4)]
    assert least == [(0,'A',(0,0),10),(1,'B',(1,0),2),
                     (2,'B',(1,0),3),(3,'B',(1,0),4)]
    assert [row[1] for row in simulate('round_robin',arrivals,('B',))] == ['B']*4
    assert [row[1] for row in simulate('least_outstanding',[(0,2)]*4)] == ['A','B','A','B']
    try:
        simulate('round_robin',arrivals,())
    except ValueError:
        pass
    else:
        raise AssertionError('accepted an empty healthy pool')
    print('round robin: A B A B')
    print('least outstanding: A B B B')
    print('assignment trace checks passed')


if __name__ == '__main__':
    main()
```

`before` records the active-count tuple before the new request is appended. `now + duration` supplies its completion time, and `rows` retains enough state to check each decision independently. The tests verify both complete traces, a simultaneous-arrival tie case, a pool with only B, and rejection of an empty pool. The saved script was executed with Python 3.13.11 and printed:

```text
round robin: A B A B
least outstanding: A B B B
assignment trace checks passed
```

This is executable scheduling evidence for the synthetic inputs. No TCP forwarding, HTTP parsing, TLS termination, health probing, multiplexed connections, production balancer configuration, or performance benchmark was executed. Configuration-specific connection counting and retry behavior must be verified in the chosen deployment.

## 5.3.1.7 Try changing what counts as load

Suppose A has one HTTP/2 connection carrying 100 unfinished requests and B has two connections carrying one unfinished request each. Which instance does least connections favor, and which does least outstanding requests favor?

A has fewer connections, so a connection-count policy favors A. B has fewer unfinished requests, so a request-count policy favors B. Neither observation proves that B has more spare CPU or memory: the requests may have different costs. The example establishes why the measured unit belongs beside the algorithm name in a design review.

For a second variation, give A two units of comparable capacity and B one. Is a two-to-one weight a safe reason to send all new traffic to A after B fails? No. The weight described relative allocation while both were available. A still has finite absolute capacity. Recalculate the surviving budget and define overload behavior instead of treating eligibility as unlimited capacity.

A load balancer makes a choice using the information it can observe. The design becomes defensible when we can name the selected unit, explain what the load signal misses, and preserve application correctness when that choice must change.

## Sources

- [NGINX: Using nginx as HTTP load balancer](https://nginx.org/en/docs/http/load_balancing.html) — rotation, least-connections selection, weights, affinity, and documented health-check considerations; feature availability depends on the selected edition and version.
- [NGINX: HTTP upstream module](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#least_conn) — the documented connection-based policy and upstream accounting; the Python model does not claim to implement it.
- [NGINX: Stream upstream module](https://nginx.org/en/docs/stream/ngx_stream_upstream_module.html) — transport-stream upstream selection and its distinct configuration boundary.
- [HTTP/2, RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html#section-5) — concurrent streams multiplexed over a connection; June 2022, section 5.

- [NGINX: TLS preread module](https://nginx.org/en/docs/stream/ngx_stream_ssl_preread_module.html) — limited handshake inspection without decrypting HTTP, subject to module availability.
- [Envoy: Supported load balancers](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers) — request-aware and sampled selection policies; no Envoy configuration or version-specific runtime behavior is tested here.

Verified on: 2026-12-15
