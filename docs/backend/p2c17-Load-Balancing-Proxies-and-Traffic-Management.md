# QA: Load Balancing, Proxies, and Traffic Management

*Chapter 17 of the Backend Engineering book. Part 2: System Design (HLD).*

---

## 1. The Opening Hook

The dashboard for launch day shows three servers. The first is pinned at 100% of its processing power, answering everything slowly and timing out on some requests. The other two sit at 4% and 2%, nearly asleep. Customers stare at spinning wheels while two thirds of the hardware you paid for naps in the corner. Nothing is broken. Somebody simply sent every request to the same place.

The tempting fix is to buy more servers, and that is where the real question shows up. With a crowd of servers, who decides which one gets which request? Whoever decides must be fast, must notice when a server has died, and must keep a customer's shopping cart from vanishing when their next request lands somewhere else. Then, at 9:01, twice as many people arrive as all the servers together can handle, and the decider needs a way to say "not right now" without everything falling over.

This chapter is about that decider and the machinery around it: the component that picks a server for each request, the middlemen that sit in the path, the copies of popular files kept close to users, and the techniques for turning people away politely when demand outruns capacity.

---

## 2. Building the Vocabulary

We will build the words in the order the problem demands them, each leaning only on the ones before it.

### 2.1 Backend pool and load balancer

The group of identical servers that can all answer the same kind of request is the **backend pool**, sometimes called a server pool or an upstream. In front of it stands the **load balancer**, the component that receives each incoming request or connection and forwards it to one member of the pool. What separates it from an ordinary server is that it does none of the business work. It never looks up an order or renders a page. Its whole job is choosing, much like the host at a restaurant door who never cooks and only seats.

### 2.2 How much can the balancer see? Layer 4 and Layer 7

The first design question is how much of each request the balancer should look at, and network traffic is described in layers that give the answer a vocabulary. **Layer 4** is the transport layer, home of TCP (a protocol that delivers a stream of bytes reliably and in order) and UDP (a faster protocol that makes no delivery promise). At this layer all that exists are addresses, ports (numbered doors on a machine) and streams of bytes. **Layer 7** is the application layer, where HTTP lives. HTTP is the language that web browsers and servers speak, and at this layer there are URLs (web addresses), headers (labelled notes attached to a request or response), cookies (small pieces of data a browser sends back to a site with each request) and methods such as GET, which means "read this". Every HTTP reply also carries a *status code*, a three-digit number saying how the request went, such as 200 for success.

A **Layer 4 load balancer** decides using only addresses and ports and never reads the HTTP request. A **Layer 7 load balancer** accepts the connection, reads the request, and can route on its content. Layer 4 is faster and simpler because it does less, and Layer 7 is smarter because it sees more. One more term appears in the comparison below: TLS is the encryption (scrambling of data so only the intended reader can use it) that protects web traffic, the "s" in https, and *TLS termination* means the balancer decrypts it once at the front, so the servers behind do not each repeat that expensive work.

| | Layer 4 | Layer 7 |
|---|---|---|
| Sees | IP addresses, ports | URL, headers, cookies, body |
| Routes by | Connection | Request content |
| Cost per request | Very low | Higher (parses HTTP) |
| Can do | Spread connections | Path routing, header rules, TLS termination, retries |
| Tiny example | "Send this connection to server 3" | "Send `/api/*` to the API pool" |

### 2.3 Health checks

A balancer that keeps sending requests to a dead server is worse than no balancer at all, so it must know who is alive. A **health check** is a small, regular test the balancer runs against each backend. A *passive* check watches real traffic for failures. An *active* check sends its own **probe** (a small test request), for example a GET to a status page such as `/healthz`. Monitoring is for humans to notice trouble, while a health check is for the balancer to act on instantly by taking a bad server out of rotation.

### 2.4 Sessions and sticky sessions

A **session** is the memory a server keeps about one user across several requests, such as a logged-in state or a shopping cart. If that memory lives inside one server, the user has to keep coming back to it, and a **sticky session** (also called session affinity) is a balancer setting that arranges exactly that, usually through a cookie or a calculation on the client's address. The alternative is *stateless* design, where the session lives somewhere shared, so any server can serve anyone.

### 2.5 Forward and reverse proxies

