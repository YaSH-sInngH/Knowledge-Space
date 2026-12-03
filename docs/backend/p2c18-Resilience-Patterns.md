# QA: Resilience Patterns

*Chapter 18 of the Backend Engineering book. Part 2: System Design (HLD).*

## Roadmap for this chapter

We are writing this one section at a time. Sections marked ✅ are written.

1. ✅ The opening headache, and timeouts
2. ✅ Retries, exponential backoff, and jitter
3. ✅ Circuit breakers and bulkheads
4. ✅ Fallbacks and graceful degradation
5. ✅ Redundancy, failover, multi-AZ and multi-region design
6. ✅ Health checks and heartbeats
7. ✅ Idempotency and the exactly-once illusion
8. ✅ Dead letter queues
9. ✅ Chaos and failure-mode thinking
10. ✅ Takeaway

---

## 1. The Opening Headache, and Timeouts

It is 9:02 on the morning of a big sale. The checkout page has worked flawlessly for months, and then the payment provider has a bad minute. It does not crash. It does not return an error. It simply stops answering, the way a phone line goes quiet when the person on the other end walks off mid-sentence.

Within seconds your own site is down, and not just checkout. The product pages are down. The login page is down. Nobody touched any of that code. So how did one slow outside service take everything with it?

The answer is hiding in how your servers are built. Engineers call any service your code relies on a **dependency**, and the payment provider is one of yours. Each of your servers has a fixed number of **workers**, which are threads (independent strands of execution inside one program), and let's say ten. A worker handles one request at a time. When a worker calls the payment service and the payment service says nothing, that worker waits. And waits. The next request grabs another worker, which also waits. After a handful of requests, all ten workers are sitting on the phone listening to silence, and a request for the home page finds nobody left to serve it.

```text
 worker pool: 10 workers, all stuck on the payment call

 [W1][W2][W3][W4][W5][W6][W7][W8][W9][W10]
  |   |   |   |   |   |   |   |   |   |
  +---+---+---+---+---+---+---+---+---+--> payment (silent)

 home page request arrives: no free worker, so it queues
```

This is the shape of most outages in connected systems. A failure that should have stayed local spreads because everything shares a finite pool of something: threads, connections, memory. The rest of this chapter is a toolkit for stopping that spread, and we start with the simplest tool, the one people most often forget.

### Silence is worse than an error

A **timeout** is a limit on how long you are willing to wait. When the limit passes, you stop waiting, give up on that attempt, and move on.

Think about the ways a call to another service can end. It can answer with a result, and you are happy. It can answer with an error, and you are unhappy but informed within milliseconds. A machine that is switched off, or a program that is not listening, usually refuses your connection on the spot, which is also a fast, clear answer. The bad ending is silence: the service is up but stuck, or the network is quietly dropping your messages. You learn nothing, and the only thing between you and waiting forever is whether somebody wrote a timeout.

There is a piece of arithmetic that shows how quickly silence gets out of hand. A request's **latency** is how long it takes from start to finish. **Little's law** says that the average number of requests in the system equals the arrival rate multiplied by the average time each one spends there. Suppose 50 requests per second arrive and each normally has a latency of 100 milliseconds. Then about 50 × 0.1 = 5 requests are in flight at any moment, and ten workers are plenty. Now the payment service goes silent and your code has a 30-second timeout. Each request lingers for 30 seconds, so 50 × 30 = 1,500 requests want to be in flight at once. You have ten workers, and at 50 arrivals a second they are all taken within the first fifth of a second.

So the *length* of the timeout matters as much as having one. A 30-second timeout on a call that normally takes 100 ms is not a safety net; it is a delay before the same disaster.

### Not all waiting is the same waiting

When code talks over a network, it may be waiting for several different things, and a good **client** (whatever is making the call, whether a browser or another service) lets you set a limit on each.

A **connect timeout** limits how long to wait while setting up the connection in the first place. If the machine is unreachable, you want to find out in a second or two, not in two minutes. A **read timeout** limits how long to wait for the next piece of the response once the connection exists, and it is the one that rescues you from the silent payment service above. A **total deadline** limits the entire operation from start to finish, which matters because a server that dribbles out one byte every few seconds can satisfy a read timeout forever while taking ten minutes to finish.

Here is the smallest possible demonstration. The code starts a fake payment service that accepts connections and then never replies, and calls it with a half-second read limit:

```python
import socket

def call(timeout):
    s = socket.create_connection(("127.0.0.1", port), timeout=1)  # connect limit
    s.settimeout(timeout)                                         # read limit
    s.sendall(b"PAY\n")
    return s.recv(10)
```

Run against the silent server, this raised a timeout after 0.50 seconds, exactly as asked. That sounds trivial, yet a surprising number of libraries do not do it by default. The documentation of Python's popular `requests` library says it plainly: if no timeout is specified, requests do not time out. Every call made without one is a worker you have agreed to lose.

### Watching the pool drain, and recover

Now to connect the timeout to the worker pool from the opening story. The experiment fired 30 requests at the silent service from a pool of 10 workers. Each worker is stuck for as long as the timeout lasts, so the 30 requests run in three rounds of 10:

```text
 30 requests, 10 workers, dependency hung

 timeout 0.5 s: |r1|r2|r3|               total ~ 1.5 s
 timeout 2.0 s: |--r1--|--r2--|--r3--|   total ~ 6.0 s
```

The measured totals were 1.5 seconds and 6.0 seconds, which is just rounds multiplied by timeout. If the dependency stays hung, the shorter timeout does not make the requests succeed. It does something more useful: it hands the workers back four times faster, so the healthy parts of your site keep getting served while the sick part fails quickly and visibly.

### Choosing a number

What should the timeout be? Amazon's engineers, in their published guidance on timeouts and retries, describe a method that starts from data. Look at how long the dependency takes when it is behaving, and decide what fraction of calls you are willing to cut off wrongly. Say you accept 0.1 percent. Then you set the timeout at the matching **percentile**, which is the latency that a given share of calls beat. The 99.9th percentile (written p99.9) is the latency that 999 of every 1,000 calls come in under. Too tight and you abandon calls that were about to succeed; too loose and you are back to the drained pool.

The same guidance includes a lesson that catches people out. One Amazon team picked a 20 millisecond timeout from the data, and it kept failing, because the first call to a dependency also had to open a brand-new connection, which took longer than 20 ms. Their fix was to open the connections when the process starts, before it accepts traffic. The latency data you measure and the latency a freshly started server sees are not always the same thing.

Real requests often pass through a chain of services, and each service-to-service call in that chain is a **hop**. Timeouts have to be coordinated along the chain. If the user's browser gives up after two seconds, it is wasteful for a service three hops down to keep working for ten. The fix is a **deadline**: an absolute point in time by which the whole request must finish, passed along with the request so every hop knows how much budget remains. Here the **gateway** is the front-door service that receives outside traffic and forwards it inward:

```text
 user's deadline: 2000 ms from the start
 |-------------------------------------------------|
 gateway  |---------- 1800 ms ------------------|
 orders         |-------- 1200 ms ---------|
 payment             |----- 800 ms -----|
```

Each layer sets its limit a bit below the one above it, so the inner call gives up *first* and the outer layer still has time to react: retry, use a substitute, or return a clean error. If the order were reversed, the outer layer would time out first and never learn what the inner one was doing.

### Two misconceptions

The first is that a timeout means the other side stopped working. It does not. When you give up on the payment service after one second, the payment service may be about to charge the card. Your timeout only ends *your wait*; it does not cancel work already in progress on the far side. After a timeout you are in the uncomfortable state of not knowing whether the operation happened, and that single fact is the seed of two later sections: retries (is it safe to try again?) and idempotency, the property of an operation that is harmless to repeat.

The second is that timeouts fix overload. They do not. They cap how long a single request can hold resources, which prevents the slow bleed, but they say nothing about what to do next, and the obvious next move, trying again, is one of the easiest ways to turn a small problem into a large one.

---

## 2. Retries, Exponential Backoff, and Jitter

The payment service has a rough three seconds, then recovers. During those three seconds a thousand of your users hit "Pay", and nearly every one of them got a timeout. Your client code, being sensible, tries again. So does everyone else's. The service finally wakes up, healthy and ready to work, and is met by a thousand requests landing in the same instant. It falls over again. The recovery was real; the retries killed it.

Retrying is a good instinct with a nasty failure mode, and the whole craft is in *how* you retry. Three questions decide it: should this failure be retried at all, how long should the wait be, and how do we stop a crowd from retrying in step?

### Which failures deserve a second try

Web services report how a request went with an **HTTP status code**, a three-digit number in the response. Codes starting with 4 (the 4xx family) say the request itself was at fault: 400 means it was malformed, 401 means your credentials were missing or wrong, 404 means the thing does not exist. Codes starting with 5 (the 5xx family) say the server had the problem, and 503 means "service unavailable", usually because it is overloaded or restarting. A related code, 429, means "too many requests": you are being told to slow down.

Some failures are momentary: a dropped connection, a timeout, a 503. Ask again a moment later and the answer may well be different. We call these **transient** failures. Others are **permanent**, and a 400, 401 or 404 is the classic case. Sending the identical request again will fetch the identical refusal, only slower. A retry loop should be picky and retry only what has a chance of changing.

There is a second filter, and it is the dangerous one. A timeout, remember, does not tell you the operation failed, only that you stopped waiting. Retrying a *read* is harmless. Retrying "charge this card" might charge it twice. Amazon's guidance says the same thing in its own way: retrying an operation with side effects is only safe when the operation is idempotent. For now we simply flag the problem; section 7 is where we make retries safe.

### Waiting longer each time

If the first retry fails, the problem is probably not a one-off, and trying again in ten milliseconds is just noise. A better habit is to let the wait grow. **Exponential backoff** doubles the delay after each failed attempt: 100 ms, then 200, then 400, and so on, usually with a ceiling so the wait never becomes absurd.