A **proxy** is a server that passes traffic on behalf of someone else. A **forward proxy** acts for the *clients*: a company network sends its employees' requests out to the internet through it. A **reverse proxy** acts for the *servers*: the outside world talks to it, and it quietly forwards to the real servers behind. To tell them apart, ask whose identity is hidden. A forward proxy hides the client, and a reverse proxy hides the servers. A load balancer is, in practice, a reverse proxy that has a rule for choosing.

### 2.6 API gateway

An **API** (application programming interface) is the set of requests a service accepts from other programs. An **API gateway** is a reverse proxy specialised for APIs. Beyond forwarding, it handles the shared chores at the front door: authentication (checking who the caller is, usually by a secret key or token the caller presents), limits on how much each caller may do, and routing each path to the right service. It knows about callers, keys and routes, where a plain load balancer knows only about servers.

### 2.7 Service mesh

Inside a large system, services call each other constantly, and a **service mesh** manages that internal traffic instead of the traffic entering from outside. It typically places a small proxy next to every running copy of a service, called a *sidecar*. The sidecars handle retries, encryption between services (the scrambling of data described earlier) and traffic rules, all controlled from one central place. Where a gateway guards the front door, a mesh looks after the hallways.

### 2.8 CDN and edge delivery

A **cache** is a stored copy of an answer that can be reused instead of recomputed. A **CDN** (content delivery network) is a worldwide set of servers that keep such copies close to users. The place where one of those servers sits, near the user and far from your own servers, is the **edge**, and your own servers, where the original content lives, are the **origin**. A load balancer spreads work across servers you own. A CDN tries to avoid the work altogether by answering from a nearby copy.

### 2.9 Four neighbours: rate limiting, throttling, backpressure, load shedding

These four are easy to blur, so here they are side by side.

| Term | Protects against | What it does | Everyday picture |
|---|---|---|---|
| **Rate limiting** | One caller using too much | Caps requests per caller per period of time | "Max 10 books per visit" |
| **Throttling** | Short bursts of load | Slows requests down instead of rejecting them | A turnstile letting people through one by one |
| **Backpressure** | A fast sender overwhelming a slow receiver | The receiver signals the sender to slow down | A full shelf telling the stockroom to stop sending |
| **Load shedding** | Total demand beyond total capacity | Deliberately drops some work to save the rest | Closing the door of a full restaurant |

People use "throttling" and "rate limiting" interchangeably in everyday speech, and different products define them a little differently. This chapter uses the split above, rejecting versus slowing down, because it makes the ideas easier to keep apart.

---

## 3. At the Whiteboard: How It Works

### 3.1 The whole path from user to service

Not every system has every box, but this is the full journey a request can take.

```text
   User
    |
    v
 +--------------------+
 | CDN / edge         |  serves copies, absorbs floods
 +--------------------+
    |  (copy missing)
    v
 +--------------------+
 | Load balancer      |  spreads load, drops dead servers
 +--------------------+
    |
    v
 +--------------------+
 | API gateway        |  auth, limits, route by path
 +--------------------+
    |
    v
 +-----------+  sidecar  +-----------+
 | Service A | <-------> | Service B |  mesh: retries,
 +-----------+  proxies  +-----------+  encryption
```

Each layer solves a different problem, and layers can be combined or collapsed. A small system might use one NGINX instance (a widely used web server and proxy) as load balancer, gateway and cache all at once. A large one might use a separate product for each box.

### 3.2 Layer 4 versus Layer 7 in motion

The easiest way to feel the difference is to ask what the balancer can see when a request arrives.

```text
      L4 balancer                  L7 balancer
 (sees IP and port only)     (reads the HTTP request)

 client --> [ LB ]            client --> [ LB ]
              |                            |
        picks per                GET /api/orders
        connection                         |
              |               /api/*  <----+---->  /images/*
              v                  v                      v
         any server          API pool              Static pool
```

*Example 1, simple.* A database cluster speaks a custom protocol over TCP, and the connections need spreading across its servers. There is no HTTP to read, so a Layer 4 balancer is the natural fit.

*Example 2, realistic.* A shop serves `/api/*` from application servers and `/images/*` from a storage-backed pool. Only a Layer 7 balancer can read the path and split traffic that way. It can also decrypt TLS once at the front and retry a failed request on another server.

The price of Layer 7 is that it has to parse every request, so it uses more processing power per request than Layer 4. Many large systems stack the two: a Layer 4 balancer spreads raw connections across a fleet of Layer 7 proxies, and those proxies do the clever routing.