```text
 attempt   wait before next try   (base 100 ms, cap 5 s)
    1            100 ms
    2            200 ms
    3            400 ms
    4            800 ms
    5          1,600 ms
    6          3,200 ms
    7          5,000 ms   <- doubling gives 6,400; cap wins
```

This gives a struggling service room to breathe, since the load from any one client falls off quickly, and it gives short blips a chance to heal before you give up.

### The flaw in plain backoff

Now return to the thousand clients. They all failed at the same moment, so they all wait 100 ms and retry together. They fail together again, all wait 200 ms, and retry together again. This is **lockstep**: many clients doing the same thing at the same instants. Backoff has spaced out each client's own attempts but has done nothing about the fact that the crowd is marching in step, so the load arrives as sharp spikes, each as tall as the whole crowd.

The cure is almost embarrassingly simple: **jitter**, which means adding randomness to the wait. In the version called *full jitter*, the client does not sleep for the backoff value itself; it sleeps for a random time between zero and that value. Each client picks its own number, so the crowd smears across the interval instead of moving as one block.

```text
 no jitter: everyone retries at the same instants
 time -->  0  .1   .3    .7      1.5
           ##  ##   ##    ##      ##   (1000 per spike)

 full jitter: the same retries smeared across the interval
 time -->  0 ......................................
           ## ..:.::.:.:.:..:.::.:.:..  (a few per tick)
```

The code is a few lines:

```python
import random, time

def call_with_retries(fn, max_wait_total=20, base=0.1, cap=5.0):
    start, attempt = time.monotonic(), 0
    while True:
        try:
            return fn()
        except TransientError:
            ceiling = min(cap, base * 2 ** attempt)
            pause = random.uniform(0, ceiling)          # full jitter
            if time.monotonic() - start + pause > max_wait_total:
                raise                                   # out of patience
            time.sleep(pause)
            attempt += 1
```

I ran this with a fake clock and a stand-in `TransientError`. Against a function that fails four times and then succeeds, it returned on the fifth attempt after pauses of 0.02, 0.11, 0.15 and 0.48 seconds. Against one that never recovers, it gave up at 19.8 seconds after 13 attempts, just inside the 20-second limit. Notice that the loop quits based on *total elapsed time*, not on a count of attempts. That ties back to the deadline idea from section 1: a retry loop that outlives the user's patience is serving nobody.

### Watching it happen

To see the effect rather than take it on faith, I simulated 1,000 clients that all fail at time zero against a server that is down until t = 1 second and afterwards can serve 10 requests per 10 ms (1,000 per second). Each client gives up after 20 seconds. Three strategies, same crowd, one run with the random seed fixed so a rerun gives the same numbers:

| Strategy | Clients served | Total attempts | Peak requests per 10 ms after recovery | Last success |
|---|---|---|---|---|
| Retry immediately (every 10 ms) | 1,000 | 150,500 | 1,000 | 1.99 s |
| Exponential backoff, no jitter | 50 | 8,900 | 1,000 | 16.30 s |
| Exponential backoff, full jitter | 1,000 | 6,079 | 21 | 5.36 s |

Plain backoff is the surprise. It sent far fewer requests than the immediate strategy, yet served only 50 of 1,000 clients in 20 seconds. The reason is the lockstep. Each spike delivers all 1,000 requests inside one 10 ms window, the server can answer 10, and the other 990 are told to wait for the next spike. Every spike clears about ten clients, and the spikes get further and further apart.

Full jitter served everyone, finished in about five seconds, and peaked at 21 requests per 10 ms after recovery, close to what the server can actually digest. It also used the fewest attempts of the three.

A caution about the first row. In this toy the server never gets *slower* under load, so hammering it every 10 ms eventually works: the clients keep knocking until the door opens, at a cost of about 150 attempts each. A real server drowning in 150,000 requests would spend its effort rejecting them, and might never recover. The simulation shows the waste of the immediate strategy, but not the damage.

### Retries multiply as they cross layers

Retry logic tends to appear at several levels of a system at once: in the browser, in the gateway, in the orders service, in the payment client. Each layer is well-meaning and each tries three times. The arithmetic is unforgiving:

```text
 client --3x--> gateway --3x--> orders --3x--> payment

 one user click  ->  3 x 3 x 3 = 27 attempts at payment
```

A service that is limping at normal load faces 27 times as much traffic exactly when it can least cope. Amazon's guidance runs the same sum for a stack five layers deep with three tries at each layer, and gets 243 times the load on the database at the bottom. Their advice is to retry at one point in the stack and let the layers above fail fast. They add a second warning: retries are selfish, spending extra server time to raise one client's chance of success, which is harmless when failures are rare and harmful during overload, because the extra load can keep a service down after the original fault is gone.

A second defence is a **retry budget**: a rule such as "retries may add at most 10% to the normal request volume." Once a client has used up its budget, further failures are reported without another try. A budget turns "retry everything" into "retry a little", which is the difference between a safety net and a battering ram.

### A real outage that behaved like a retry storm

In September 2010, Facebook was down or unreachable for many users for about two and a half hours. Their engineering team's own write-up says the trigger was a change to a configuration value that the automated checking system then judged invalid. Every client that saw the invalid value tried to repair it by querying a database cluster, and the cluster was soon taking hundreds of thousands of queries a second. Worse, clients treated errors from the overloaded databases as further invalid values, deleted the matching cache entries, and generated still more queries. The write-up describes it as a feedback loop that did not allow the databases to recover, even after the original configuration problem was fixed.

The only way out was to stop all traffic to the database cluster, which meant turning the site off, and then to let people back on slowly once the databases had recovered. It is the same story as our thousand clients, played out at a scale where the crowd cannot be talked down: failures prompted more requests, more requests caused more failures, and the system could not climb out on its own.

### Listening to the server

If the server knows when it will be ready, it can say so. A response can carry a **header**, a labelled note attached alongside the main content, and a 503 or 429 may include one called `Retry-After` giving a number of seconds or a date. A well-behaved client waits at least that long, instead of consulting its own backoff schedule, because the server has better information than your guess.

Retries help with failures that are brief and fix nothing that is truly broken; against a dependency that is down for ten minutes, a retry loop is just a slower way to fail, so what we need next is a way for a client to remember that trying is pointless and stop, which is the job of the circuit breaker in section 3.

---

## 3. Circuit Breakers and Bulkheads

Timeouts cap how long one call can hang. Backoff and jitter keep retries from stampeding. Yet a gap remains. If the payment service is truly down for ten minutes, a client armed with both tools will still dial it, wait out the timeout, back off, dial it again, and repeat, holding workers hostage the whole time. Every one of those calls is doomed, and everyone can see that except the code making them.

What the client lacks is memory. After enough failures in a row it should conclude "this is broken right now" and stop asking, at least for a while.

### The circuit breaker

Your house has a device that does exactly this. When a fault sends too much current through the wiring, the breaker in the fuse box trips and cuts the circuit, because letting the wires heat up is worse than losing the lights. Once the fault is fixed, someone flips the switch back.

A software **circuit breaker** wraps calls to a dependency and watches how they go. While things work, it stays out of the way. When failures pile up, it "trips" and starts refusing calls immediately, without ever touching the dependency. That quick refusal is called **failing fast**, and it is the entire point: an instant error costs almost nothing, whereas a call that waits out a timeout costs a worker for seconds.

A breaker that only ever tripped would be useless, because nobody would find out when the dependency came back. So it has three states:

```text
              5 failures in a row
     +-----------------------------------+
     |                                   v
 +--------+                          +--------+
 | CLOSED |                          |  OPEN  |
 +--------+                          +--------+
     ^                                   |
     |  probe succeeds                   | cooldown over
     |                                   v
     |                            +-------------+
     +----------------------------|  HALF-OPEN  |
                                  +-------------+
                                         |
                              probe fails --> back to OPEN
```

*Closed* is normal operation: calls flow through, and failures are counted. *Open* means the breaker has tripped, and every call is rejected on the spot. After a **cooldown** (say, ten seconds) the breaker moves to *half-open* and lets a single **probe** call through. If the probe works, the dependency has recovered and the breaker closes. If it fails, the breaker opens again and the cooldown restarts.

The code is short enough to hold in your head:

```python
class CircuitOpen(Exception): pass

class Breaker:
    def __init__(self, threshold, cooldown, clock):
        self.threshold, self.cooldown, self.clock = threshold, cooldown, clock
        self.state, self.fails, self.opened_at = "closed", 0, 0.0

    def call(self, fn):
        if self.state == "open":
            if self.clock() - self.opened_at >= self.cooldown:
                self.state = "half-open"          # allow one probe
            else:
                raise CircuitOpen()               # fail fast
        try:
            result = fn()
        except Exception:
            self.fails += 1
            if self.state == "half-open" or self.fails >= self.threshold:
                self.state, self.opened_at = "open", self.clock()
            raise
        self.fails, self.state = 0, "closed"
        return result
```

### Watching one trip

To see it in motion, the experiment used a fake clock and a dependency that is dead from t = 0 to t = 25 seconds and healthy afterwards. Two requests arrive every second. The breaker trips after 5 consecutive failures and cools down for 10 seconds. A failed call costs a worker half a second, the timeout. Here is the story it told:

| Time (s) | What happened |
|---|---|
| 0 to 2 | Five calls time out. The fifth one trips the breaker. |
| 2.5 to 11.5 | Every call is rejected instantly. The dependency is left alone. |
| 12 | Cooldown over. One probe goes out and fails. Breaker reopens. |
| 12.5 to 21.5 | Rejected instantly again. |
| 22 | Second probe, fails again. |
| 22.5 to 31.5 | Rejected. (The dependency actually recovered at t = 25.) |
| 32 | Third probe succeeds. Breaker closes. Normal traffic resumes. |