### 3.3 Algorithms: how the balancer chooses

Once the balancer has a request and a list of healthy servers, it needs a rule for picking one.

**Round robin** goes in turn: A, B, C, A, B, C. It is the simplest rule, and it works well when the servers are identical and requests cost about the same. In NGINX it is the default.

**Weighted round robin** gives stronger servers more turns. With weight 3 for A and 1 for B, the sequence is A, A, A, B, A, A, A, B, which suits a pool that mixes big and small machines. NGINX's own example uses a weight of 5 to send 5 of every 6 requests to one server and 1 to the other.

**Least connections** sends the request to whichever server currently has the fewest open connections, so it adapts when requests cost different amounts. To see it, I ran a small simulation. Requests arrive one second apart. The first is a slow report that takes ten seconds, and each of the others takes a tenth of a second:

```text
 request   round robin   least connections
 -------   -----------   -----------------
   1         A (slow)       A (slow)
   2         B              B
   3         C              B
   4         A  <- busy!    B
   5         B              B
```

Round robin sent request 4 to server A, which was still grinding through the slow report. Least connections never touched A while it was busy. It kept choosing B because B and C were both idle each time, and in this run ties go to the first name alphabetically; real balancers break ties in their own ways.

**IP hash** and **consistent hashing** pick the server from a *hash* of something stable, such as the client's address or a cache key. A hash is a function that turns any input into a number, the same number every time. The same key therefore always lands on the same server, which helps caches and sticky behaviour. NGINX offers both as configuration settings (called directives): `ip_hash`, which promises that requests from the same address reach the same server unless it is unavailable, and a general `hash` directive with an optional `consistent` setting. A catch hides here, and it is worth seeing with real numbers.

The obvious way to use a hash is `hash(key) % number_of_servers`, where `%` gives the remainder after division. It works until the number of servers changes. I hashed 100,000 keys (named `key0` to `key99999`) across 4 servers, then added a fifth:

```text
 Strategy                       Keys that changed server
 ----------------------------   ------------------------
 hash(key) % N  (4 -> 5)               80.0 %
 consistent hashing (4 -> 5)           19.3 %
 ideal minimum (1/5 of keys)           20.0 %
```

With plain remainder arithmetic, adding one server reshuffled four keys in five. For a cache, that means most stored data suddenly sits on the "wrong" server and gets missed, so the database behind the cache takes a sudden flood. Consistent hashing avoids this by arranging servers on a circle, called a *ring*, and giving each key to the next server clockwise. Adding a server only takes over the keys in its own slice of the ring, and the experiment shows about 19% of keys moving, very close to the theoretical minimum. NGINX's documentation describes the same payoff in its own words: with `consistent`, only a few keys are remapped when servers are added or removed, which minimizes cache misses.

```text
            ring (positions 0 ... max, wrapping)

                 A1      B2
              .-----o-----o-----.
            C1 o               o A2
              |    key K -->     |
            B1 o     lands on    o C2
              '-----o-----o-----'
                 ...next server clockwise
```

Each server is placed on the ring many times, as *virtual nodes*, so the slices come out roughly even. With 100 virtual nodes per server, the four servers received 25.4%, 25.0%, 25.2% and 24.4% of the keys. With a single position each, they received 3.1%, 1.3%, 40.1% and 55.5%, and one machine did most of the work.

Here is the code, kept small enough to read:

```python
import hashlib, bisect

def h(s):
    return int(hashlib.md5(s.encode()).hexdigest(), 16)

def build_ring(nodes, vnodes=100):
    ring = sorted((h(f"{n}#{i}"), n) for n in nodes for i in range(vnodes))
    return ([p for p, _ in ring],
            [n for _, n in ring])

def lookup(ring, key):
    points, names = ring
    i = bisect.bisect(points, h(key)) % len(points)   # next point clockwise
    return names[i]

ring = build_ring(["A", "B", "C", "D"])
print(lookup(ring, "user42"))
```

To choose among these: round robin and least connections are the usual defaults for stateless web servers, and hash-based choices appear when the same key should reach the same server, as with caches and per-user state.

### 3.4 Health checks and keeping bad servers out

Choosing well is pointless if the chosen server is dead, so the balancer keeps a running verdict on each backend.

```text
        probe OK x N
   +------------------------+
   |                        v
 [ DOWN ]               [ HEALTHY ]
   ^                        |
   +------------------------+
        probe FAIL x M
```

The "x N" and "x M" matter. A single failed probe should not eject a server, because networks hiccup. NGINX's passive checking works on this principle: a server counts as unavailable once the failures within a time window (`fail_timeout`) reach a set number (`max_fails`). Requiring several failures in a row to mark a server down, and several successes to bring it back, stops a flaky server from bouncing in and out of rotation.

What the probe checks is a design choice. A shallow check (the status page answers if the process is up) is cheap but can say "healthy" while the connection to the database is broken. A deep check (it verifies the database too) catches more, but it has its own trap. If the shared database hiccups, *every* server fails the deep check at once and the balancer ejects the whole pool, turning a partial problem into a total outage. Many teams use a shallow check for the balancer and a deeper one for alerting. The next chapter returns to this in detail.

Closely related is **connection draining**: when a server is removed on purpose (for a deploy, say), the balancer stops sending it *new* requests but lets the ones in flight finish, so users never see a broken response.

### 3.5 Sessions: sticky or shared

Suppose a user logs in on server A, and the login state lives in A's memory. Their next request lands on B, which has never heard of them, and they appear logged out. There are two ways out. In the second, the shared store is often Redis, a fast in-memory data store.

```text
  Option 1: sticky          Option 2: shared store

   user --> [ LB ] --> A     user --> [ LB ] --> any server
        (cookie says A)                              |
                                                     v
                                             [ Redis / DB ]
```

*Sticky sessions* are quick to switch on, but they cost something. Load becomes uneven (a heavy user stays on one server), and if that server dies, everyone pinned to it loses their session. *Shared session storage*, or **stateless tokens** (a signed token that the client carries, so the server remembers nothing), lets any server serve anyone, which makes scaling and failover far easier. That is why the usual advice is to move state out of the web servers and then drop stickiness. Stickiness remains a sensible stopgap when a legacy application cannot be changed.

Products treat it as a feature to be paid for or built. In NGINX's documentation, the `sticky` directive (with cookie, route and learn methods) is available only in the commercial NGINX Plus, and the open source version is told to use `hash` or `ip_hash` for persistence.

### 3.6 Reverse proxies, gateways and meshes in practice

A reverse proxy such as NGINX or HAProxy (another widely used balancer) can do far more than forward traffic. It commonly decrypts TLS, compresses responses, keeps caches, and buffers slow clients. That last job is a quiet superpower: a slow phone on a bad connection takes a long time to receive a response, and without a proxy the application server would sit holding that connection. With the proxy, the application hands the response over quickly and moves on, while the proxy spends its (cheap) time trickling bytes to the slow client.

An API gateway adds API-aware concerns on top. Imagine one receiving `GET /orders/42`:

```text
 request --> [ gateway ]
                |  1. check API key / token
                |  2. check rate limit for this key
                |  3. route /orders/* to Orders service
                |  4. add a tracking tag, strip internal headers
                v
          [ Orders service ]
```

The tracking tag is an identifier that lets engineers follow one request through every service it touches. Putting these steps at the gateway means each service does not reimplement them. The trade-off is that the gateway becomes a critical shared component: if it is slow or down, everything is.

A service mesh pushes similar ideas inside. Service A calls Service B through local sidecars, and the sidecars can retry, apply timeouts, balance across B's running copies and encrypt the traffic, without either service's code changing. It is powerful, but each request now crosses two extra proxies, so a mesh adds delay and operational weight. It tends to pay off in large systems with many services, while for a handful of services, simpler tools usually do the job.

### 3.7 CDN and edge delivery

For content that many users request and that rarely changes (images, scripts, videos, even some API responses), the fastest request is one that never reaches your servers at all.

```text
  User in Mumbai                  Origin in Virginia
       |                                  ^
       v                                  |
  [ Edge in Mumbai ] --- miss, fetch ----+
       |  (stores copy)
       v
  next user: HIT, answered locally
```

The first user gets a **cache miss**: the edge fetches the content from the origin and keeps a copy. Everyone after that, until the copy expires, gets a **cache hit** served from nearby. How long a copy lives is controlled by caching headers on the response, which the origin sets. The benefits are lower delay for far-away users, much less load on the origin, and a protective buffer, since a traffic spike on a popular file is absorbed by the edge and not by your servers. Personalised or fast-changing responses are poor candidates, because each user's answer differs.