During the 25 dead seconds, 50 calls arrived. Without a breaker, all 50 would have gone out and waited for their timeouts, about 25 worker-seconds of stuck workers. With the breaker, only 7 reached the dependency (five to trip it, plus two failed probes), costing about 3.5 worker-seconds, and the other 43 were refused immediately.

The table also reveals the price. The dependency came back at 25 seconds, but the breaker did not notice until its next probe at 32, so 14 perfectly serviceable calls were refused in that window. Shortening the cooldown narrows the gap but sends more probes at a service that may be fragile. The cooldown is a dial between "slow to forgive" and "pokes the patient too often", and neither end is free.

### Details that trip people up

What counts as a failure is a decision, and it matters. Timeouts, refused connections and 5xx responses say the dependency is unhealthy. A 400 or 404 says your *request* was bad, and a flood of those should not trip a breaker on a healthy service.

The simple "N failures in a row" rule above is easy to understand but twitchy. A sturdier design watches the failure *rate* over a **sliding window**, which means looking only at the most recent stretch of calls (the last 20, or the last 30 seconds) and forgetting older ones as new ones arrive. A rule such as "trip if more than half of the last 20 calls failed" will not trip on three unlucky calls in a quiet period.

Also, each server running your code typically keeps its own breaker, so one instance may trip while its neighbour is still closed. That is usually fine, even healthy, since each learns from its own experience.

### The bulkhead

A circuit breaker handles a dependency that has *failed*. It does less for one that is merely *slow*, and nothing at all for the damage done in the moments before it trips. For that we turn to another idea borrowed from physical engineering.

Ships are divided into watertight compartments called bulkheads. If the hull is breached, water floods one compartment instead of the whole vessel, and the ship stays afloat. The software version applies the same logic to shared resources: give each dependency its own compartment, a separate pool of workers or connections or a cap on concurrent calls, and a flood in one cannot drain what the others need. (A **connection pool** is a set of already-open connections that code borrows and returns, so it need not set up a new one every time.)

Recall the opening of this chapter, where ten workers were shared by everything and a silent payment service ate them all. The following experiment recreates that. Dependency A hangs for a full second per call; dependency B answers in 10 milliseconds. A request arrives every 20 ms, alternating between the two, 100 requests in all. First with all 10 workers shared, then split into a pool of 4 for A and 6 for B:

```text
 shared pool (10)              separate pools
 +-------------------+         +--------+  +------------+
 | A A A A A A A A B |         | A A A A|  | B B B B B B|
 +-------------------+         +--------+  +------------+
  B waits behind A               A can only hurt itself
```

| Setup | B's mean latency | B's 95th percentile | B's worst |
|---|---|---|---|
| Shared pool of 10 | 1.29 s | 2.45 s | 3.05 s |
| Separate pools (4 for A, 6 for B) | 0.01 s | 0.01 s | 0.01 s |

B did nothing wrong. It is a 10 ms call. Yet in the shared pool its users waited more than a second on average because A's hung requests had hogged every worker. With separate pools, B was entirely unaffected. This was a single run using real threads, with sleeps standing in for the two dependencies, so the exact latencies will vary a little from run to run; the gap between them will not.

There is an honest wrinkle, though. In the separate setup, A's own requests piled up behind its four workers: 50 requests of one second each over four workers takes over twelve seconds to drain. The bulkhead contained the damage but did not cure A. Real bulkheads therefore cap the queue as well, and reject extra work immediately instead of letting it wait. A bulkhead and a circuit breaker make a natural pair, since the breaker stops sending doomed calls and the bulkhead limits the harm from anything that still gets through.

### Sizing a compartment

The tool for sizing is Little's law again. If a dependency typically receives 20 requests per second and each takes 100 ms, then about 20 × 0.1 = 2 calls are in flight on average. A compartment of 5 or 6 gives comfortable headroom for bursts without letting a hung dependency grab the entire pool. The aim is to make each compartment small enough that its worst day cannot sink the ship, and large enough to handle its normal day.

Bulkheads come in several sizes. A **semaphore**, which is just a counter that hands out a fixed number of permits so that no more than that many calls can be in flight, is the lightest. Separate thread or connection pools are the next step. Beyond that, you can split by importance (checkout gets its own workers, the recommendations widget does not), by **tenant** (one customer or organization sharing your system, so one noisy tenant cannot starve the others), or by whole machines and deployments.

### How Netflix packaged it

The two ideas ended up together in one of the most widely copied libraries in this area. Netflix built Hystrix to wrap calls to remote systems so that one failing dependency could not cascade. Its own README lists the ingredients we have just met: thread and semaphore isolation, circuit breakers, fail fast with rapid recovery, and fallbacks. The same README now says the project is in maintenance mode, with 1.5.18 as the last release, and that Netflix uses and recommends a newer library called resilience4j for new work. The patterns outlived the library, which is a good sign that they are the part worth learning.

### Four tools, four jobs

Each protection limits something different, which is why they are used together and not as substitutes:

| Tool | What it limits | Question it answers |
|---|---|---|
| Timeout | How long one call may take | "How long do I wait?" |
| Retry with backoff and jitter | How often and how fast I try again | "Should I ask again, and when?" |
| Circuit breaker | Whether I call at all | "Is it even worth trying right now?" |
| Bulkhead | How much of my capacity one dependency can use | "How far can this problem spread?" |

When the breaker is open and a user is waiting for a response, the code still has to answer *something*, and a good substitute is often better than an error page, which is where section 4 picks up.

---

## 4. Fallbacks and Graceful Degradation

Forty minutes into the sale, the recommendations service dies. That is the "customers also bought" strip at the bottom of every product page. Your page code asks for it, and the timeout from section 1 fires right on schedule. The retry from section 2 backs off politely and fails. The breaker from section 3 trips. Every protection works exactly as designed, and then the page does the only thing it knows how to do with a failure: it returns an error screen.

Think about what was on that page. The photo, the price, the description and the Buy button were all healthy. A strip of suggestions, the least important thing on the screen, has taken the whole page down with it.

The tools so far all answer the question "when do I stop waiting?" None of them says what to do *instead*. That is this section's job.

### Hard and soft dependencies

Look at every service a page calls and ask a blunt question: if this one vanished, would the page still be worth showing? Without the product database there is no product, so there is no page. Without the recommendations service there is a page with a gap in it. Engineers call the first kind a **hard dependency** and the second a **soft dependency**, and a large part of resilience work is turning hard ones into soft ones. AWS's well-architected guidance describes the same idea: decide the core function, and let everything else fail without taking the core down.

Notice that the answer is a business decision as much as a technical one. Nothing in the code tells you whether a missing price is acceptable, and nothing should be allowed to guess.

### Fallbacks and degradation

A **fallback** is the substitute answer your code gives when the real one is unavailable. **Graceful degradation** is the larger goal that a collection of fallbacks serves: when parts fail, the system delivers a reduced version of itself instead of nothing. The first is a mechanism for one call, the second is what the whole screen looks like after several fallbacks have fired.

Netflix's Hystrix library, which we met in section 3, treats the fallback as one place where every earlier failure ends up. Its documentation says the fallback runs when the call fails, when it times out, when the thread pool or semaphore rejects it, and when the circuit breaker refuses it. Sections 1 to 3 are the ways of noticing trouble; the fallback is the single answer to all of them. The same documentation lists the kinds of substitute it expects people to write:

| Kind | Example | Watch out for |
|---|---|---|
| Leave it out | Hide the recommendations strip | The page may look broken if nothing explains the gap |
| Static default | Show the same bestsellers list to everyone | It is generic, and goes out of date unless someone updates it |
| Stale copy | Show the last recommendations this user saw | A **cache** (a quick-access store of recent answers kept near the code) can be out of date, which engineers call **stale** |
| Second source | Ask a simpler, slower backup service | The backup can fail, or be overwhelmed, in its own way |

### At the whiteboard: a fallback chain

The smallest useful version tries the real service, then the stale copy, then the static default, and reports which one it used:

```python
import concurrent.futures as cf

last_good = {}                      # most recent successful answers
DEFAULT = ["bestsellers"]           # static list, same for everyone
pool = cf.ThreadPoolExecutor(4)     # shared pool for the calls

def recommendations(user, fetch, timeout=0.2):
    try:
        items = pool.submit(fetch, user).result(timeout=timeout)
        last_good[user] = items
        return items, "live"
    except Exception:
        if user in last_good:
            return last_good[user], "stale"
        return DEFAULT, "default"
```

I ran it against a stand-in service that hangs for a full second. A user who had been served before ("ana") got her stale list back in 0.2 seconds, and a first-time user ("ben") got the default list in 0.2 seconds. Both answers arrived at the speed of the timeout, not the speed of the hang.

My first draft of this snippet created its thread pool inside a `with` block, and the page still took a full second even though the timeout had fired at 0.2. Leaving a `with` block waits for the hung call to finish. The wait you set and the wait you get are not always the same thing, which is the first misconception worth carrying around: a fallback is only as fast as the code that decides to use it.

The returned label (`live`, `stale`, `default`) is not decoration. It lets the page tell the user "showing popular items right now" and, more usefully, lets your monitoring count how often the fallback fires. A fallback that silently covers a problem for three weeks is a problem you have lost track of.

Two more habits keep this honest. Do not put a fallback on a *write*. If "charge this card" fails, the caller needs to know it failed, and a cheerful default would only hide a real problem. And decide deliberately which data may be stale. A recommendations strip from yesterday is harmless; a price from yesterday at checkout is a legal complaint waiting to happen.

### When the fallback is the outage

Everything above makes fallbacks sound like free insurance. They are not, and Amazon has written about the reason in its own engineering library. Their article on avoiding fallback describes an outage around 2001: a cache of shipping speeds failed, and the web servers fell back to asking the supply chain database directly. The database could not take the load, locked up, and the failure took down the website and disrupted fulfilment centres around the world. In the article's words, the fallback made things worse than having no fallback at all.