### 3.8 Rate limiting: the algorithms

Rate limiting answers "how much is one caller allowed to do?" Two questions need settling: the *key* (per user, per API key, per address) and the *algorithm*. Four are common.

**Fixed window** counts requests in clock-aligned windows, say 5 per 10 seconds, and resets at each boundary. It is trivial to build, but it has a famous weakness at the boundary. A caller can send 5 requests at second 9.5 and 5 more at second 10.5, and both batches are allowed, even though 10 requests passed within a single second. I ran exactly that:

```text
 limit: 5 per 10 s window
 5 requests at t=9.5   -> all allowed (window 0)
 5 requests at t=10.5  -> all allowed (window 1)
 allowed within a 1-second span: 10   (twice the limit)
```

**Sliding window** fixes the boundary problem by looking at the *last N seconds* from now, not at a clock-aligned bucket. The *log* version stores each request's timestamp, which is exact but hungry for memory. Fed the same ten requests, my log version allowed 5 and refused 5. The *counter* version approximates by blending the current and previous windows, which is cheap but not exact.

**Token bucket** is the most popular. Imagine a bucket that holds up to a fixed number of tokens and refills at a steady rate. Each request takes one token, and if the bucket is empty, the request is refused.

```text
   refill: 1 token / second
          |
          v
      +---------+   capacity = 5
      | o o o o |   <-- tokens
      +---------+
          |
   each request takes 1 token
   bucket empty --> reject the request
```

What makes it pleasant is that it allows *short bursts* (up to the size of the bucket) while enforcing a steady average. Here is the code, written to take a clock as a parameter so that a test can control the time:

```python
import time

class TokenBucket:
    def __init__(self, capacity, refill_per_sec, clock=time.monotonic):
        self.capacity = capacity
        self.tokens = capacity
        self.refill = refill_per_sec
        self.clock = clock
        self.last = clock()

    def allow(self):
        now = self.clock()
        self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.refill)
        self.last = now
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False
```

With a capacity of 5 and a refill of 1 token per second, and a clock I moved by hand, the output was:

```text
 burst of 8 at once  : T T T T T F F F   (5 pass, 3 refused)
 2 s later, 3 more   : T T F             (2 tokens refilled)
```

The first five spend the stored tokens, the next three find the bucket empty, and after two seconds exactly two tokens have trickled back.

**Leaky bucket** is the cousin that smooths output. Requests join a queue (a line of waiting work, here the bucket) and are processed at a fixed rate, with overflow dropped. Where the token bucket permits bursts, the leaky bucket flattens them, which suits protecting something that cannot tolerate spikes.

| Algorithm | Allows bursts? | Memory | Weakness |
|---|---|---|---|
| Fixed window | At boundaries (unintended) | Tiny | Up to 2x the limit near a boundary |
| Sliding window log | No | One entry per request | Memory-heavy |
| Sliding window counter | Slightly | Tiny | Approximate |
| Token bucket | Yes, up to capacity | Tiny | Burst size must be chosen |
| Leaky bucket | No (smooths) | Queue size | Adds queueing delay |

When a limit is hit, the standard HTTP answer is the status code **429 Too Many Requests**, which tells the caller it has sent too many requests in a given period. The specification that defines it says the response may include a `Retry-After` header telling the client when to try again, and it deliberately leaves open how a server identifies a user or counts their requests. In a setup with many servers, the counters usually live in a shared store such as Redis, so that every gateway instance enforces one limit instead of each allowing its own.