Amazon's broader argument is that a fallback is code that runs only when things are going badly, so it is rarely exercised, hard to test, and likely to hide bugs for months. It adds a separate *mode* the system enters only in its most chaotic moments.

The failure shape is easy to reproduce, so I simulated it. A database can answer 100 queries per second. A cache normally absorbs most reads, so only 5% of the 1,000 requests per second reach the database, which is 50 per second:

```text
 healthy:
   web --> cache --(5% miss)--> DB   DB sees 50/s (can do 100)

 cache down, fallback = "ask the DB directly":
   web -----------------------> DB   DB sees 1,000/s (max 100)
```

The cache fails at t = 5 seconds and returns at t = 15. A user gives up after one second, but, as section 1 taught us, the database still works through every abandoned request in its queue. Two designs, same outage:

| | No fallback (fail fast) | Fallback to the database |
|---|---|---|
| Requests answered in time during the outage | 0% | 1% |
| Database-bound requests answered in the 30 s after the cache returns | not applicable, no queue | 0% |
| Time until the database was healthy again | immediately | 179 s |

The fallback bought one request in a hundred, and then it cost three minutes of recovery. During the ten-second outage about 9,000 requests piled up in the database's queue, and the database kept working through them for minutes after the cache came back, since the users who sent them had long since gone. The simulation is deliberately simple (one first-come first-served queue, no randomness, a single run), so the 179 seconds is not a prediction for your system. The shape is the point: a fallback that moves load onto something weaker turns a short failure into a long one.

### What makes a fallback safe

Amazon's remedies line up with what the experiment suggests. Make the fallback much simpler than the primary path, and above all make sure it does not lean on the thing that is already struggling. A static default asks nothing of anyone, so it is safe; "go ask the database" asks for exactly what the database cannot give. Where you can, make the second path an everyday path instead of an emergency one, so it is exercised constantly and cannot rot. Pushing data to where it will be needed ahead of time, instead of fetching it during the failure, achieves the same thing: the answer is already there when the dependency dies.

And when a fallback must exist, test it on purpose, with the dependency actually broken, because the first time it runs should not be in the middle of a sale. Section 9 returns to deliberately breaking things.

Running two paths all the time, so that losing one is unremarkable, has its own name and its own engineering, and that is where section 5 begins.

---

## 5. Redundancy, Failover, Multi-AZ and Multi-Region Design

A small company does the sensible thing and runs two web servers behind its load balancer, so that if one dies the other carries on. Months later a power fault hits the rack (the metal cabinet that holds servers) both machines happen to sit in, and the site goes dark. Two servers, zero service. The engineers stare at the diagram. It says "redundant" right there.

What went wrong is not that they bought too few machines. It is that the two machines shared a fate. Everything in this section is about the difference between having two of something and having two of something that can fail separately.

### Having a spare, and what counts as one

**Availability** is the share of time a system is working, usually quoted in "nines": 99.9% is three nines, which allows about 526 minutes of downtime a year, or roughly nine hours. **Redundancy** means keeping more than one copy of something so the loss of one is survivable. A **single point of failure** is any one component whose death takes the whole system with it, and hunting for those is most of the job.

A **fault domain** is a group of things that fail together: the machines on one rack, the racks sharing one power feed, the data centers in one city. Redundancy only counts when the copies sit in *different* fault domains. Two servers in one rack are one fault domain wearing two hats.

When one copy does die, **failover** is the act of shifting its work to a survivor. Two common shapes exist, and they are easy to mix up:

| | Active-passive | Active-active |
|---|---|---|
| Who serves traffic | One copy serves; the spare waits | Every copy serves at once |
| When one dies | The spare must be noticed, woken and given the traffic | The survivors simply get a bigger share |
| Spare is tested by | Rarely, only in a failover | Constantly, since it is doing real work |
| Cost | You pay for idle capacity | You pay for headroom, as the next part shows |

The cloud gives these ideas physical names. An **Availability Zone**, or AZ, is AWS's term for one or more data centers with independent power, networking and connectivity inside a **Region**, which is a geographic area containing several zones. AWS describes zones as up to about 60 miles (100 km) apart, far enough that a fire or a power failure should not hit two at once, and close enough that data can be copied between them in single-digit milliseconds. Other cloud providers have the same idea under similar names.

### At the whiteboard: the arithmetic of two

Begin with a toy. One server is up 99.9% of the time. If a second, independent copy exists, the service is down only when *both* are down at once, which has probability 0.001 × 0.001 = one in a million. Availability jumps from three nines to six.

I checked that with a simulation of five million independent minutes, and it matched (99.99988% against the exact 99.9999%). In downtime terms, a year of one server is about 526 minutes, and a year of two independent servers is about half a minute.

Now the catch, which is the whole story of the opening. Put both servers behind one load balancer, one database, or one deployment pipeline, and suppose that shared piece is also 99.9% available. The service now needs the shared piece *and* at least one server, so availability is 0.999 × 0.999999 ≈ 99.8999%, which comes out to 526 minutes a year again, the same as having no redundancy at all. The simulation agreed. The copies are impeccable and the shared part is the ceiling. The redundancy was real and it bought nothing, because it sat below the weakest link.

```text
 two servers, one shared piece: availability is capped by it

   server A --+
              +--> shared database (99.9%) --> still 99.9%
   server B --+
```

This is the same shape as the bulkhead lesson in section 3, seen from the other side. Bulkheads stop one failure from reaching everything; redundancy stops one failure from being fatal; both require that things do not share a fate. So draw the diagram, then put a finger on every box and ask what else it depends on, including things that do not appear in the diagram, such as the power feed, the configuration file, or the bad release you deploy to both copies at once.

### How much spare is enough

When copies are spread over zones, the survivors have to absorb the load of the dead. Take three zones. If one is lost, the remaining two now carry everything, so each must be able to handle half the total load instead of a third. The general rule for surviving the loss of one of N zones is that you must provision (set aside and keep ready) N ÷ (N − 1) times your normal load:

| Zones | Capacity you must provision (× load) | Extra paid |
|---|---|---|
| 2 | 2.00 | 100% |
| 3 | 1.50 | 50% |
| 4 | 1.33 | 33% |
| 5 | 1.25 | 25% |

More zones means less waste per zone, though more to operate. The arithmetic also shows how fragile "just enough" is. With load at 1,000 requests per second, three zones each able to handle 400 serve only 800 once one is lost, which means 80% of users get an answer and 20% do not. Three zones of 500 serve all of it. Two zones of 500 manage only half.

Amazon's engineers take this one step further, and it is a clever point. The tempting plan is to let an automatic scaler launch replacement servers when a zone dies. But launching servers is itself a call to the cloud's **control plane**, the management machinery that creates and changes resources, as opposed to the **data plane**, the part that carries real traffic. Recovery that depends on the control plane works only if the control plane is healthy, and a bad day for one is often a bad day for the other. So AWS's guidance on *static stability* is to pre-provision the extra capacity in the other zones before anything fails. You pay for the spare ahead of time, and in return recovery needs nothing to happen at all. In the guidance's own example, a service across three zones that loses one zone loses a third of its capacity, and the cure is spare servers already running in the other two, not new ones being ordered mid-crisis.

### Failover is not instant

Spare capacity is only half of it. Someone or something has to notice the death. Suppose traffic is 100 requests per second, a server dies at t = 10, and a health check (a periodic "are you alive?" probe, which gets its own section next) needs 6 seconds of silence before it declares the server dead. In an active-passive setup the spare then needs 4 seconds to warm up before it can serve. I counted failed requests for three arrangements:

| Arrangement | Failed requests |
|---|---|
| Active-passive (6 s to detect + 4 s to warm up) | 1,000 |
| Active-active, requests dealt out in turn, no retries | 300 |
| Active-active with one retry on the other node | 0 |

The passive design loses ten seconds of traffic entirely. The active-active design loses only the requests that happened to be dealt to the dead node during the six seconds of denial, which is half of them. Add the retry from section 2, and users never see a failure at all, at the price of 300 extra attempts. The numbers are from a per-request count with these assumptions, so they will differ for your timings, but the relationship holds: failover time is detection time plus switching time, and every second of it is lost traffic unless something else covers for it.

### One machine, one zone, or one whole Region?

Zones protect against a data center having a bad day. A whole Region can fail too, and the difference matters, so look at a real case.

On the night of 19 October 2025, AWS's US-East-1 Region in northern Virginia had a long outage. By AWS's own account, the DNS record for the regional endpoint of its DynamoDB database service (the address programs use to reach it) ended up empty. **DNS** is the internet's phone book, the system that turns a name like a database's address into the numbers a computer connects to, and with the entry empty, programs could no longer find the database. The cause, according to the post-event summary, was a latent race condition, meaning a dormant bug whose outcome depends on the unlucky timing of two things happening at once. Two automated systems that update those records collided: a delayed update overwrote a newer one, and the cleanup that followed deleted the older plan, leaving the record empty. DynamoDB was impaired from 11:48 PM on 19 October until about 2:40 AM on 20 October, and the knock-on effects, from new servers struggling to launch to load balancers pulling capacity out after failed health checks, lasted until mid-afternoon (Pacific time) that day.

Look at what kind of failure that was. The broken thing was the Region's own endpoint, not a zone. A service spread across every zone in the Region was not protected from it, because the thing everything depended on was shared by all of them. And notice the launch problems: for hours, new servers could not start properly, which is exactly when the "scale up when something fails" approach from the previous part would have been stuck waiting.

So when is going beyond one Region worth it? AWS's own guidance says that the availability goals for most workloads can be met by using several zones in one Region, and that multi-Region designs are for extreme availability needs, regulatory requirements, or extra backup safety. The reason is cost and complexity, and part of that is about how data is copied. **Synchronous replication** means the copy is written before the original write is confirmed, so nothing is lost but each write waits for the copy; it suits zones a few milliseconds apart. **Asynchronous replication** confirms the write first and copies later, which is fast but means the copy trails behind. Between Regions, replication is typically asynchronous, so if a Region dies suddenly, the most recent writes may not have arrived anywhere else. Engineers give names to this trade-off: the **recovery point objective** is how much recent data you can afford to lose, and the **recovery time objective** is how long you can afford to be down. A design that cannot say both numbers out loud has not finished deciding.

### Misconceptions worth knowing

"We have two, so we are redundant" fails when the two share a fate, as in the opening. "Failover happens instantly" ignores detection and switching time. "The spare is free" ignores the capacity table. And "multi-Region is multi-AZ made bigger" ignores that data now travels over long, slow links where it can be lost in flight, and that every part of the system, including the runbook (the step-by-step recovery instructions people follow), must now work in both places.

A practical default follows. Spread across at least three zones, keep enough spare to lose one without scaling up, make the spare do real work so it stays tested, and move to several Regions only when a stated requirement demands it. One more thing deserves attention: the same October incident also saw AWS switch off automatic health-check failover on one of its load balancers for several hours, because health-check failures were causing capacity to be removed. The mechanism that decides when to fail over is itself something that can fail, and it is where section 6 begins.

---

## 6. Health Checks and Heartbeats

How does a load balancer know a server has died? The machine cannot tell it. A dead machine says nothing, and unfortunately a slow network says nothing too, and so does a server that is alive but stuck. Every failover mechanism in the last section hung on one assumption: that somebody notices the failure and reacts. This section is about that somebody, and about how badly it can go wrong.

Here is the headache. A team decides its health check is too shallow. It only asks "is the process running?", and last month a server returned blank error pages while that check cheerfully said yes. So they make the check thorough: before answering "healthy", each server now tests its connection to the database. Two weeks later the database hiccups for thirty seconds. Every server fails its check at once, the load balancer removes all of them, and the whole site disappears, including the login and marketing pages that never touched the database. The check that was meant to protect the site turned a thirty-second blip on one part into a total outage.

### Asking, and announcing

A **health check** is a small request, sent on a schedule, that asks a server "are you able to do your job?" The question itself is called a **probe**. The checker might be a load balancer, an orchestration system that restarts programs, or an outside monitoring service, and a failed probe leads to some action: stop sending traffic, restart the program, raise an alarm. Kubernetes, a widely used system for running programs across many machines, has both versions built in: depending on how a probe is configured, a failure means restarting the container (the packaged program) or merely stopping traffic to it.

A **heartbeat** points the other way. The server (or **node**, any one machine in the system) announces "I am alive" at regular intervals, and a monitor listens. A health check is pull, a heartbeat is push, and each has the same underlying problem, which is that the only evidence of death is silence.

```text
 health check (pull)            heartbeat (push)

 checker --"ok?"--> server      node --"alive"--> monitor
 checker <--"yes"-- server      node --"alive"--> monitor
                                (silence = trouble)
```

The logic that turns silence into a verdict is a **failure detector**. It always has to answer a hard question: how long is too long?

### What the question should cover

Amazon's engineers, in their published guidance on health checks, separate four kinds, and the differences matter more than the names:

| Kind | What it tests | Main risk |
|---|---|---|
| Liveness | The process is there and accepting connections | Says "yes" to a server that is up but useless |
| Local | Things only this server owns: disk space, key processes | Rarely hits many servers at once, so it is the safest to act on |
| Dependency | Whether it can reach the database or another service | Everyone shares the dependency, so everyone fails together |
| Anomaly detection | Compares a server to its peers, on error rates and latency | Needs data from several servers; it cannot be a quick local answer |

Notice the pattern. The more a check depends on something shared, the greater the chance that every server fails it at the same moment, and a decision that all servers get wrong together is no longer redundancy. It is a single point of failure, built on purpose.

### At the whiteboard: how long is too long?