**A real-world version: Stripe.** Stripe, the payments company, has described its rate limiting in an engineering post, and it is a good picture of how the pieces combine. Each user has a token bucket, and every request removes a token, with Redis as the backing store, and an empty bucket means rejection. That request rate limiter is the one Stripe calls by far the most important, and it allows brief bursts for events such as flash sales. A second limiter caps how many requests one user may have in progress at once (the post's example is 20), which protects expensive endpoints, and in the month the post describes it triggered 12,000 times. Two more limiters shed load, which is the next topic.

### 3.9 Throttling, backpressure and load shedding

Rate limiting is about *fairness between callers*. The remaining three are about *survival when load is simply too high*.

**Throttling** slows work down instead of refusing it. A throttled API might delay each request slightly or queue it, trading time for success.

**Backpressure** is feedback from a slow receiver to a fast sender. If a queue is bounded and full, a producer that tries to add to it must wait or fail. That "wait" travels backwards through the system and slows the original source, which is exactly the point: pressure builds at the source of the problem, not as an ever-growing pile of memory somewhere in the middle. Without it, a fast producer and a slow consumer cause an unbounded queue, rising delay and eventually a crash from running out of memory.

```text
 producer --> [ bounded queue: ####.... ] --> slow consumer
                      |
          full? producer blocks or gets "slow down"
```

**Load shedding** is the honest admission that sometimes demand exceeds capacity, so some work has to be dropped *on purpose* to keep the rest healthy. A system that accepts everything under overload does not serve everyone slowly. It serves almost nobody, and Amazon's engineers explain why in their Builders' Library article on the topic. When a client times out, all the progress the server made on that request is wasted. Clients then retry, which multiplies the load. Amazon's own arithmetic makes the cliff clear. Latency is how long a request takes, and if a service's median latency (the time that half of requests beat) equals the client's timeout, half of the requests are timing out. The article calls the work that finishes without errors and fast enough to be useful *goodput*, and describes overload as a feedback loop in which goodput collapses.

```text
 incoming load
     |
     v
 [ in-flight requests: 87 / limit 100 ]
     |
     +-- below limit --> accept
     +-- above limit --> reject fast, "try later"
```

Here the status code is 503 Service Unavailable, which tells the client that the server cannot take the request right now. Good shedding is selective and early. Amazon's article describes protecting the balancer's own health pings first, since losing them would shrink the fleet, favouring human traffic over search crawlers, letting clients finish work they have already started, and discarding requests that have waited too long to be useful. Stripe describes the same instinct. Its fleet usage load shedder reserves part of capacity for critical requests, such as creating a charge, and rejects non-critical ones, such as listing charges, with a 503 once they exceed their share. Its last line of defence, a worker utilization load shedder, sheds test-mode traffic first. In the month the post describes, that last limiter rejected only 100 requests, a reminder that these mechanisms are meant to be rarely used.

The cheapest refusal is the early one. A request refused in a millisecond costs almost nothing, while one accepted and abandoned after ten seconds of processing is pure waste. A tiny version of the idea:

```python
import threading, time

MAX_IN_FLIGHT = 100
in_flight = 0
lock = threading.Lock()

class Response:
    def __init__(self, status, headers=None):
        self.status, self.headers = status, headers or {}

def process(request):
    time.sleep(0.2)                       # stand-in for real work
    return Response(200)

def handle(request):
    global in_flight
    with lock:
        if in_flight >= MAX_IN_FLIGHT:
            return Response(503, {"Retry-After": "2"})   # shed early
        in_flight += 1
    try:
        return process(request)
    finally:
        with lock:
            in_flight -= 1
```

I ran it by sending 150 requests at the same moment from separate threads (independent strands of work inside one program). Exactly 100 were accepted and 50 were refused with a 503, which is the behaviour the diagram promises. A real implementation would also look at priorities, as Amazon and Stripe do, and would tune the limit from measurements. The next chapter on resilience patterns covers the client side of the same story, where retries with backoff and circuit breakers keep callers from making an overload worse.

### 3.10 Putting the pieces together

Consider a flash sale. The CDN absorbs the traffic for product images and scripts, so the origin never sees most of it. The load balancer spreads the remaining requests with least connections across healthy servers and quietly ejects any that fail their probes. The gateway authenticates each caller and applies a token bucket per user, so one bot cannot hog capacity. When the site as a whole is still pushed past its limit, load shedding refuses low-priority requests quickly with a 503 while checkout traffic keeps flowing. No single technique saves the day, because each one handles a different part of the pressure.

---

## 4. Takeaway

A load balancer's real job is not to spread work evenly but to keep sending work only to places where it can succeed, and everything else in this chapter, from health checks to token buckets, is a way of deciding early and cheaply who is served now, who waits, and who is turned away. Pressure never disappears, so the only choice is whether you decide where it lands or let your weakest server decide for you.

---

## Sources

- Stripe Engineering, "Scaling your API with rate limiters"
- Amazon Builders' Library, "Using load shedding to avoid overload" (Amazon Web Services)
- NGINX documentation, "HTTP Load Balancing" (F5 NGINX)
- IETF, RFC 6585, "Additional HTTP Status Codes" (429 Too Many Requests)

Verified on: 2026-12-03