Start with a toy. A node sends a heartbeat every second, and the monitor declares it dead after a **timeout** of some seconds without one (the same idea as the timeouts in section 1, now pointing at a node's silence). Real networks are untidy, so in my simulation 1% of heartbeats are lost, 2% are delayed by one to four seconds (a pause or a congested link), and the rest arrive in about 50 milliseconds. I ran 24 hours of a healthy node and, separately, measured how long the monitor took to notice a real death:

| Timeout | False alarms per day (healthy node declared dead) | Mean seconds to notice a real death |
|---|---|---|
| 1.5 s | 2,456 | 0.98 |
| 2 s | 1,220 | 1.46 |
| 3 s | 31 | 2.47 |
| 5 s | 0 | 4.47 |
| 10 s | 0 | 9.48 |

```text
 heartbeat every 1 s, timeout 3 s
 t:   0   1   2   3   4   5   6   7
      *   *   *   .   .   .   *   *     (. = beat late or lost)
          |<--- 3 s of silence --->|
          monitor says "dead": false alarm
```

That is the dial. A short timeout notices real deaths fast and also cries wolf constantly; a long timeout stays calm and leaves the dead server in service for ten seconds. A **false alarm** (a healthy node declared dead) is not harmless: each one triggers a failover, and a failover is itself risky, as section 5 showed. The usual remedy is a **threshold**, requiring several misses in a row before acting, and the matching rule for coming back, requiring several passes. Without both, a node hovering near the edge **flaps**, which means it bounces in and out of service, and every bounce moves traffic around. The numbers depend on my invented network, so treat the shape as the lesson, not the figures.

### What gets pulled out: the dependency trap

Now return to the opening and recreate it. A fleet serves 100 requests per second, 60% of which need the database and 40% of which do not. The database is down for 30 seconds of a 60-second window. The load balancer probes every 2 seconds, pulls a server out after 3 failures in a row, and puts it back after 3 passes:

| Check design | Requests answered over the minute |
|---|---|
| Shallow (local only): servers stay in | 70.0% |
| Deep (tests the database): servers pulled out | 46.0% |
| Deep, with "fail open" | 70.0% |

Seventy percent is the best anyone could do, since 40% of traffic never needed the database during half the minute. The shallow check achieved it: the database-dependent requests failed honestly and the rest carried on. The deep check did worse than the failure itself. It pulled every server out 14 seconds in, left them out until 44 seconds, and so even requests that never needed the database failed for half a minute. The extra damage was entirely the health check's doing.

**Fail open** is the escape hatch, a behavior some load balancers have: if every server looks unhealthy, the balancer ignores the verdicts and sends traffic to all of them, on the theory that guessing beats serving nobody. That is what the third row shows. Amazon's guidance says its load balancers and Route 53 behave this way, but also that their teams are careful about leaning on it, since they have found no general proof that it behaves as hoped in every overload or partial-failure situation. They usually keep the fast-acting load balancer checks local and leave the deeper dependency checks to a centralized system.

AWS's advice for the machinery that terminates and replaces servers is blunter: use shallow checks there, because a deep check that fails everywhere at once can make the fleet manager terminate healthy servers wholesale. A health endpoint that follows this advice looks like this:

```python
import http.server, json, shutil, threading, time

dep_ok = True                       # written by a background thread only

def watch_dependency(check, every=5):
    global dep_ok
    while True:
        try:
            dep_ok = bool(check())
        except Exception:
            dep_ok = False
        time.sleep(every)

class Health(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        local_ok = shutil.disk_usage("/").free > 100_000_000   # disk has room
        code = 200 if local_ok else 503                         # only local trouble pulls us out
        body = json.dumps({"local": local_ok, "db": dep_ok}).encode()
        self.send_response(code); self.end_headers(); self.wfile.write(body)
```

Two choices in it are deliberate. The dependency check runs in a background thread, so a hung database never makes the health endpoint itself hang, and the endpoint only returns the status code 503 ("service unavailable") for local trouble. The database status still appears in the body, where dashboards and alarms can read it, without pulling anyone out of service. I ran this with a dependency check that always failed, and the endpoint answered 200 with `{"local": true, "db": false}` in about 7 milliseconds.

### Death spirals and the check that must not slow down

There is a nastier trap. If a server that is overloaded answers its health check too slowly, the check fails, the server is pulled out, and the others inherit its traffic and become overloaded themselves.

A toy makes the arithmetic plain. Ten servers each handle 100 requests per second, and 950 per second arrive, so everything is comfortable. One server crashes. Nine servers now share 950 requests, which is about 105 each, just over their limit. If slowness fails the check, all nine fail together and the fleet drops to zero, and traffic served falls from 100% to 0%. If instead health-check answers are prioritized (Amazon suggests reserving worker capacity for them) and the excess traffic is refused, the nine keep serving 900 of the 950 and users see 95%. This is the load shedding idea from the traffic chapter, refusing some work to protect the rest, applied to health checks. It is a toy calculation, not a measurement, but it matches the downward spiral Amazon's guidance describes.

A related trap comes from a server that fails *fast*. Amazon describes a rendering bug that made some servers return blank error pages quickly. The servers did not know they were broken, and their speed drew more traffic than their healthy neighbours got. A load balancer that follows a rule like least connections (send each request to the server with the fewest active requests) behaves this way, since a server that fails instantly always looks free. A liveness check alone would have called them fine. Comparing servers against their peers on error rates is the kind of check that catches this.

### The same lesson, at AWS

Section 5 ended with a loose thread, and it fits here. In the October 2025 US-East-1 outage, AWS's post-event summary reports that health-check failures on its Network Load Balancer caused capacity to be removed, and engineers turned off automatic health-check failover at 9:36 AM (Pacific time), and switched it back on at 2:09 PM. Among AWS's follow-up actions is a **velocity control** for that failover, meaning a limit on how fast automation may take capacity out of service.

That is the general rule, and it holds for any system you build. Automation that removes capacity should be rate-limited, or sooner or later a bad verdict will remove everything at once.

### Misconceptions worth knowing

The first is that a thorough check is a safer one, which the 46% in the table argues against. A check should be as deep as the *action it triggers* can safely tolerate: shallow for "remove this server", deeper for "raise an alarm". The second is that a passing health check means users are fine, when all it proves is that the thing it tests works. The third is that a timeout is a fact about the node; it is only a fact about how long the monitor waited. A node that fails the check may be fine, and a node that passes may be useless.

Everything so far, retries, failover, even a false alarm, has the same side effect: the same request may arrive twice, or arrive again after we thought it failed, and making that harmless is the subject of section 7.

---

## 7. Idempotency and the Exactly-Once Illusion

A customer taps "Pay" on a train, on a connection that keeps dropping. The spinner turns, then gives up. The app, following the advice of sections 1 and 2, waits a moment and tries again. This time it works, and the customer sees a confirmation. Two days later their bank statement shows the charge twice.

Who made the mistake? Nobody did, and that is what makes it unnerving. The first request had actually reached the server, which charged the card and sent back a confirmation, and the confirmation got lost on the way home. From the app's point of view, a request that never arrived and a reply that never returned look the same: silence. The app cannot tell which one happened, so it has to choose between possibly losing the payment and possibly doubling it.

Notice that this has now come up three times in this chapter. A timeout ends your wait without cancelling the work (section 1). A retry repeats a request that may already have succeeded (section 2). A failover or a false alarm can send the same request to a second machine (sections 5 and 6). The reliable tools all generate duplicates as a side effect, so the way out is not to prevent duplicates. It is to make them harmless.

### Doing it twice should equal doing it once

An operation is **idempotent** if performing it several times has the same effect as performing it once. Compare two instructions for a thermostat. "Set it to 21 degrees" is idempotent: say it five times and the room still ends up at 21. "Raise it by one degree" is not: say it five times and you have a heat wave. Amazon's engineers define it for an API (the set of requests a service accepts) as an operation where a request can be retransmitted or retried with no additional side effects, where a **side effect** is anything that changes the world beyond returning an answer, such as moving money or sending an email.

Reads are naturally idempotent. Stripe's documentation notes that its `GET` and `DELETE` requests are idempotent by definition, since looking something up twice changes nothing and deleting something twice leaves it deleted. The trouble is creation and change: "charge this card", "create this order", "add 10 to this balance". Those are the operations that need help.

The help is an **idempotency key**: a unique identifier, made up by the caller, that labels one *intended action* and travels with every attempt at it. If the server sees the same key twice, it knows the second request is a retry of the first, and it returns the first result instead of acting again. Stripe describes it this way: the client generates the key, which should be a random string with enough entropy (randomness) to avoid collisions, up to 255 characters long. Amazon calls its version a client request token (`ClientToken` in the API that launches servers on EC2, Amazon's rental-server service) and notes that the AWS command-line tool generates one automatically when you do not supply it, so that the library's own retries reuse the same token.

### At the whiteboard: counting the damage

Start with a toy, the story above at scale. Ten thousand payments go through. The server always completes the charge it receives. Five percent of calls are slow enough to hit the client's one-second timeout, so the client retries them once. In my run, 490 payments hit the timeout:

| Server behaviour | Charges made | Double charges |
|---|---|---|
| No idempotency key | 10,490 | 490 |
| With an idempotency key | 10,000 | 0 |

Every double charge in the first row corresponds exactly to a retry. The retry logic from section 2 was behaving perfectly. It is just that, without the key, a good retry policy and a charge-twice bug are the same thing.

```text
 request + key K
        |
        v
 claim K  --already claimed?--> return the saved result
        |                       (or wait for the original)
        v
 do the work
        |
        v
 save the result under K, then reply
```

The ordering in that diagram is where the cleverness lives. A natural first draft is "look up the key; if it is missing, do the work, then record it". That draft has a gap between looking and recording, and a retry that arrives during the gap sails through, since the original has not recorded anything yet. This is exactly what happens when a client times out while the first attempt is still running, and the retry arrives alongside it.

I tested both orderings against a real database. Two threads send the same key at the same moment, 200 trials each, with the database enforcing a **primary key**, a rule that refuses to store two rows with the same key:

| Implementation | Trials where the card was charged twice |
|---|---|
| Look up, act, then record | 200 of 200 |
| Claim the key first, then act | 0 of 200 |

(The first version had a 5 millisecond pause between its look-up and its action, which widens a window that is narrower in real life. The window exists regardless; the pause just made it easy to hit every time.)

The claim-first version is short enough to read in one go:

```python
def handle(db, key, do_work):
    try:   # claim the key; the primary key lets only one request win
        db.execute("insert into keys values(?, 'in_progress', NULL)", (key,))
    except sqlite3.IntegrityError:
        for _ in range(500):                 # a loser waits for the saved result
            status, result = db.execute(
                "select status, result from keys where k=?", (key,)).fetchone()
            if status == "done":
                return result
            time.sleep(0.005)
        return "still in progress"
    result = do_work()
    db.execute("update keys set status='done', result=? where k=?", (result, key))
    return result
```

This is a teaching version. If the process crashes after claiming the key and before finishing, the key stays "in progress" forever, so a production version needs an expiry on claims, and a decision about what the retry should do when the original has plainly died. Stripe's documentation hints at the same boundary: for its first API version, a request that conflicts with another one executing at that moment is not saved as an idempotent result, and the caller is told it may retry.

### The fine print that decides whether it works

A few details separate an idempotency key that works from one that merely exists.

The key belongs to the *intention*, not to the attempt. The classic bug is generating a fresh key inside the retry loop, which produces a new "intended action" on every try and defeats the purpose. Create the key once, before the first attempt, and keep it somewhere that survives a restart, such as on the order record itself.

The server must compare what arrived against what it saved. Reusing a key with different parameters is almost certainly a bug, and both Stripe and Amazon respond with an error instead of quietly returning the wrong answer.

Keys cannot be kept forever. Stripe's first API version may remove keys once they are at least 24 hours old, and a reuse after that creates a fresh request. That is a trade-off: a longer memory is safer for slow retries and costs more storage.

And the replay should look like success. Amazon's guidance prefers returning a response that means the same thing as the first, over an "already exists" error, because an error is itself a side effect from the caller's point of view: the caller must now handle a resource it believed it was creating. The replayed answer need not match byte for byte. In Amazon's own example, a retried server-launch request returned a response that was very similar but not identical, since the instance had moved from "pending" to "running" in the meantime.

### The exactly-once illusion

The same idea appears wherever messages travel. A **queue** is a line of messages waiting for a program to process them, and a **consumer** is a program that takes messages off it. After finishing a message, the consumer sends an **acknowledgement** (an "ack"), a receipt telling the queue it can forget the message. If the consumer crashes before acking, the queue cannot tell whether the work happened, so it delivers the message again. That is the same silence problem from the opening.

So systems offer a choice of promises:

| Promise | Behaviour | What can go wrong |
|---|---|---|
| At-most-once | Deliver once, never retry | The message can be lost |
| At-least-once | Retry until acknowledged | The message can arrive twice or more |
| Exactly-once | The effect happens once | Cannot be had from the network alone |

Amazon's queue service shows it plainly. Its standard queues keep copies of each message on multiple servers, and on rare occasions a server holding a copy is unavailable when a message is received or deleted, so the same message may be delivered again. The documentation's advice is to design the application to be idempotent. Its FIFO queues (first in, first out: messages come out in the order they went in) add deduplication, meaning the removal of repeats, but of a narrow kind: a send retried within a five-minute window does not add a second copy. That guards against duplicate *sends*. It says nothing about what happens when your own consumer crashes halfway through, so the consumer still has to cope.

The practical recipe, then, is **at-least-once delivery plus idempotent handling**. Delivery is allowed to repeat, and handling is built so that repeating changes nothing. The effect is "exactly once" even though the delivery never was. That is why this is an illusion in the best sense: you cannot buy it from the network, but you can build it on top.

Here is where the details bite. I simulated 10,000 messages that each add 1 to a balance. The queue sends 3% of them twice, and the consumer crashes 3% of the time:

| Consumer design | Final balance (correct: 10,000) |
|---|---|
| No deduplication | 10,631 |
| Remember message IDs, but save the ID and the effect in separate steps | 10,313 |
| Save the ID and the effect in one transaction | 10,000 |

The middle row is the lesson. It "does" deduplication and still gets it wrong, because the consumer can crash in the instant between applying the effect and recording that it did. On redelivery the ID is missing, so the effect happens again. A **transaction** is a group of database changes that either all happen or none do, and putting both steps in one makes the crash harmless: either the effect and the record are both saved, or neither is.

That fix needs the effect and the record to live in the same database. When the effect lives elsewhere, as when you charge a card at another company, the remedy is to pass your own stable key onward, so that their idempotency covers your downstream call, and the chain of keys goes all the way to the end.

### Misconceptions worth knowing

"Idempotent means nothing changes" is wrong. The first call changes things; the repeats add nothing further. "Exactly-once delivery" is a phrase to treat with suspicion: what you can have is exactly-once *effect*, and you must build it. And "a deduplicating queue means my consumer is safe" confuses preventing duplicate sends with surviving a crash mid-processing, which are separate problems.

Idempotency makes it safe to try a message again and again, which raises an uncomfortable question about the message that fails no matter how many times you try, and that is where dead letter queues begin.

---

## 8. Dead Letter Queues

At 3 AM the pager goes off. A **pager** is the alert that wakes whoever is on call, and tonight's says the order-processing backlog is climbing. A **backlog** is the pile of messages waiting to be processed. The engineer checks the usual suspects: servers healthy, database healthy, network quiet. The consumers are all busy, at full tilt, and the pile keeps growing anyway.

The cause turns out to be a single order whose date was typed as `2026/12/03` where the code expects `2026-12-03`. The consumer reads the message, throws an error, and crashes out. The queue does exactly what section 7 taught it to do: since nobody acknowledged the message, it hands it out again. The consumer fails again. Over the next few hours, more such orders arrive, and each one joins the circle. Nothing is broken in the ordinary sense. The system is faithfully retrying something that can never succeed.

### Failures that retrying cannot fix

Section 2 separated **transient** failures, which a retry may cure, from **permanent** ones, which it never will. A **poison message** is the queue version of a permanent failure: a message that fails every time it is processed, because the problem sits in the message itself and no amount of waiting will change it. A malformed date, a reference to a customer who has been deleted, a record bigger than the code can handle.

Everything in sections 1 to 3 was built to ride out trouble in the *environment*. None of it helps here, because the environment is fine. What you need is a way to stop trying, keep the evidence, and let the healthy messages through.

A **dead letter queue**, or DLQ, is a second queue that receives messages the main queue has given up on. The name comes from the post office, where undeliverable mail goes to a dead letter office instead of circling forever. The rule that sends a message there is a limit on attempts, which Amazon's queue service calls `maxReceiveCount`: the number of times a consumer may receive a message before the queue moves it to the dead letter queue.

Retrying needs one more piece of vocabulary. After a consumer takes a message, the queue hides it for a while, the **visibility timeout**. If the consumer deletes the message in time, the work is done. If the timeout passes first, the message reappears for someone else to try. That reappearance is how redelivery works, and it is why a crashing consumer causes retries without anyone writing retry code.

```text
 producer --> [ main queue ] --> consumer --ok--> delete, done
                   ^                |
                   |              fails
                   |                v
                   |        received 3 times yet?
                   |           no /      \ yes
                   +-----------+        v
                                  [ dead letter queue ]
                                         |
                         a person fixes the bug, then redrives
```

### At the whiteboard: parking a message

The smallest version is a loop that counts attempts and parks a message when the count runs out:

```python
def consume(queue, dlq, handle, max_receives=3):
    msg = queue.pop(0)
    msg["receives"] += 1
    try:
        handle(msg["body"])
    except Exception as err:
        if msg["receives"] >= max_receives:
            msg["error"] = repr(err)
            dlq.append(msg)              # park it, and keep the reason
        else:
            queue.append(msg)            # back of the line for another try

def redrive(queue, dlq):
    while dlq:
        msg = dlq.pop(0)
        msg["receives"] = 0
        queue.append(msg)
```

I ran this with 50 messages, every tenth carrying the bad date format. After one pass, 45 had been processed and 5 sat in the dead letter queue, each with its reason attached (`ValueError('bad date 2026/12/03')`). Then I "deployed the fix" and called `redrive`, which moves the parked messages back to the main queue, and all 5 went through. The reason stored beside each parked message matters more than it looks. A dead letter queue full of messages with no explanation is a pile to be excavated, not a queue to be fixed.

**Redrive** means moving messages from the dead letter queue back to the source queue once the cause is fixed. Amazon added it as a built-in console feature to its queue service, and its announcement says that before then, doing it by hand needed dedicated operational cycles. Order matters: redriving before the fix just completes another lap of the same circle. In my test, three redrives of an unfixed message cost nine failed attempts and left it exactly where it started.

### What happens without the limit

It is tempting to think that retrying forever is merely wasteful. The next simulation shows it is worse than that, because the waste compounds. Three workers read from a queue. Twenty-five messages arrive each second, and a good one takes 0.1 seconds, so the workers are about 82% busy. One message in fifty is poison: it takes 0.2 seconds to fail and then reappears five seconds later. I compared two designs over five simulated minutes:

| Design | At 60 s | At 120 s | At 300 s |
|---|---|---|---|
| Retry forever | 96 good messages waiting, oldest waited 3.9 s | 654 waiting, oldest 26.7 s | 3,894 waiting, oldest 159 s |
| Dead letter queue after 3 receives | 0 waiting | 0 waiting | 0 waiting, 144 messages parked |

The retry-forever design starts out looking fine, and that is the trap. Poison arrives at half a message per second, and none of it ever leaves, so by 300 seconds 147 poison messages were circling and each lap wasted worker time. Eventually the workers cannot keep up with the healthy traffic as well, and the backlog runs away. Amazon's engineers describe queue systems as having two modes: fast with no backlog, and then, once messages arrive faster than they are processed, latency climbs and clearing the backlog can take a long time. They give a sobering example, that after an hour-long outage, recovery can need double the normal capacity for another hour.

With the dead letter queue, the poison cost three short attempts and was out of the way. The bad messages did not vanish, either: 144 of them were sitting in the DLQ with their evidence, waiting for someone to fix the bug.

### The ordered queue problem

Some queues promise order: message 2 is never handled before message 1. In such a queue a poison message does something more severe than slow the line. It blocks it. This is **head-of-line blocking**, named for the person at the front of a queue whose problem holds everyone behind them. Take 1,000 ordered messages with one poison message at position 500. With retry forever, the first 499 are processed and then nothing ever moves again. With a dead letter queue after three attempts, the consumer loses about 0.6 seconds, parks the message, and finishes everything in about 100 seconds.

The trade-off is that the poison message has now been taken out of sequence, and the order guarantee has quietly broken. Amazon's documentation warns about exactly this: do not use a dead letter queue with an ordered (FIFO) queue if you do not want to break the exact order of messages. Its example is a video editing list, where changing the order of edits changes the meaning of the later ones. For such a workload, parking the message is the wrong answer, and the right one may be to stop and wake a human.

### When good messages end up in the dead letter queue

There is a nastier failure than poison. Suppose the *database* goes down for a minute, as in section 3. Now every message fails, not because anything is wrong with the messages but because nothing can be processed. A consumer following the three-strikes rule burns through its attempts on perfectly good messages and sends them all to the DLQ.

I simulated it. The same workers and traffic, no poison at all, and the database unavailable from 20 to 80 seconds:

| Consumer design | Good messages sent to the DLQ | Failed attempts | Still waiting at 240 s |
|---|---|---|---|
| Three strikes, no awareness of the dependency | 276 | 903 | 423 |
| Pauses after 5 failures in a row, then probes (a circuit breaker) | 0 | 43 | 781 |

The second design is the circuit breaker from section 3 applied to a consumer. Its failed messages go straight back, uncounted, and the consumer stops pulling for five seconds before probing again. No healthy message gets parked, and 903 wasted attempts fall to 43.

The second row has a price, though, and it is the honest part of the result. Its backlog is larger because nothing was shed. With capacity for 30 messages a second against 25 arriving, it clears the pile at only 5 messages a second, so the catch-up takes minutes. Amazon's engineers make the same point about recovery being expensive. The 276 messages in the first design are not lost, but somebody has to redrive them, and they arrive in one burst unless you control it, so the redrive feature lets you choose a maximum rate in messages per second. A redrive without a rate limit is a retry storm you started yourself.

### Making a dead letter queue useful

A dead letter queue that nobody looks at is just a slower way of losing data, so a few habits decide whether it helps.

Set an **alarm**, an automatic alert that fires when a measurement crosses a limit, on the DLQ having *any* messages. Amazon's Builders' Library describes doing exactly that for one of its queues, because a message there means "we have a bug that we need to fix." The same article adds a caution: dead-lettered data arrives late, so it should not be your only signal. Also track the **age of the oldest message** in the main queue, which catches a backlog while it is still forming.

Mind the clock. A queue's **retention period** is how long it keeps a message before deleting it, and in Amazon's standard queues the expiry runs from the message's *original* enqueue timestamp, the time it first entered the system. Moving it to the DLQ does not reset that. Amazon's own example: a message spends one day in the source queue, the DLQ keeps messages for four days, and the message is deleted from the DLQ after three. Its guidance is to give the dead letter queue a longer retention than the source queue. (In FIFO queues the timestamp resets on the move, so the arithmetic differs.)

Pick the attempt limit with care. Amazon's documentation says to set `maxReceiveCount` high enough to allow sufficient retries, since a limit of one sends a message to the DLQ after a single failed receive. Because a message can be received several times, your handler must be idempotent, as section 7 argued, and a message replayed from the dead letter queue is simply one more repetition.

Beware the slow consumer. If a message takes longer to process than the visibility timeout, the queue assumes the consumer died and hands the message to another one, so two consumers work on it at once. Amazon's engineers warn that this can pile onto an already overloaded service like a fork bomb, a runaway program that keeps spawning copies of itself. Amazon's remedies are for the consumer to keep telling the queue it is still working (the heartbeat idea from section 6) or to stop work when the timeout expires, which is the deadline idea from section 1. Idempotent handlers, from section 7, make any duplicate harmless.

### Misconceptions worth knowing

A DLQ is not a trash can, since messages in it are evidence and, until they expire, still recoverable work. It is not a fix either, because it moves the problem somewhere calmer without removing the bug. It is also no help against a failing dependency, which needs a breaker. And a dead letter queue does not make an ordered queue safe, as the head-of-line example showed.

One question remains after eight sections of defences, which is how we learn that the alarm is wired up, the breaker opens and the failover fails over before 3 AM tests them for us, and the answer, breaking things on purpose, is where section 9 begins.

---

## 9. Chaos and Failure-Mode Thinking

A team spends a quarter doing everything this chapter recommends. They add timeouts, a breaker, a fallback for the recommendations strip, a dead letter queue with an alarm, and a diagram showing a second copy of everything. Everyone feels good about it. Then a real failure arrives, and the fallback code, which has never once run in production, throws its own error. The alarm fires into a channel that was retired in the spring. The second copy of the database turns out to hold a password that expired last month.

Nothing here is exotic. Each piece was written with care, and each piece was wrong in a way only a real failure could show. Section 4 explained why: code that runs only when things are going badly is rarely exercised, so its bugs wait quietly for the worst possible day. A defence you have never seen work is a hope.

The remedy is as simple as it sounds, and a little frightening. Cause the failure yourself, on a day of your choosing, with people watching, and see what happens.

### Breaking things, on purpose and with a plan

**Fault injection** means deliberately causing a failure in a running system: killing a server, slowing a dependency, dropping a fraction of requests. **Chaos engineering** is the discipline built around doing it carefully. A paper describing Netflix's practice defines it as experimenting on a distributed system to build confidence in its ability to withstand turbulent conditions in production, where **production** means the live system that real customers use.

The word "experiment" is doing real work. Random destruction teaches little. A chaos experiment has a shape, and Amazon's Well-Architected guidance lays it out in five steps:

```text
 steady state --> hypothesis --> inject fault --> compare
      ^                                              |
      |   (a stop condition aborts early if needed)  |
      +---- fix the weakness, then run it again <----+
```

A **steady state** is a measurable sign that the system is behaving normally, such as "95% of pages answered within 300 milliseconds". Netflix's own example is stream starts per second, the number of times per second someone successfully begins playing a video. A **hypothesis** is a prediction in the form "if this fault happens, the steady state will hold". The experiment then tests the prediction. If it fails, you have found a weakness cheaply, on purpose, instead of expensively at 3 AM.

Two more terms keep experiments safe. The **blast radius** is how much damage the experiment could cause if it goes wrong, and you keep it small: a few servers, one small group of users. A **stop condition** is a rule that aborts the experiment automatically when the damage passes a limit. Amazon's guidance says a plan needs a clear scope, a way to roll back, and stop conditions, and it adds a sensible warning: if you already know the workload will fail, do not run the experiment. Fix the known problem first.

### Asking the five questions

Before injecting anything, you need to know what to inject, and here a plain habit helps. Engineers call each way a component can fail a **failure mode**, and the old practice of listing every part, its failure modes and their effects goes by the name **FMEA**, short for failure mode and effects analysis (Amazon's guidance recommends it for choosing which faults to try). For each dependency of your system, ask five questions. Each one points back to a section of this chapter:

| Question about a dependency | What should protect you | Section |
|---|---|---|
| What if it is **down**? | Fallback, breaker, redundancy | 3, 4, 5 |
| What if it is **slow**? | Timeouts, deadlines, bulkheads | 1, 3 |
| What if it gives a **wrong or unusable** answer? | Validation, dead letter queue | 8 |
| What if a request is **repeated**? | Idempotency keys | 7 |
| What if **our own recovery** makes things worse? | Jittered retries, budgets, rate-limited automation | 2, 6 |

The fifth question is the one people skip. Several of the failures in this chapter were caused by the response to a fault, not by the fault itself: Facebook's clients hammering the databases, a deep health check pulling every server out, a redrive flooding a consumer.

### At the whiteboard: an experiment that found something

To make this concrete I built a small test service and ran four experiments against it. A product page needs two things: the product itself (50 milliseconds) and a recommendations strip (normally 30 milliseconds). The recommendations call goes through a bulkhead of four slots, has a timeout, and falls back to a bestsellers list on any failure. Requests arrive at 50 per second for six seconds. The steady state is "every page answered within 300 milliseconds", and the hypothesis is that this holds even when recommendations are dead or slow.

Here is the part of the code that differs between two versions of the defences. Both have a timeout, a bulkhead and a fallback:

```python
async def get_recs():
    if reject_when_full and sem.locked():
        return ["bestsellers"], "degraded"       # fail fast: compartment full
    await sem.acquire()                          # otherwise wait for a slot
    try:
        return await asyncio.wait_for(recs_call(), rec_timeout), "live"
    except Exception:
        return ["bestsellers"], "degraded"       # fallback
    finally:
        sem.release()
```

I built version 1 with two common settings mistakes, to see whether an experiment would catch them. It used a one-second timeout and let requests wait for a free slot. Version 2 used a 0.2-second timeout and refused immediately when the compartment was full. These were the results:

| Experiment | Answered within 300 ms | 95% of pages were faster than | Fell back to bestsellers |
|---|---|---|---|
| Baseline, no fault | 100% | 51 ms | 0% |
| Recommendations **down**, version 1 | 100% | 52 ms | 100% |
| Recommendations **down**, version 2 | 100% | 51 ms | 100% |
| Recommendations **slow** (2 s), version 1 | 0%, stopped after 50 requests | 1,001 ms | 12% |
| Recommendations **slow** (2 s), version 2 | 100% | 201 ms | 100% |

Look at the pattern. Version 1 shrugged off the dependency *dying*, because a dead service answers instantly with an error and the fallback takes over. Slowness is what exposed it. With a one-second timeout, each slot is held for a full second, so four slots can serve only about four requests a second. The other 46 requests a second queue behind them, and because the page waits for recommendations, so does everything else on it. The page had every defence the chapter recommends, and its two settings (which I chose to be wrong), the timeout longer than the page's whole budget and the queue in front of the bulkhead, broke them. Those are exactly the lessons of sections 1 and 3, and the experiment caught them in a few seconds.

This is why Netflix's Simian Army, its collection of chaos tools, includes a tool that does not kill anything. Netflix's 2011 post describes Latency Monkey as adding artificial delays to the communication between services to simulate degradation and see how upstream services cope. Killing is the easy test; slowness is the one that quietly passes review.

My first version of the harness taught a second lesson, this one about stop conditions. I had written the rule as "abort if fewer than half of the last 50 *finished* requests were fast enough". Under the slow fault, requests were not finishing, so there was nothing to count, the rule never fired, and the run dragged on until the last request finished, with 95% of pages faster than 66 seconds. A stop condition that looks only at completed work cannot see a stall. I changed it to count requests that were late and still unfinished, and the experiment was then cut off after 50 requests, about a second in. The fixed version is the one that produced the table.

### How the big teams do it

Netflix made this famous. Its 2011 post describes Chaos Monkey as a tool that randomly disables production instances (an **instance** is a single virtual server), run during business hours so engineers are at their desks to watch and learn. The reasoning in the post is that the cloud is built on redundancy, no single component is perfectly reliable, and so the team has to keep testing that the system survives those once-in-a-blue-moon failures. The same post lists Chaos Gorilla, which simulates the outage of an entire Amazon availability zone to check that services rebalance by themselves.

The Netflix paper describes the idea at larger scale. It says a tool called Chaos Kong simulates the failure of an entire region and that Netflix runs such exercises about once a month. It also describes a gentler experiment on a bookmark service: fail bookmark requests for a small group of users while a control group is left alone, then compare stream starts per second between the two. The hypothesis is that the two groups look about the same, and the blast radius is a small slice of users.

Amazon's guidance follows the same cycle, with practical advice around it. Pick faults by how often they occur and how much they hurt, using past incidents. Include degradation as well as death: latency, dropped packets, DNS failures, blocked third-party providers. Try faults first in a non-production environment, to confirm that the stop conditions work and the monitoring sees the problem, and move to production when it is feasible, because production has the real traffic. Once a hypothesis holds, turn the experiment into an automated **regression test**, a check that runs repeatedly so an old weakness cannot quietly come back. AWS's fault-injection service supports up to five stop conditions per experiment template.

### Game days: rehearsing the people

Tools are only half of a failure. People have to notice, decide and act, and a runbook (the step-by-step recovery instructions) that nobody has followed is a story, not a procedure. A **game day** is a simulated exercise that tests systems, processes and people together. Amazon's guidance says the aim is for the team to perform the same actions it would in a real event, with the same people responsible for production involved, everyone informed in advance, and a review afterwards to capture what was learned. The anti-patterns it lists are worth reading as a checklist: writing procedures but never exercising them, leaving out the business decision makers, ignoring non-technical failures, and blaming teams for what turns up.

The incidents from earlier in this chapter make good game day scripts. "What if the health checks fail on every server at once?" comes from section 6. "What if the database is down for a minute and our queue consumer panics?" comes from section 8. "What if the whole Region's endpoint for a core service disappears?" comes from section 5. Each is a hypothesis with a stop condition, waiting for someone to try it.

### Misconceptions worth knowing

Chaos engineering is not random breakage. The random part is how the fault is chosen; the rest is hypotheses, measurements, limits and a way to undo it. It is not only for companies the size of Netflix, since the experiment above takes a few seconds to run and caught both settings mistakes. Passing the experiments does not prove the system is safe, only that it survived the faults you thought of, which is why they are repeated as the system changes. And it is not a substitute for fixing known problems, since its job is to find the unknown ones.

With the toolbox laid out and the habit of testing it in place, what remains is to boil ten sections down into the few ideas worth carrying away, and that is the takeaway in section 10.

---

## 10. Takeaway

Everything in this chapter comes from one uncomfortable fact: in a system with many parts, something is always failing, and its first symptom is usually silence. The protections we built each decide what to do about that silence, and each of them can cause the next outage if nobody has watched it work. So keep them simple, give them limits, and break them yourself on a calm afternoon, before a bad night does it for you.

---

## Sources

- Amazon Web Services documentation and Builders' Library: "Timeouts, retries, and backoff with jitter," "Avoiding fallback in distributed systems," "Implementing health checks," "Making retries safe with idempotent APIs," "Avoiding insurmountable queue backlogs," the Well-Architected Framework (REL05-BP01, REL10-BP01, REL12-BP04, REL12-BP05), the Fault Isolation Boundaries whitepaper, the Networking blog post on choosing health checks, the AWS Compute blog post on dead-letter queue redrive, and the Amazon SQS Developer Guide (at-least-once delivery, FIFO exactly-once processing, dead-letter queues)
- AWS, post-event summary of the October 19–20, 2025 service disruption in US-EAST-1 (Amazon Web Services)
- Netflix Technology Blog, "The Netflix Simian Army" (July 2011), and "Chaos Engineering" (arXiv 1702.05843); Netflix, Hystrix README and "How To Use" wiki page on GitHub; Stripe API documentation, "Idempotent requests"; Facebook Engineering, "More Details on Today's Outage" (September 23, 2010)
- Requests documentation, "Quickstart: Timeouts" (Python Software Foundation), and Kubernetes documentation, "Liveness, Readiness, and Startup Probes"

Verified on: 2026-12-03
