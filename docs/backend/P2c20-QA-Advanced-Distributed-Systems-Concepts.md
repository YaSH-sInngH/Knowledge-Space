# Chapter 20: Advanced Distributed Systems Concepts

## Roadmap

This chapter is written one concept at a time. Earlier chapters met many of these ideas in passing, inside a case study. Here each one gets its own section, a sharper definition, and an experiment that shows where it stops working.

- [x] 1. The Opening Hook and the Method
- [x] 2. Time, Clocks and Ordering
- [x] 3. Leases, Fencing and Coordination Services
- [x] 4. Quorums, Read Repair and Anti-Entropy
- [x] 5. Consistency Versus Availability
- [x] 6. Probabilistic Data Structures
- [x] 7. CRDTs and Conflict Resolution
- [x] 8. Multi-Region Active-Active Design
- [x] 9. Takeaway

---

## 1. The Opening Hook and the Method

### 1.1 The headache

An order goes missing at 14:02. Three services touched it: the checkout service, the payment service and the shipping service, each on its own machine, each writing its own log. An engineer merges the three logs into one list sorted by timestamp, and reads this:

```text
 14:02:07.412  payment   charge confirmed, order 8841
 14:02:07.415  checkout  asking payment to charge order 8841
 14:02:07.431  shipping  label created, order 8841
```

The payment service confirmed a charge three milliseconds *before* checkout asked for it. The engineer spends an hour looking for a bug that makes a service act on a request it has not yet received. There is no such bug. The payment machine's clock runs a few milliseconds ahead of the checkout machine's clock, and the sort put the effect in front of its cause.

The lesson is bigger than log files. A single computer has one clock, one memory and one order of events. A group of computers has none of those. Everything this chapter covers, from clocks to quorums to conflict-free data types, is what engineers built after taking that comfort away.

### 1.2 Building the vocabulary

A **distributed system** is a set of machines that cooperate by sending each other messages. Each machine is a **node**. The messages travel over a network that can delay, drop, repeat or reorder them. A **network partition** is a break in the network that splits the nodes into groups that cannot reach each other, though every node is still running.

A **wall clock** is the ordinary clock on a machine, the one that says what time of day it is. **Clock skew**, as in the ID generator section, is the difference between two nodes' wall clocks. **Causality** is the question of which events could have influenced which: if event A could have affected event B, A is a *cause* of B, and any honest ordering must put A first. Two events that could not have affected each other are **concurrent**, which here means neither is a cause of the other, whatever the clocks say. A **partial failure** is when some parts of a system fail while the others carry on, which is the normal condition of a large system and the one a single machine never has.

Leslie Lamport's 1978 paper, "Time, Clocks, and the Ordering of Events in a Distributed System" (Communications of the ACM, July 1978), gave the field the precise version of this idea. In the author's own later summary, there is "only a partial order in which an event e1 precedes an event e2 iff e1 can causally affect e2." That sentence is the whole basis of the next section.

### 1.3 Four things a single machine gives you, and a network takes away

Each of these has already cost us something in this textbook, with a number attached.

**A shared clock.** In the chat system, a phone clock two seconds slow made 60.8% of replies sort above the questions they answered. In the ID generator, clocks that disagreed by up to 5 milliseconds in either direction left IDs misordered by up to 10 milliseconds.

**Messages that arrive once, in order.** In the chat section, retries without client IDs stored 1,397 messages where 1,000 were sent. In the payment section, a key kept only in our own table still double-charged 495 of 10,000 orders.

**A program that runs continuously.** In the lock section, when 1% of jobs froze for 10 to 40 seconds, 54 updates in 5,000 were lost, because a frozen holder woke believing it still owned the lock.

**A way to tell slow from dead.** A payment request that times out looks identical whether the charge failed or the answer was lost. The only honest response is to make the retry harmless, and every case study that did so paid for it somewhere.

### 1.4 An experiment: how often do clocks put an effect before its cause?

Here is the headline problem measured directly. Machine A sends machine B a message, which takes between 1 and 3 milliseconds to arrive. Each machine stamps its event with its own wall clock, whose error is a random amount within some limit. How often does the receive carry an earlier stamp than the send?

```python
import random

def reversed_fraction(limit, trials=100_000, seed=1):
    """A sends B a message. Is B's receive stamped earlier?"""
    rng = random.Random(seed)
    bad = 0
    for _ in range(trials):
        err_a = rng.uniform(-limit, limit)   # A's clock error
        err_b = rng.uniform(-limit, limit)   # B's clock error
        sent = rng.uniform(0, 1000)          # real time, ms
        got = sent + rng.uniform(1, 3)       # 1-3 ms in flight
        bad += (got + err_b) < (sent + err_a)   # effect first?
    return bad / trials
```

Run for five different error limits, it printed:

```text
 clock error limit    stamps that put receive first
 -----------------    -----------------------------
        0 ms                      0.0%
       +-1 ms                     2.1%
       +-2 ms                    13.6%
       +-5 ms                    32.1%
      +-50 ms                    48.1%
```

With perfect clocks, no reversals at all. With errors of only one millisecond in either direction, about one message in fifty already looks as if it arrived before it was sent. At five milliseconds, a third do. At fifty, the answer approaches a coin flip, 50%, because the network delay is tiny next to the clock error and the stamps carry almost no information about order.

Notice what this says about the *size* of the problem. The message delay was 1 to 3 milliseconds, and errors of a similar size were enough to scramble causality. Faster networks make clocks matter more, not less, since the gaps between related events get smaller than the clock error. The cure is not better synchronization alone, though that narrows the error. The cure is to stop asking wall clocks a question they cannot answer.

### 1.5 The method for this chapter

The six questions of the last chapter still apply. Each section here adds three of its own, aimed at the idea at hand:

1. **What assumption breaks?** Name the comfort the single machine had.
2. **What replaces it?** Name the mechanism and what it guarantees, in one sentence.
3. **What does the replacement cost?** Extra storage, extra messages, extra waiting, or a weaker promise.

The chapter follows the assumptions in the order they fail.

```text
 assumption that breaks    replacement            section
 ----------------------    -------------------    -------
 one shared clock          logical clocks            2
 a holder stays holder     leases, fencing           3
 all copies agree          quorums, repair           4
 you can have both         choose per operation      5
 exact counts are cheap    sketches                  6
 one writer at a time      mergeable data types      7
 one region                geo-replication           8
```

### 1.6 Common misconceptions

**"Clock synchronization solves ordering."** It narrows the error and cannot remove it, and the experiment shows that even a small error reverses a real share of related events.

**"A distributed system is a single system with more servers."** A single system has one order of events. A distributed one does not, and every guarantee has to be rebuilt from messages.

**"A timeout means the other side is dead."** It means no answer arrived in time, which has at least three explanations: the request was lost, the machine is slow, or the reply was lost.

**"Distributed means complicated, so avoid it."** Often right. One machine that is fast enough is the cheapest correct design. The reason to learn the rest is to know exactly what you are buying when you outgrow it.

*We start where the opening log went wrong: if wall clocks cannot say what came first, what can, and what does it cost to ask?*

---

## 2. Time, Clocks and Ordering

### 2.1 The headache

Back to the three merged logs. Payment appears to confirm a charge before checkout asked for it, and the engineer wants a log that shows the real order. Fixing the clocks will not do it: we measured that even a one-millisecond error reverses a few related events in every hundred. The log needs a different kind of timestamp, one that is guaranteed never to put an effect ahead of its cause, whatever the machines' clocks say.

Such a timestamp exists, and it costs almost nothing. It comes in three flavors, each answering a slightly more demanding question than the one before. The first only needs to get causes before effects. The second must also tell when two events were unrelated. The third must do both while still looking like a time of day, so that a person can ask for "everything from the last hour." We take them in that order.

### 2.2 Building the vocabulary

An **event** is anything a node does that we want to order: handling a request, writing a row, sending or receiving a message. Lamport's relation, which this chapter writes **A → B** and reads "A happened before B," holds in three cases. A and B happen on the same node and A comes first. Or A is the sending of a message and B is its receipt. Or there is a chain of such steps from A to B. If neither A → B nor B → A, the events are **concurrent**: no message could have carried information from one to the other. Concurrent does not mean simultaneous. It means unrelated.

A **logical clock** is a counter that follows this relation instead of the wall clock. A **Lamport clock** is a single counter per node. A **vector clock** keeps one counter per node, so it records how much of each node's history has been seen. A **hybrid logical clock**, or HLC, pairs a wall-clock reading with a small counter. And an **uncertainty interval** is a pair of times, an earliest and a latest, with a guarantee that the true time lies between them.

### 2.3 What must it do, and how big is it?

- Never stamp an effect earlier than its cause.
- Where possible, tell concurrent events apart from related ones.
- Be small, because the stamp rides on every message and every stored row.
- Ideally, look like real time.

Sizing is a matter of bytes per stamp, on the assumption of 8-byte counters. A Lamport stamp is **8 bytes**. A vector stamp is 8 bytes per node: **40 bytes** for 5 nodes, **800 bytes** for 100 and **8,000 bytes** for 1,000. A hybrid stamp fits in 64 bits: the HLC paper says it "can be implemented using 64 bits space," with a 48-bit wall part and a 16-bit counter in its example layout.

### 2.4 Lamport clocks: causes first, nothing more

The rule fits in two lines. A node adds one to its counter before every event it performs, and puts the counter on every message it sends. When a node receives a message, it sets its counter to the larger of its own value and the message's value, plus one. That jump is the whole trick: a receive is always stamped higher than the send it answers.

```python
class Lamport:
    def __init__(self):
        self.t = 0

    def tick(self):                  # local event or send
        self.t += 1
        return self.t

    def receive(self, stamp):        # stamp rode on the message
        self.t = max(self.t, stamp) + 1
        return self.t


class Vector:
    def __init__(self, me, n):
        self.me, self.v = me, [0] * n

    def tick(self):                  # local event or send
        self.v[self.me] += 1
        return tuple(self.v)

    def receive(self, stamp):
        self.v = [max(a, b) for a, b in zip(self.v, stamp)]
        return self.tick()


def compare(a, b):
    """'before', 'after', 'same' or 'concurrent'."""
    le = all(x <= y for x, y in zip(a, b))
    ge = all(x >= y for x, y in zip(a, b))
    if le and ge:
        return "same"
    return "before" if le else "after" if ge else "concurrent"


class HLC:
    """Hybrid clock: (wall part l, counter c)."""
    def __init__(self, wall):
        self.wall, self.l, self.c = wall, 0, 0

    def tick(self):                  # local event or send
        old, pt = self.l, self.wall()
        self.l = max(old, pt)
        self.c = self.c + 1 if self.l == old else 0
        return (self.l, self.c)

    def receive(self, m):            # m = (l, c) sent along
        old, pt = self.l, self.wall()
        self.l = max(old, m[0], pt)
        if self.l == old == m[0]:
            self.c = max(self.c, m[1]) + 1
        elif self.l == old:
            self.c += 1
        elif self.l == m[0]:
            self.c = m[1] + 1
        else:
            self.c = 0
        return (self.l, self.c)
```

A tiny trace shows it. Node A does two events, the second of which sends a message, so A stamps 1 and then 2. Node B does one event of its own, stamp 1, then receives A's message stamped 2, and stamps the receive `max(1, 2) + 1 = 3`. Node C, which never hears from anyone, does an event and stamps 1. The receive is higher than the send, as promised. C's stamp of 1 tells you nothing about its relation to A's first event, which also has stamp 1.

That last point is the limit of the method, and I measured it. I generated an execution with 20 nodes and 2,000 events, sending and receiving at random, and computed the true "happened before" relation separately by following every chain of messages, which gave me an answer key for all 1,999,000 pairs of events. In this run, **79.6% of pairs were truly concurrent**.

```text
 Lamport clock results, 2,000 events, 20 nodes
 --------------------------------------------------------------
 related pairs stamped in the wrong order:          0
 pairs where stamp(a) < stamp(b):             1,851,002
   of those, truly concurrent:                1,443,104  (78.0%)
```

The guarantee held: zero related pairs were stamped backwards. But when stamp(a) is smaller than stamp(b), the odds are 78% that the events had nothing to do with each other. The implication goes only one way: if A → B then the stamp of A is smaller, and never the reverse. Lamport clocks are the right tool for a merged log, where a consistent order that respects causes is all you want, and for any rule of the form "break ties by stamp, then by node number." They are the wrong tool for asking whether two things are in conflict.

For the opening headache, this means checkout and payment pass the clock along with their requests, in a header, and each service stamps its log lines from it. The merged log then shows the request before the confirmation, every time.

### 2.5 Vector clocks: knowing what you have not seen

To detect concurrency, a stamp has to carry more than one number. A **vector clock** keeps one counter for each node. Before an event, a node adds one to its own counter. On receiving a message, it takes the larger value in each position and then adds one to its own. Two stamps compare as follows: if every position of one is at most the matching position of the other, the first came before; if neither stamp dominates, the events are concurrent. This is the same `compare` function used for shopping carts in the key-value store section, now for any events.

On the earlier trace, A's two events carry `(1,0,0)` and `(2,0,0)`. B's own event is `(0,1,0)`, and its receive of A's message is `(2,2,0)`. C's lone event is `(0,0,1)`. The send `(2,0,0)` compares as *before* the receive `(2,2,0)`. B's first event `(0,1,0)` and C's `(0,0,1)` compare as *concurrent*, as do A's first event and C's, which the Lamport stamps could not tell apart.

On the 20-node execution with its answer key, **vector clocks classified all 1,999,000 pairs exactly as the key did: zero disagreements**. They find every related pair and every concurrent pair, which Lamport stamps cannot do.

The price is the size. A stamp has one counter per node, so it grows with the cluster: 40 bytes at 5 nodes, 8,000 at 1,000. That is why systems that use vector clocks, such as the shopping cart in the key-value store section, keep them to the few nodes that coordinate a given object, and why that section measured that 99.94% of requests saw only one version: the common case needs no merging. Vector clocks are for deciding *whether* two versions conflict. What to do about the conflict is a separate question, and it is the subject of the section on mergeable data types.

### 2.6 Hybrid logical clocks: causality that looks like time

Neither design so far looks like time. A Lamport stamp of 3,512 does not say whether that was this morning or last year, which makes queries like "show me everything from the last hour" impossible, and makes it hard to compare against deadlines and expiries. Raw wall clocks look like time and put effects before causes. The hybrid logical clock, proposed by Kulkarni, Demirbas and colleagues, keeps a pair: **l**, which tracks the largest wall-clock time the node has seen, and **c**, a counter that breaks ties when l does not move. The abstract says it "combines the best of logical clocks and physical clocks."

```text
 on a local event or a send:
     old = l;  l = max(old, wall clock)
     c = c + 1 if l == old else 0
 on receiving a message stamped (lm, cm):
     old = l;  l = max(old, lm, wall clock)
     c = max(c, cm) + 1  if l == old == lm
         c + 1           if l == old only
         cm + 1          if l == lm only
         0               otherwise
```

Those are the paper's rules, and the `HLC` class above implements them. In a quick trace, a node whose wall clock reads 100 stamps two events `(100, 0)` and `(100, 1)`: the counter breaks the tie when the wall clock has not moved. It then receives a message stamped `(105, 3)` from a sender whose clock runs ahead, and stamps `(105, 4)`: it borrows the sender's wall time and keeps counting. When its own wall clock reaches 106, the next event is `(106, 0)`, and the counter resets.

The paper proves two things worth knowing. The wall part never falls behind the node's own wall clock, and it never gets further from it than the clock synchronization error, which the authors write ε: "|l.f − pt.f| ≤ ε." The stamp is therefore always a believable time of day.

I tested both claims in a simulation: 8 nodes with clocks off by up to a stated amount, 10,001 messages each taking 1 to 3 milliseconds, with stamps compared between each send and its receive.

```text
 clock     receives stamped     receives stamped   largest
 error      earlier, raw         earlier, HLC       |l - real|
 limit      wall clock           (equal or less)    (ms)
 ------     ----------------     ----------------   ---------
  0 ms          0 ( 0.0%)               0              1.0
 +-1 ms       286 ( 2.9%)               0              1.9
 +-5 ms     2,912 (29.1%)               0              4.4
 +-50 ms    4,636 (46.4%)               0             44.2
```

Raw wall clocks reproduced the problem from the start of the chapter, reversing 29% of related pairs at 5 milliseconds of error. The hybrid stamps reversed none, and the wall part stayed within about the clock error of real time, a millisecond more at worst because my wall clock counts whole milliseconds. In the same runs, the counter c grew when many events landed in the same millisecond: its largest value was 4, 7, 9 and 23 across the four settings, and its 99th percentile was 2, 3, 5 and 15. My event rate is high, with an event every half-millisecond somewhere in an 8-node system. The paper reports that in its own simulations more than 99% of events had c ≤ 4, which fits a lighter load.

What HLC does not do is detect concurrency. A hybrid stamp orders events consistently with causes, as a Lamport stamp does, and it adds real-time meaning. If you need to know whether two events conflicted, you still need a vector clock or another mechanism.

### 2.7 A real story: Spanner's clock that admits its error

Google's Spanner database takes a different route: instead of hiding clock error, it measures it and builds on it. In the Spanner paper's design, the time API, TrueTime, does not return a single instant. `TT.now()` "returns a TTinterval that is guaranteed to contain the absolute time during which TT.now() was invoked," and the underlying time references are "GPS and atomic clocks" (satellite signals and very precise reference clocks). The interval's half-width, ε, in Google's production environment "is typically a sawtooth function of time, varying from about 1 to 7 ms over each poll interval," and "ε is therefore 4 ms most of the time."

The use of the interval is the clever part. When a transaction commits, its leader assigns "a commit timestamp si no less than the value of TT.now().latest," and then, in the paper's commit wait rule, "ensures that clients cannot see any data committed by Ti until TT.after(si) is true," meaning until the chosen timestamp has definitely passed. The effect is that a transaction's timestamp is never in the future of anyone who sees its result, so timestamp order matches the real order in which transactions committed to the outside world, a property the paper's abstract calls external consistency.

The cost is waiting. Every commit pauses until the uncertainty has passed, so the length of that pause depends directly on ε, and shrinking the clock error shrinks the latency of every write. That is my reading of the rule, and not a number from the paper. Notice the contrast with the hybrid clock: HLC accepts the uncertainty and orders by causality, while TrueTime pays to remove it and orders by real time.

### 2.8 Which clock for which job?

- Merge logs, order versions, break ties: a **Lamport clock**, 8 bytes.
- Decide whether two updates conflict: a **vector clock**, with one counter per participant.
- Order events consistently with causality and still query by time of day: a **hybrid logical clock**, 64 bits.
- Make timestamp order match real-world order across clients: a **bounded-uncertainty clock with commit wait**, which needs special hardware and pays latency in every write.

### 2.9 Common misconceptions

**"A timestamp is a time."** A wall-clock timestamp is a claim by one machine about the time on it. Across machines, we measured it putting 29% of causally related pairs backwards at a 5-millisecond error.

**"Lamport clocks tell you what happened first."** They guarantee that causes get smaller stamps. In the 20-node run, 78% of the pairs where one stamp was smaller were events with no connection at all.

**"Vector clocks are expensive, so avoid them."** They cost one counter per participant. The cost is fine for a handful of coordinators and not for a thousand clients, and the answer is to limit who gets a counter.

**"Hybrid clocks make clock skew irrelevant."** They stay close to real time only as long as the skew is bounded, which is the paper's ε. A clock that jumps far ahead drags the l of every node that hears from it.

**"Atomic clocks are only for giants."** They are what lets Spanner shrink ε to a few milliseconds. Most systems accept a larger ε and use logical stamps instead, which is the point of this section.

### 2.10 What we traded away

We chose Lamport stamps and gave up the ability to tell concurrent events from related ones, in return for 8 bytes and one rule. We chose vector stamps and paid in size, one counter per participant, to learn exactly what each event had seen. We chose hybrid stamps and gave up detecting concurrency, in return for timestamps that look like time and fit in 64 bits. And where we chose bounded-uncertainty time, we paid with hardware and with a wait in every write.

*Ordering events is half of coordination; the other half is deciding who is allowed to act at all, and the previous chapter's lock showed that "who is in charge" is something a lease can only approximate, which is where the next section picks up.*

## 3. Leases, Fencing and Coordination Services

### 3.1 The headache

A payments team runs 100 copies of a service behind a registry, a list of which copies are alive. At 2 a.m. one copy dies. The registry keeps listing it for another ninety seconds, and callers keep sending it work. At 1,000 requests a second spread over 100 copies, that is about ten requests a second hitting a corpse, roughly 900 failed requests before the registry notices.

The obvious fix is to shorten the wait. The team cuts it to three seconds, and the next day the registry starts evicting healthy copies. A copy that paused for four seconds to tidy its memory looked exactly like a dead one, so it was removed, then re-added, then removed again, and traffic sloshed around the fleet.

Behind this sits a harder question. Somewhere in the system, one machine has to be in charge: the one that runs the nightly job, accepts the writes, hands out work. When that machine freezes, somebody must take over, and the old one must not wake up believing it is still in charge. The previous chapter's lock handled this with a lease and a token. This section asks where the lease's clock comes from, who decides the holder is gone, and how a whole group of machines can agree on one answer.

### 3.2 Building the vocabulary

A **heartbeat** is a small "I am alive" message a node sends on a fixed schedule. A **timeout** is how long a listener waits without hearing one before it **suspects** the sender, meaning it treats the sender as failed without being sure. Suspicion can be wrong, and that is the whole difficulty. A **failure detector** is the piece of code that turns heartbeats and timeouts into a list of suspects.

A **service registry** is a shared list of the running copies of each service and where to reach them, and **service discovery** is a caller asking that list where to send a request. A registry entry usually carries a **time to live**, or **TTL**: a countdown that each heartbeat resets, after which the entry is deleted. That entry is a lease in the sense of Chapter 19: permission that expires unless renewed.

A **coordination service** is a small, highly reliable cluster whose job is to hold such leases, lists and locks for everyone else, so that the rest of the system does not have to solve agreement itself. ZooKeeper and etcd are the two best known. They stay reliable by running **consensus**, a protocol in which a group of nodes agrees on one value even while some of them fail. A **majority** is more than half of the nodes, and the protocol only moves forward when a majority agrees. Two majorities in the same cluster always share at least one node, which is why the group can never reach two conflicting decisions at once.

Raft is the consensus protocol we will use as the example. It names three roles. A **follower** accepts instructions. A **candidate** is a follower that has stopped hearing from a leader and is asking for votes. The **leader** is the one node that accepts changes and tells the others. Time is cut into **terms**, numbered 1, 2, 3 and so on, and each term has at most one leader. The paper says "Terms act as a logical clock" in the sense of the last section: a node that sees a larger term than its own adopts it, and treats anything carrying a smaller term as out of date.

### 3.3 What must it do, and how big is it?

- Notice a dead node quickly.
- Rarely suspect a healthy node.
- Allow only one leader at a time, and make a stale leader harmless.
- Survive the loss of a minority of the coordination cluster itself.

The sizing is arithmetic on stated assumptions. A cluster of N nodes needs a majority of N divided by 2, rounded down, plus 1: 2 of 3, 3 of 5, 4 of 7. So 3 nodes tolerate 1 failure, 5 tolerate 2 and 7 tolerate 3, and adding a sixth node to a five-node cluster buys nothing, because it still needs 4 of 6 and still tolerates only 2. Heartbeat load is just as plain. If 1,000 service copies each renew a registry entry every 10 seconds, the registry takes 100 writes a second. Renewing every 30 seconds takes it to about 33.

### 3.4 Failure detection is a dial, not a switch

A listener cannot tell a dead node from a slow one. All it can do is pick a timeout, and the timeout trades detection time against false suspicions. To see the trade, we simulate one healthy node sending a heartbeat every second for 24 hours. The network adds a 10 ms base delay plus a random extra delay averaging 20 ms. And on 0.2% of beats the sender stalls for 1 to 4 seconds first, the way a garbage-collection pause (the runtime freezing the program while it reclaims memory) does.

```python
import random


def beats(hours, rng, every=1.0, pause_p=0.002):
    """Arrival times of heartbeats from a healthy node."""
    out, t = [], 0.0
    for _ in range(int(hours * 3600 / every)):
        t += every
        if rng.random() < pause_p:
            t += rng.uniform(1.0, 4.0)  # GC pause, etc.
        lag = 0.010 + rng.expovariate(1 / 0.020)
        out.append(t + lag)
    return out


def false_alarms(arrivals, timeout):
    """Count gaps long enough to suspect a live node."""
    gaps = (b - a for a, b in zip(arrivals, arrivals[1:]))
    return sum(1 for g in gaps if g > timeout)


def detect_time(timeout, every=1.0):
    """Average time from a crash to the suspicion."""
    return timeout - every / 2  # crash lands mid-interval
```

Run over 24 hours, that is 86,400 heartbeats and about 170 stalls. The table counts how often a healthy node was wrongly suspected. The detection time is the average delay before a real crash is noticed, which is the timeout minus half an interval, because a crash lands in the middle of an interval on average.

| Timeout | False suspicions in 24 h | Average time to notice a crash |
|---|---|---|
| 1.5 s | 186 | 1.0 s |
| 2 s | 186 | 1.5 s |
| 3 s | 130 | 2.5 s |
| 5 s | 1 | 4.5 s |
| 10 s | 0 | 9.5 s |

No timeout wins. Three seconds feels generous, and still wrongly suspects a healthy node 130 times a day under this stall pattern. Ten seconds is nearly silent and leaves a dead node in service for ten seconds. The honest design choice is to pick the timeout from the longest stall you are willing to forgive, and to make the cost of a wrong suspicion small, which the next two parts do.

### 3.5 The registry: an expiring list and the window it leaves

Here is the registry, in the shape most systems use.

```text
 instance --heartbeat every 10 s--> registry (TTL 30 s)
                                       |
                              entry deleted if
                              no beat for 30 s
                                       |
 caller <--list, refreshed every 5 s---+
   |
   +--> picks one address, sends the request
```

The dead copy stays visible for two overlapping delays: the TTL has to run out in the registry, and then the caller's cached copy of the list has to refresh. On average that is the TTL, minus half a heartbeat interval, plus half a refresh interval. The simulation below adds the random phases and then computes how many requests, out of 1,000 a second across 100 copies, go to the dead one.

```python
import random


def stale_window(ttl, beat, refresh, rng):
    """Seconds callers can still be sent to a dead instance."""
    last_beat_age = rng.uniform(0, beat)   # crash mid-interval
    expires_in = ttl - last_beat_age       # registry drops it
    cache_age = rng.uniform(0, refresh)    # caller list age
    return expires_in + (refresh - cache_age)


def run(ttl, beat, refresh, n=100, rps=1000, trials=20000):
    rng = random.Random(5)
    w = [stale_window(ttl, beat, refresh, rng)
         for _ in range(trials)]
    avg = sum(w) / len(w)
    bad = avg * rps / n   # requests to the dead one
    return round(avg, 1), round(bad)
```

| TTL | Heartbeat | Caller refresh | Average window | Requests to the dead copy |
|---|---|---|---|---|
| 90 s | 30 s | 30 s | 89.9 s | about 899 |
| 30 s | 10 s | 30 s | 39.9 s | about 399 |
| 30 s | 10 s | 5 s | 27.5 s | about 275 |
| 10 s | 3 s | 5 s | 11.0 s | about 110 |

Tightening the TTL helps, and so does refreshing the caller's list more often, but each costs something. The first raises false evictions, as the previous table showed. The second multiplies reads on the registry. The caller has a cheaper defense that needs no tuning: when a request to one address fails, retry on another and remember the failure for a few seconds. The registry gives approximate truth, and the caller corrects the rest on the spot.

### 3.6 A real story: when Eureka decided not to believe itself

Netflix's Eureka is a registry of this kind. Its documentation describes a safeguard called self-preservation: if the renewals it receives fall below a threshold, "the server stops expiring instances to protect the current instance registry information." The threshold is a configurable percentage, 85% by default, of the heartbeats it expects.

The reasoning is sound. If a network problem cuts off many instances at once, it is more likely that the registry's view is broken than that most of the fleet died together. Deleting everything would turn a partial outage into a total one, so the registry holds on to what it has. A write-up republished on DZone gives the cost: with the defaults it lists (a 30-second heartbeat and a 90-second expiry), a down instance "remains active in the server registry" for as long as the mode lasts, and the author calls it "a false-positive most of the time" and suggests turning it off unless network glitches are common. That is an opinion from one blog author. What the design shows is the trade in miniature: a registry that stops forgetting is safe against mass false eviction and unsafe against stale entries, so callers must still retry.

### 3.7 Coordination services: leases that agree

The registry's lease is kept by one server. If that server is the thing that fails, the lease means nothing. A coordination service keeps the same kind of lease on a cluster that agrees on every change, which makes it safe to build locks and leader choice on top. ZooKeeper's building blocks are few.

A **session** ties a client to the cluster. The client must be heard from within the session timeout, which the Programmer's Guide says must be "a minimum of 2 times the tickTime" and "a maximum of 20 times the tickTime" (the tick is the cluster's base time unit). An **ephemeral node** is a named entry that "exists as long as the session that created the znode is active," and the cluster deletes it when the session ends. A **sequence node** gets a counter appended by the cluster: "10 digits with 0 (zero) padding." A **watch** is "a one-time trigger, sent to the client that set the watch," telling it that something changed.

From these, the documented leader election recipe is short. Every candidate creates an ephemeral, sequential node. The one holding the lowest number is the leader. Every other candidate watches only the node just below its own, because, in the recipe's words, "To avoid the herd effect, it is sufficient to watch for the next znode down." The **herd effect** is every waiting client waking at once when the leader dies, and all stampeding the cluster with the same query.

```text
  /election/n_0000000007   leader   (client A)
  /election/n_0000000008   watches 7  (client B)
  /election/n_0000000009   watches 8  (client C)

  A's session ends -> node 7 deleted -> only B wakes.
  B checks the list; it is now lowest: B leads.
```

Notice what is still missing. A's session ended because the cluster stopped hearing from A within the timeout. A may not know that. The ZooKeeper guide says the client "will not be notified of the session expiration until/unless it is able to re-establish a connection." So for a while there can be a new leader B and an old leader A who still believes. The recipe's own notes add that its nodes "do not imply that the creator of this znode is aware that it is the current leader."

### 3.8 Terms and fencing: making the old leader harmless

This is the same hazard as the paused lock holder in Chapter 19, and it has the same cure. Each successive leader gets a larger number, and every resource it writes to remembers the largest number it has seen and refuses anything lower. In Raft that number is the term. In a lock service it is a counter that increases with each grant. The old leader wakes up, sends a write stamped with term 4, and the storage, which has already seen term 5, rejects it.

```text
  leader A (term 4) --pause--. . . . . . . . . wakes, writes
                                                  |
  leader B (term 5) ------------write----> store  |  term 4 < 5
                                           max=5  +--> REJECTED
```

The lease does not prevent two believers. It makes the period of belief short. The fence makes the extra believer harmless. You need both, and the fence has to be checked by the resource, because the old leader cannot be trusted to check itself.

### 3.9 How a group picks a leader without a referee

Raft's election has to work with no referee. When a follower hears nothing from the leader for an election timeout, it becomes a candidate: it adds 1 to its term, votes for itself and asks the others for votes. Each node votes for at most one candidate per term, "on a first-come-first-served basis," and a candidate that collects "votes from a majority of the servers in the full cluster for the same term" is the leader. Because of the majority rule, at most one candidate can win a term.

The danger is a **split vote**: two candidates start at the same moment, each collects some votes, and neither reaches a majority. Everyone times out and tries again, and if they time out together again, they split again. The paper's remedy is to make the timeouts random: "election timeouts are chosen randomly from a fixed interval (e.g., 150-300ms)." In the paper's measurements, without randomness election "consistently took longer than 10 seconds," and with just 5 ms of randomness the median downtime fell to 287 ms.

We can watch the same effect in a small simulation: five nodes, the old leader dead, so four live nodes and a majority of three. A message takes 1 to 5 ms to arrive. Each live node's timeout is drawn from the range we choose, at the moment the leader dies.

```python
import heapq
import random


def elect(lo, hi, rng, live=4, need=3, cap=10.0):
    """Leader just died. Returns (seconds, rounds) or None."""
    term = [1] * live
    voted = [None] * live
    votes = [0] * live
    role = ["F"] * live
    gen = [0] * live
    q, seq = [], 0

    def push(t, ev):
        nonlocal seq
        seq += 1
        heapq.heappush(q, (t, seq, ev))

    def arm(n, now):
        gen[n] += 1
        push(now + rng.uniform(lo, hi), ("tmo", n, gen[n]))

    def hop():
        return rng.uniform(0.001, 0.005)

    def step_down(n, t):
        term[n], voted[n], role[n] = t, None, "F"

    for n in range(live):
        arm(n, 0.0)
    while q:
        now, _, ev = heapq.heappop(q)
        if now > cap:
            return None
        if ev[0] == "tmo":
            n = ev[1]
            if ev[2] != gen[n]:
                continue
            term[n] += 1
            role[n], voted[n], votes[n] = "C", n, 1
            arm(n, now)
            for m in range(live):
                if m != n:
                    push(now + hop(), ("req", m, n, term[n]))
        elif ev[0] == "req":
            _, m, n, t = ev
            if t > term[m]:
                step_down(m, t)
            ok = t == term[m] and voted[m] in (None, n)
            if ok:
                voted[m] = n
                arm(m, now)
            push(now + hop(), ("rep", n, t, ok))
        else:
            _, n, t, ok = ev
            if role[n] == "C" and t == term[n] and ok:
                votes[n] += 1
                if votes[n] >= need:
                    return now, term[n] - 1
    return None


def trial(lo, hi, runs=2000, seed=3):
    rng = random.Random(seed)
    res = [elect(lo, hi, rng) for _ in range(runs)]
    ok = sorted(r for r in res if r)
    if not ok:
        return runs, 0, None, None, None
    times = [r[0] for r in ok]
    split = sum(1 for r in ok if r[1] > 1)
    return runs, len(ok), times[len(times) // 2], \
        times[int(len(times) * 0.99)], split
```

Each row is 2,000 elections. A "round" is one attempt at a term, and a split means the election needed more than one round. The 99th-percentile time is the one that 99% of elections beat, so it shows the unlucky tail.

| Timeout range | Elected within 10 s | Median time to leader | 99th-percentile time | Elections that split |
|---|---|---|---|---|
| 150-150 ms (no randomness) | 0 of 2,000 | none | none | never settled |
| 150-155 ms | 2,000 | 459 ms | 1.83 s | 1,605 (80%) |
| 150-170 ms | 2,000 | 160 ms | 481 ms | 393 (20%) |
| 150-300 ms | 2,000 | 181 ms | 370 ms | 48 (2.4%) |

With identical timeouts, no election finished in the 10-second cap, matching the paper's finding. A little randomness fixes most of it, and a wider range removes nearly all splits at a small cost in median time: 181 ms against 160 ms, with a tail more than a second shorter than the narrow range's. The numbers differ from the paper's, since our message delays, node count and measurement point are our own assumptions, but the shape is the same.

### 3.10 Which tool for which job?

- Keep a list of live instances: a **registry with TTL entries**, plus caller-side retries.
- Run one copy of a job, or one writer: a **lease from a coordination service**, with a fencing number checked by the resource.
- Pick a leader among your own nodes: **consensus** with randomized timeouts, usually through a library or a coordination service rather than code of your own.
- Keep the coordination cluster itself small and close together: **3 or 5 nodes**, since every change needs a majority round trip.

### 3.11 Common misconceptions

**"A lease guarantees only one leader."** It guarantees the lease has one holder at a time as the cluster sees it. The old holder may still be running, which is why the resource must check a fencing number.

**"A shorter timeout is a safer timeout."** Safer against a dead node, riskier against a slow one. In our 24-hour run, 3 seconds produced 130 false suspicions and 5 seconds produced 1.

**"Randomness in the election is a hack."** It is the mechanism. Without it, identical timers split the vote every round and the cluster never elects a leader in our run.

**"More coordination nodes means more safety."** Going from 5 to 6 nodes raises the majority from 3 to 4 and tolerates the same 2 failures. Odd sizes are the efficient ones.

**"The registry always tells the truth."** It tells you what was true a TTL ago, and with a self-preservation mode it can tell you what was true before a network fault. Callers must retry.

### 3.12 What we traded away

We chose short TTLs and paid in false evictions. We chose long ones and paid in minutes of traffic to dead copies. We moved leases into a coordination service and paid with a small cluster that every write must pass through, and a dependency the whole system now shares. We chose consensus with random timeouts and accepted a brief gap with no leader after every failure.

*A coordination service stays correct because every change needs a majority to agree, and that idea of "enough nodes to count" shows up again whenever data is copied: how many replicas must a read or a write touch, and what repairs the ones that fall behind is the subject of the next section.*

## 4. Quorums, Read Repair and Anti-Entropy

### 4.1 The headache

A support team looks up a customer's address in a store that keeps three copies of every record and was configured, by the book, to write to 2 copies and read from 2. The customer changes the address and gets a confirmation. A minute later the agent's screen shows the new address, then the old one, then the new one again as she refreshes.

Nothing was lost and nothing was misconfigured, and the rule the team relied on, "write to 2, read from 2, so you always see the latest," is only half true. Worse, a node that was down for five hours comes back holding five-hour-old data for every record nobody touches, and nobody will notice until one of those records is finally read.

Chapter 19's key-value store introduced the quorum rule, read repair and anti-entropy. This section goes to the places where those ideas stop short: what the rule does not promise, what happens when "write to 2" lands on the wrong 2 machines, and how fast the repairs really work.

### 4.2 Building the vocabulary

Data is kept as **replicas**, identical copies on different nodes. **N** is the number of replicas of each record, **W** is how many must confirm a write before it is reported successful, and **R** is how many are asked on a read. A **quorum** setting satisfies **R + W > N**, so that any set of R replicas and any set of W replicas must overlap in at least one node. A **stale read** returns a value that has already been replaced by a newer one.

A **sloppy quorum** relaxes the rule when the nodes responsible for a record are unreachable: the write goes to other healthy nodes instead, so that it can still succeed. The stand-in node keeps a **hint**, a note saying "this belongs to node A, deliver it when A returns," and the delivery is called **hinted handoff**. The nodes that normally own a record are its **home replicas**.

**Read repair** is fixing stale copies as a side effect of reads: the reader compares what the replicas returned, and writes the newest value back to the ones that lag. **Anti-entropy** is a background process in which replicas compare their contents and copy over whatever differs, whether or not anyone is reading. To compare cheaply they use a **Merkle tree**: a tree of hashes in which each leaf covers a bucket of keys and each parent hashes its children, so matching roots prove two replicas identical without listing the keys. A **hash** is a short fingerprint of data, and a **digest** is a hash used this way.

### 4.3 What must it do, and how big is it?

- Reads should usually see the latest acknowledged write.
- Writes should succeed with one replica down.
- Replicas that fall behind should catch up without an operator.
- Repair traffic should be small when few records differ.

The sizing is arithmetic. With N = 3, W = 2 and R = 2, one node can be down for reads and writes, and a write is acknowledged at the speed of the second-fastest replica, not the slowest. Storage is 3 times the data: 100 GB of records takes 300 GB. A Merkle tree over 1 million keys with 65,536 leaf buckets has 131,071 nodes in all, and each leaf covers about 15 keys.

### 4.4 What R + W > N promises, and what it does not

The promise is narrow. Once a write has been acknowledged, W replicas hold it. Any read of R replicas must touch at least one of those W, because R + W > N leaves no room for the two sets to miss each other. So a read that starts after the acknowledgement sees the write or something newer.

We can test that. The simulation sends a write to 3 replicas, each receiving it after a random delay averaging 10 ms, acknowledges once W of them have it, then reads R random replicas, either immediately or 10 ms later.

```python
import random


def arrivals(rng, n=3, mean=0.010):
    """When the write reaches each replica (seconds)."""
    return [rng.expovariate(1 / mean) for _ in range(n)]


def sees_new(arr, picked, t):
    """Does any picked replica hold the write at time t?"""
    return any(arr[i] <= t for i in picked)


def stale_after_ack(w, r, gap, runs=100_000, seed=2):
    """Read starts `gap` s after the write is acknowledged."""
    rng = random.Random(seed)
    stale = 0
    for _ in range(runs):
        arr = arrivals(rng)
        ack = sorted(arr)[w - 1]          # w-th replica replied
        pick = rng.sample(range(3), r)
        stale += not sees_new(arr, pick, ack + gap)
    return stale / runs


def inversions(r=2, runs=100_000, seed=4):
    """Reader 1 sees new data, then reader 2 sees old."""
    rng = random.Random(seed)
    bad = 0
    for _ in range(runs):
        arr = arrivals(rng)
        t1 = rng.uniform(0, 0.030)
        a = sees_new(arr, rng.sample(range(3), r), t1)
        b = sees_new(arr, rng.sample(range(3), r), t1 + 0.001)
        bad += a and not b
    return bad / runs
```

The table counts reads that missed the write.

| W | R | R + W > N? | Stale reads, immediately after ack | Stale reads, 10 ms after ack |
|---|---|---|---|---|
| 1 | 1 | no | 66.3% | 24.4% |
| 2 | 1 | no | 33.3% | 12.2% |
| 1 | 2 | no | 33.2% | 4.4% |
| 2 | 2 | yes | 0.0% | 0.0% |
| 3 | 1 | yes | 0.0% | 0.0% |
| 1 | 3 | yes | 0.0% | 0.0% |

The three rows that satisfy the rule are never stale, as the argument says. The three that do not are stale a third to two thirds of the time right after the acknowledgement, and the staleness shrinks as the write spreads to the remaining replicas. This is the "eventual" in eventual consistency, measured.

The fine print is that the guarantee starts at the acknowledgement. During the write, while some replicas have it and some do not, a read can go either way. We ran the same replicas with W = 2 and R = 2, and had two readers read one after the other, 1 ms apart, at random moments in the first 30 ms of a write. In **2.91%** of runs the first reader saw the new value and the second saw the old one. That is the flickering address from the opening: the quorum rule holds, and a user still sees time run backwards.

The cure, from our reasoning and not from a measurement here, is to make a read finish the job: when a read sees the new value on fewer than W replicas, it writes that value back to a quorum before returning. Then nobody can read the new value and be followed by the old one. It costs an extra round trip on those reads.

### 4.5 When "write to 2" lands on the wrong 2

A strict quorum requires the home replicas. A sloppy quorum does not, and the reason it exists is availability. In the Dynamo design, as a course's lecture notes summarize it, when home node A is down during a write, "send replica to D," and D "is hinted that the replica is belong to A and it will deliver to A when A is recovered." The same slides call the result "always writeable."

```text
  home replicas: A  B  C           stand-in: D
  write, W = 2:   X  .  ok         ok (hint: for A)
  reader asks A and B ------------> both stale
  later:   D --- hint delivered ---> A
```

Look at what happened to the arithmetic. The write was acknowledged by C and D, two nodes, so W = 2 was met. A reader asking A and B, two nodes, so R = 2, has touched neither of them. R + W = 4 is greater than N = 3 and the sets did not overlap, because D is not one of the three home replicas. Until the hint arrives, a read of the home replicas returns the old value, and a sloppy quorum is therefore not a quorum in the sense of the last section. It trades the overlap guarantee for the ability to accept writes.

Hints are also finite. Cassandra's documentation says hints are kept "for up to `max_hint_window_in_ms` of downtime (defaults to `3 hours`)," and that "Hints, like read-repair, are best effort and not an alternative to performing full repair." A node that stays down for five hours has missed two hours of writes that no one is holding for it. Something else must close that gap.

### 4.6 Read repair: only as fast as the reads

Read repair is free, since the read already contacted the replicas, and it is precise, since it fixes exactly the record that was found stale. But it only reaches records that are read. To see how that plays out, we simulate 100,000 records, each written once, with a 10% chance that each of the two follower replicas misses the write. A record is then divergent if either follower missed it: expected 1 − 0.9 × 0.9 = 19%. Reads follow a skewed popularity, where the k-th most popular record gets reads in proportion to 1/k, and each read repairs the record it touches.

```python
import random


def zipf_weights(n, s=1.0):
    return [1 / (k + 1) ** s for k in range(n)]


def diverged_after_writes(keys, drop, rng):
    """Each key is written once; 2 followers may miss it."""
    bad = set()
    for k in range(keys):
        if rng.random() < drop or rng.random() < drop:
            bad.add(k)
    return bad


def read_repair(bad, keys, reads, rng, chunk=100_000):
    """Each read touches all 3 copies and fixes a stale one."""
    cum, acc = [], 0.0
    for x in zipf_weights(keys):
        acc += x
        cum.append(acc)
    left, done = set(bad), 0
    marks = {}
    while done < reads:
        got = rng.choices(range(keys), cum_weights=cum, k=chunk)
        left.difference_update(got)
        done += chunk
        marks[done] = len(left)
    return marks
```

The run started with 18,967 divergent records (19.0%), and as reads accumulated:

| Reads so far | Records still divergent |
|---|---|
| 0 | 18,967 |
| 100,000 | 14,306 |
| 1,000,000 | 3,607 |
| 3,000,000 | 389 |

Hot records heal within a few reads. The coldest ones, read once every few million requests, can stay divergent for as long as it takes someone to ask. These are exactly the records you cannot afford to find out about later: the archived order, the rarely used account, the one the auditor will pull. Read repair keeps the popular data tidy and promises nothing about the rest.

### 4.7 Anti-entropy: the safety net, and when it stops being cheap

Anti-entropy does not wait for reads, and it uses the Merkle tree so that two replicas can find their differences without comparing every key. They compare root hashes. If the roots match, the replicas are identical and the comparison ends there. If they differ, the replicas compare the two children, and descend only into the children whose hashes differ, until they reach the leaf buckets that differ. Then they stream those buckets.

The cost depends on how many records differ. We built the comparison for a tree of 65,536 leaves over 1 million keys, scattered differences at random, and counted the hash comparisons and the buckets to stream.

```python
import random


def compare(diff_leaves, depth):
    """Walk down from the root, opening only differing nodes.
    Returns (hashes exchanged, leaf buckets to stream)."""
    hashes = 1                       # the two roots
    level = {0}                      # differing nodes
    for d in range(1, depth + 1):
        hashes += 2 * len(level)     # compare both children
        shift = depth - d
        below = {leaf >> shift for leaf in diff_leaves}
        kids = {c for i in level for c in (2 * i, 2 * i + 1)}
        level = kids & below         # children that differ
    return hashes, len(level)


def spread(diff_keys, buckets, rng):
    """Differing keys land in random leaf buckets."""
    return {rng.randrange(buckets) for _ in range(diff_keys)}
```

| Differing keys | Hashes exchanged | Buckets to stream | Share of all buckets |
|---|---|---|---|
| 10 | 251 | 10 | 0.0% |
| 1,000 | 12,245 | 986 | 1.5% |
| 100,000 | 127,877 | 51,245 | 78.2% |
| 190,000 | 130,881 | 61,893 | 94.4% |

With 10 differences, the tree finds them with 251 comparisons instead of reading a million keys. With 1,000, it is still cheap. With 100,000 differences, 78% of the buckets contain at least one, so the tree has almost nothing to rule out: it exchanged nearly all of its 131,071 nodes and the replicas must stream most of the data anyway. The last row is the 19% divergence from the previous experiment, and anti-entropy there moves 94% of the buckets.

The practical conclusion is that anti-entropy is cheap when it runs often and expensive when it runs rarely, since differences pile up while nobody is looking. That is my reasoning from the table, and it matches the documentation's warning that hints and read repair are no substitute for running repair.

### 4.8 A real design story: three repairs, three jobs

Dynamo-style systems divide the work as the experiments suggest. Hinted handoff closes short gaps, within a window measured in hours: the Cassandra documentation puts the default at 3 hours. Read repair keeps frequently read data aligned and costs almost nothing. Anti-entropy repair is what ultimately guarantees convergence, and the same documentation says hints "do not guarantee eventual consistency like anti-entropy repair does." An operator who disables the third because it is expensive is relying on the first two to cover cold data and long outages, which the tables above show they cannot do. That is a design lesson from reading the documentation and our experiments, and not a report of a specific outage.

### 4.9 Which tool for which job?

- See your own acknowledged write: **R + W > N**, with the read starting after the acknowledgement.
- Avoid read-after-read going backwards: **write back to a quorum on reads**, accepting an extra round trip.
- Stay writable through a short node outage: a **sloppy quorum with hints**, accepting that home replicas may be stale until delivery.
- Keep hot data aligned: **read repair**.
- Guarantee that cold data and long outages converge: **scheduled anti-entropy repair**, run often enough that few records differ.

### 4.10 Common misconceptions

**"R + W > N means reads are always fresh."** It means reads that start after an acknowledged write see it. We measured 2.91% of back-to-back reads going from new to old during the write.

**"A sloppy quorum is a quorum with a fallback."** The fallback nodes are outside the home set, so the overlap argument no longer applies, and reads of the home replicas can return old data until the hint arrives.

**"Read repair keeps everything consistent."** It keeps what is read consistent. In our run, 389 records were still divergent after 3 million reads.

**"Merkle trees make repair cheap."** They make it cheap when few records differ. At 19% divergence the comparison read 94% of the buckets.

**"Hints replace repair."** The documentation says directly that they do not, because they expire.

### 4.11 What we traded away

We chose R + W > N and paid in latency: every read and write waits for more than one replica. We chose sloppy quorums and gained the ability to write while replicas are down, at the cost of stale reads until the hint lands. We left cold data to anti-entropy and paid in background traffic that has to run regularly, because it is cheap only while few records differ.

*Every choice in this section moved a dial between always answering and always being right, and the next section names that dial and asks what it means to pick a setting for each operation rather than for the whole system.*

## 5. Consistency Versus Availability

### 5.1 The headache

An online shop keeps its stock count in a database with copies in two data centers. On a Tuesday, the cable between the two buildings is cut. The shop's engineers now face the question the whole chapter has been leading to, and they have about a minute to answer it. Do the two sides keep selling and trust that the counts will reconcile later, or does one side stop selling until the cable is back?

Whichever they pick, someone is unhappy. If both sides keep selling, a customer may be told "in stock" for an item that the other side sold a second ago. If one side stops, every customer who lands on that side sees an error page, though the machines serving them are perfectly healthy.

The famous name for this is the CAP theorem, and it is usually quoted as "pick two of three." That phrase has misled more designers than it has helped. This section pins down what the theorem says, measures what each choice costs in a concrete partition, and then shows that the more common trade-off happens when nothing is broken at all.

### 5.2 Building the vocabulary

**Consistency**, in this section, means the strongest sense of the word, called **atomic** or **linearizable**: the data behaves as if there were one copy, and every operation takes effect at a single instant within one agreed order. A read after a completed write sees that write, always. **Availability** means "every request received by a non-failing node in the system must result in a response," in the definition used by Gilbert and Lynch, who proved the theorem in 2002. A **partition** is a network break in which "the network will be allowed to lose arbitrarily many messages sent from one node to another," in their wording.

The theorem says it is impossible for a system to give both consistency and availability in every execution that includes a partition. Its proof covers an idealized model, and its terms are narrower than everyday use. The paper puts no time limit on the answer, but it does require every non-failing node to give one, so a system that refuses requests on one side of the cut does not meet its definition of "available."

Weaker promises sit between full consistency and none. **Eventual consistency** says that if writes stop, all copies converge. **Causal consistency** adds that an effect is never seen before its cause, which is the ordering of Section 2. And three **session guarantees** apply to one client's own view: **read-your-writes** (you see your own updates), **monotonic reads** (once you have seen a value, you never see an older one) and the like. **Latency** is how long an operation takes.

### 5.3 What must it do, and how big is it?

- State exactly what a reader may see, per operation.
- Give a defined behavior during a partition.
- Keep everyday latency low.
- Return to a correct state after the partition ends.

The sizing here is a handful of round-trip times. We will use an illustrative setup of three regions, which are assumptions and not measurements of any provider: a round trip of 70 ms between regions A and B, 90 ms between A and C, and 150 ms between B and C, with 1 ms to reach a local replica.

### 5.4 The theorem in a partition: what each choice costs

Take five nodes split by the cut into groups of 3 and 2, and 200 orders a second for one product with 100,000 units, each order reaching a random node. Two policies are possible. A **consistency-first** system accepts an order only where a majority of the five nodes can confirm it, so only the group of 3 serves, and the group of 2 refuses. An **availability-first** system accepts orders everywhere and, when the cable is repaired, resolves conflicts with **last-write-wins**: the copy with the newest timestamp is kept and the other is discarded.

```python
import random


def partition_run(rng, seconds=60, rps=200):
    """5 nodes split 3|2; each order reaches a random node.
    Returns (majority orders, minority orders, lost by LWW)."""
    side = [0, 0]                   # orders taken by each side
    newest = [0.0, 0.0]             # last write, per side
    t = rng.expovariate(rps)
    while t < seconds:
        s = 0 if rng.random() < 3 / 5 else 1
        side[s] += 1
        newest[s] = t
        t += rng.expovariate(rps)
    # Heal by last-write-wins: one side's state survives.
    keep = 0 if newest[0] >= newest[1] else 1
    return side[0], side[1], side[1 - keep]
```

Averaged over 2,000 simulated 60-second partitions, the numbers are as follows.

| Policy | Orders accepted | Orders refused | Accepted orders later lost |
|---|---|---|---|
| Consistency-first (majority only) | 7,199 | 4,799 | 0 |
| Availability-first, last-write-wins | 11,998 | 0 | 5,773 |

The availability-first system looked perfect for a minute: every customer got a confirmation. Then, after healing, it kept one side's stock count and dropped the other's, so about 48% of the orders it had confirmed were not reflected in the count. In individual runs the loss was between 4,545 and 7,470 orders, depending on which side happened to write last. The consistency-first system refused 40% of customers, and everything it confirmed stayed true.

Neither is a mistake. A bank balance wants the first, and a "like" counter can live with the second. The mistake is the middle: picking availability and then discovering that last-write-wins is a lossy way to merge. Section 7 returns to this with data types that merge without losing anything.

### 5.5 What "pick two of three" got wrong

Eric Brewer, who proposed the original conjecture, wrote a retrospective with the title "CAP Twelve Years Later: How the 'Rules' Have Changed." In it: "The '2 of 3' formulation was always misleading because it tended to oversimplify the tensions among properties." His first correction is practical: "because partitions are rare, there is little reason to forfeit C or A when the system is not partitioned." And the choice is not one setting for the whole system: subsystems can make different choices, down to "the operation or even the specific data or user involved."

His recipe has three steps: "detect partitions, enter an explicit partition mode that can limit some operations," and "initiate a recovery process to restore consistency and compensate for mistakes made during a partition." In the shop, that means selling continues in partition mode but only up to a safe stock limit on each side, and compensation, such as an apology and a refund, handles the rare oversell. The Gilbert and Lynch paper also gives room for this: it defines a weaker guarantee in which stale reads are allowed during a partition but only for a bounded time once messages flow again.

### 5.6 The tradeoff that never goes away: latency

A partition is rare. A far-away replica is permanent. Daniel Abadi's paper on the subject points out that CAP "has become increasingly misunderstood and misapplied," since "many designers incorrectly conclude that the theorem imposes certain restrictions on a DDBS during normal system operation" (a DDBS is a distributed database system). His version, PACELC, adds the case that dominates everyday life: "if there is a partition (P), how does the system trade off availability and consistency (A and C); else (E), when the system is running normally in the absence […], does the system trade off latency (L) and consistency (C)?" The name PACELC is those letters in order, and the ellipsis marks words the source I read elided. He is blunt that "this tradeoff exists even when there are no network partitions."

Under our three-region assumptions the trade is easy to read. A client in region B reading from a local replica takes about 1 ms. A strongly consistent read that must ask the leader in region A takes about 70 ms plus the local hop, and a client in region C asking the same leader takes about 90 ms. A write acknowledged by a majority of the three regions, coordinated from C, waits for the nearest other region, which is A at 90 ms. These are straight arithmetic on the assumed round trips.

What does the local read cost in freshness? We simulate it. A key is written in region A at a steady rate. Each write reaches region B after 35 ms plus a random delay averaging 15 ms. A read at B at a random moment is stale if the newest write has not yet arrived.

```python
import random


def lag(rng):
    """Seconds for a write to reach the far region."""
    return 0.035 + rng.expovariate(1 / 0.015)


def stale_local_reads(writes_per_s, rng, reads=200_000):
    """Fraction of local reads that miss the newest write."""
    gap = 1 / writes_per_s
    stale = 0
    for _ in range(reads):
        # newest write began x seconds ago
        x = rng.uniform(0, gap)
        stale += lag(rng) > x
    return stale / reads
```

| Writes per second to that key | Local reads that are stale |
|---|---|
| 0.1 | 0.5% |
| 1 | 5.0% |
| 10 | 49.7% |

A quiet key is almost always fresh at a local replica, and a hot key is stale about half the time. That is why "eventual consistency is fine" and "eventual consistency is not fine" are both true: the answer depends on the data's write rate and on what the reader does with it. Abadi sorts real systems by their defaults: "The default versions of Dynamo, Cassandra, and Riak are PA/EL systems," while "Fully ACID systems such as VoltDB/H-Store and Megastore are PC/EC." Those classifications are his, as of his 2012 paper, and defaults can be changed per deployment.

### 5.7 Buying back what users notice: session guarantees

Most of the pain from weak consistency is a user noticing that their own action vanished or their screen went backwards. Those two complaints can be fixed for one client without strengthening anything for everyone. We simulate a client that writes at time 0, then reads at 20 ms and again at 40 ms, on a cluster of 3 replicas where the leader has the write immediately and the other two apply it after a random delay averaging 50 ms. One policy reads a random replica each time. The other attaches a **version token**, a note of the version the client has already seen, to each read: a replica that has not reached that version is skipped, and the read goes to the leader instead.

```python
import random


def applied_at(rng, n=3, mean=0.050):
    """Time each replica applies the write (0 = leader)."""
    late = [rng.expovariate(1 / mean) for _ in range(n - 1)]
    return [0.0] + late


def trial(rng, policy, t1=0.020, t2=0.040):
    """Write at 0, read at t1, read again at t2.
    Returns (missed own write, went backwards, fallbacks)."""
    ap = applied_at(rng)
    seen_new = []
    fallback = 0
    for t in (t1, t2):
        r = rng.randrange(3)
        if policy == "token" and ap[r] > t:
            r, fallback = 0, fallback + 1       # ask the leader
        seen_new.append(ap[r] <= t)
    missed = not seen_new[0]
    back = seen_new[0] and not seen_new[1]
    return missed, back, fallback


def run(policy, runs=100_000, seed=6):
    rng = random.Random(seed)
    out = [trial(rng, policy) for _ in range(runs)]
    miss = sum(o[0] for o in out) / runs
    back = sum(o[1] for o in out) / runs
    fall = sum(o[2] for o in out) / (2 * runs)   # per read
    return [round(100 * x, 1) for x in (miss, back, fall)]
```

| Policy | First read missed own write | Second read older than first | Reads redirected to leader |
|---|---|---|---|
| Random replica | 44.8% | 13.3% | 0% |
| Version token | 0% | 0% | 37.5% |

Reading a random replica missed the client's own write 44.8% of the time and went backwards in 13.3% of the pairs. With the version token, both problems disappear, and the price is that 37.5% of reads in this very short window had to go to the leader. A real system would see that share fall as time since the write grows, so the extra work lands on the first moments after a write. That is the economy of a session guarantee: pay a little extra, only for the client that needs it, only when it needs it.

### 5.8 A real design story: the same system, different settings

A single product can use several settings at once. In Abadi's classification, MongoDB is PA/EC and PNUTS is PC/EL, which says that the labels describe defaults rather than whole systems. Brewer's recommendation fits the shop in this section's opening: the product page reads stock from a local copy and is allowed to be a little stale. Checkout reads and decrements stock with a majority and refuses during a partition. The browsing path chose latency and availability, the checkout path chose consistency, and one database serves both. The shop example is ours; the classification of the systems is Abadi's.

### 5.9 Which setting for which operation?

- Money, stock limits, unique names: **consistency-first**, accepting refused requests during a partition.
- Browsing, feeds, counters of likes: **availability-first** with a merge that does not lose updates, accepting staleness.
- A user's own view of their own actions: **session guarantees** by version token or sticky routing.
- A cross-region read that must be fresh: **read at the leader**, accepting the round trip.
- Anything in partition mode: **limit and compensate**, as in Brewer's three steps.

### 5.10 Common misconceptions

**"CAP means you pick two of three."** Partitions are not optional in a network, and Brewer himself calls the "2 of 3" framing misleading. The real choice, during a partition, is between consistency and availability.

**"Our system is CP, so it is always consistent."** The theorem constrains behavior during a partition. Everyday consistency also depends on latency settings, as in PACELC.

**"Eventually consistent means mostly right."** In our simulation, a key written 10 times a second was stale at a local replica about half the time.

**"Availability-first systems lose data on purpose."** They lose it by the merge rule. Last-write-wins dropped about 48% of the confirmed orders in our partition run, and a better merge would not.

**"Weak consistency can't give users a sane view."** A version token removed both complaints in our run.

### 5.11 What we traded away

We chose consistency-first and paid in refused requests during a partition and in round trips every day. We chose availability-first and paid in stale reads and, with a crude merge, in lost updates. We bought back sanity for individual users with session guarantees and paid in extra work on the leader, concentrated right after writes.

*Exact answers cost coordination, and coordination is what the cheap choices above tried to avoid; the next section looks at structures that give up exactness on purpose, to answer "how many?" and "have we seen this?" in a few kilobytes.*

## 6. Probabilistic Data Structures

### 6.1 The headache

A video site wants one number on its dashboard: how many different people watched today. The straightforward way is to keep a set of user IDs and report its size. With 100 million viewers and 8 bytes per ID, that is 800 MB for a single counter, and the site has thousands of such counters, one per video, per country, per hour. The set also lives on one machine, while the views arrive at fifty.

Next to it sits a second dashboard tile, response time, and it shows a number that is plainly wrong. Each of the fifty machines reports its own 99th-percentile latency, the dashboard averages the fifty numbers, and the average is a figure that no user ever experienced.

Both headaches have the same shape. The exact answer needs far more memory, or far more communication, than the question deserves. The fix is a small summary that answers one kind of question approximately, with an error the designer chooses in advance, and which, as a bonus, can be combined across machines.

### 6.2 Building the vocabulary

A **stream** is a sequence of events too large to store, seen once. A **sketch** is a small summary of a stream that answers one kind of question approximately, using a fixed amount of memory that does not grow with the stream. A **hash** is a function that turns any item into a number that looks random, so equal items always give equal numbers and different items almost never do.

Three questions come up constantly, and each has a standard sketch. **Cardinality** is the number of distinct items, and **HyperLogLog** estimates it. **Frequency** is how many times one particular item appeared, and the **Count-Min sketch** estimates it. A **quantile** is the value below which a given share of observations fall: the median is the 0.5 quantile, and the **99th percentile** is the 0.99 quantile, the latency that 99% of requests beat. **DDSketch** is one design for estimating quantiles.

Chapter 19's Bloom filter, which answers "have we seen this URL?", is the same species. What differs between them is the kind of error, so the one thing to ask of any sketch is: *when it is wrong, which way, and by how much?*

### 6.3 What must it do, and how big is it?

- Use memory that does not grow with the data.
- State its error before you run it.
- Combine across machines without shipping the raw data.

Sizing, on stated assumptions: an exact set of 100,000 IDs at 8 bytes each is 800 KB. Exact quantiles need every value, so 86,000 latency samples are 86,000 numbers. The sketches below answer the same questions in a few kilobytes, and the sections show how much error that buys.

### 6.4 HyperLogLog: counting distinct items by rare coincidences

The idea comes from a coin-flip fact. Hash each item to a long string of random bits. A string that starts with one zero happens half the time, with two zeros a quarter of the time, with ten zeros about one time in a thousand. So if the longest run of leading zeros you have seen is ten, you have probably seen on the order of a thousand distinct items. Duplicates change nothing, because the same item always hashes to the same string.

One longest run is a noisy guess. HyperLogLog therefore splits the items into **m registers**, small counters, by the first bits of the hash, keeps the longest zero-run per register, and combines the registers with a kind of average that one lucky register cannot dominate. The authors call this a harmonic mean. Their abstract reports that the algorithm estimates large cardinalities "accuracy of 2% while using a memory of only 1.5 kilobytes," and that the typical relative accuracy is "about 1.04/√m."

```python
import math
import random

MASK = (1 << 64) - 1


def mix(x):
    """64-bit integer hash (splitmix64 finalizer)."""
    x = (x + 0x9E3779B97F4A7C15) & MASK
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & MASK
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & MASK
    return x ^ (x >> 31)


class HLL:
    def __init__(self, p):
        self.p, self.m = p, 1 << p
        self.reg = [0] * self.m

    def add(self, item):
        h = mix(item)
        j = h >> (64 - self.p)               # which register
        rest = h & ((1 << (64 - self.p)) - 1)
        rank = (64 - self.p) - rest.bit_length() + 1
        if rank > self.reg[j]:               # zeros + 1
            self.reg[j] = rank

    def merge(self, other):
        pairs = zip(self.reg, other.reg)
        self.reg = [max(a, b) for a, b in pairs]

    def count(self):
        m = self.m
        alpha = 0.7213 / (1 + 1.079 / m)
        e = alpha * m * m / sum(2.0 ** -r for r in self.reg)
        zeros = self.reg.count(0)
        if e <= 2.5 * m and zeros:           # small counts
            return m * math.log(m / zeros)
        return e


def error_at(p, n=100_000, runs=30):
    rng = random.Random(p)
    errs = []
    for _ in range(runs):
        h, base = HLL(p), rng.getrandbits(60)
        for i in range(n):
            h.add(base + i)
        errs.append(h.count() / n - 1)
    rms = (sum(e * e for e in errs) / runs) ** 0.5
    worst = max(abs(e) for e in errs)
    return rms, worst
```

We ran it for four register counts, 30 runs each, on 100,000 distinct items. The register counts were 256, 1,024, 4,096 and 16,384. The table shows the root-mean-square error of the 30 estimates, which is the usual size of a miss, beside the paper's formula and the worst single run.

| Registers (m) | Memory at 1 byte each | Measured typical error | Formula 1.04/√m | Worst of 30 runs |
|---|---|---|---|---|
| 256 | 256 bytes | 6.56% | 6.50% | 14.35% |
| 1,024 | 1 KB | 3.08% | 3.25% | 5.96% |
| 4,096 | 4 KB | 1.50% | 1.62% | 3.07% |
| 16,384 | 16 KB | 0.72% | 0.81% | 1.80% |

The measured error follows the formula closely, and it falls as the square root of the memory: quadrupling the registers halves the error. The exact set needed 800 KB, so 16 KB is 50 times smaller, at a typical error of 0.7%. The paper packs registers into 5 bits each, which would shrink the memory further, and we used a whole byte for simplicity.

The property that matters for this chapter is that sketches merge. The paper notes that after splitting the input into parts, "it suffices to collect register values and apply componentwise a max operation." To test it, we generated 200,000 distinct visitors, each hitting one to three of ten nodes, so the nodes see 399,957 visits between them. The code imports the `HLL` class from the block above, saved as `c20_s6_hll.py`.

```python
import random

from c20_s6_hll import HLL


def merged_vs_single(p=12, nodes=10, ids=200_000, seed=3):
    """Visitors hit 1-3 nodes each; count the distinct ones."""
    rng = random.Random(seed)
    parts = [HLL(p) for _ in range(nodes)]
    whole = HLL(p)
    summed = 0
    for v in range(ids):
        hits = rng.sample(range(nodes), rng.randint(1, 3))
        for n in hits:
            parts[n].add(v)
        whole.add(v)
        summed += len(hits)
    total = HLL(p)
    for h in parts:
        total.merge(h)
    adding = sum(h.count() for h in parts)
    return ids, summed, round(adding), round(total.count()), \
        total.reg == whole.reg
```

Adding up the ten nodes' own estimates gives 399,193, which is double-counting almost every shared visitor. Merging their registers with max gives **200,312**, 0.16% above the true 200,000, and the merged registers were *identical* to the ones from a single sketch that saw everything. Visitors seen on three nodes counted once. This is the exact property distributed systems want: the order of the merges does not matter, and repeating a merge changes nothing.

### 6.5 Count-Min sketch: how often did this key appear?

HyperLogLog counts kinds of items. To count how often a *particular* item occurred, for instance to find the heaviest users of an API, the Count-Min sketch keeps a small grid of counters, with **d** rows and **w** columns. Each row has its own hash function. To record an item, add 1 to one counter in every row, chosen by that row's hash. To ask for its count, look at the same d counters and take the smallest.

Different items collide and share counters, so counters only ever contain too much, never too little, and taking the minimum picks the row where the collisions were mildest. The authors' dimensions for chosen parameters ε (how much overcount to tolerate) and δ (how often to exceed it) are w = ⌈e/ε⌉ and d = ⌈ln(1/δ)⌉, and their Theorem 1 states that the estimate never falls below the true count and, "with probability at least 1 − δ," exceeds it by at most ε times the total number of events.

```python
import math
import random

from c20_s6_hll import mix


class CountMin:
    def __init__(self, eps, delta):
        self.w = math.ceil(math.e / eps)
        self.d = math.ceil(math.log(1 / delta))
        self.rows = [[0] * self.w for _ in range(self.d)]

    def _cols(self, key):
        return [mix(key * 31 + r) % self.w
                for r in range(self.d)]

    def add(self, key, n=1):
        for row, c in zip(self.rows, self._cols(key)):
            row[c] += n

    def estimate(self, key):
        cols = self._cols(key)
        return min(row[c] for row, c in zip(self.rows, cols))


def run(keys=100_000, events=1_000_000, eps=0.001, delta=0.01):
    rng = random.Random(4)
    cum, acc = [], 0.0
    for k in range(keys):
        acc += 1 / (k + 1)
        cum.append(acc)
    stream = rng.choices(range(keys), cum_weights=cum, k=events)
    truth, sk = {}, CountMin(eps, delta)
    for k in stream:
        truth[k] = truth.get(k, 0) + 1
        sk.add(k)
    bound = eps * events
    est = {k: sk.estimate(k) for k in truth}
    under = sum(1 for k, v in truth.items() if est[k] < v)
    over = sum(1 for k, v in truth.items()
               if est[k] > v + bound)
    return sk, truth, bound, under, over, len(truth)
```

The code reuses the `mix` hash from the HyperLogLog block, saved as `c20_s6_hll.py`. We streamed 1,000,000 events over 100,000 possible keys, with a skewed popularity in which a key's share is proportional to 1/rank, which gave 80,865 keys that actually appeared. With ε = 0.001 and δ = 0.01 the grid is 2,719 columns by 5 rows, or 13,595 counters, about 54 KB at 4 bytes each. The guaranteed overcount is at most 1,000 (ε times 1,000,000), but only with probability 1 − δ.

The results: **0 keys were undercounted, and 0 of the 80,865 exceeded the bound**. The actual overcounts were far below the bound, between 46 and 137 in the sample below, which comes from collisions that the minimum mostly filtered out.

| Key's popularity rank | True count | Estimate minus truth | Relative error |
|---|---|---|---|
| 1 | 82,896 | +86 | 0.1% |
| 10 | 8,185 | +119 | 1.5% |
| 100 | 788 | +46 | 5.8% |
| 1,000 | 73 | +106 | 145% |
| 10,000 | 2 | +137 | 6,850% |
| 50,000 | 1 | +100 | 10,000% |

The sketch is excellent at what it was built for and useless for the rest. The heaviest key is off by a tenth of a percent, and a key seen twice is reported as 139. The error is about the same size for every key, so it is invisible next to a big count and overwhelming next to a small one. Use it to find heavy hitters, and do not use it to look up a rare key.

### 6.6 Quantile sketches: percentiles you can add up

The dashboard's wrong number came from treating percentiles like counts. They cannot be combined that way, and the Datadog engineers who wrote DDSketch put it plainly: "the 99th percentiles of the subsets are not enough to know the global 99th percentile." Exact aggregation would require every machine to send all its values.

DDSketch fixes this with buckets whose widths grow geometrically. The paper's relative-error guarantee, defined as "|x̃q − xq| ≤ α xq," means the answer is within a fixed percentage of the truth, whatever the scale. With γ = (1 + α)/(1 − α), a value x goes to bucket ⌈log base γ of x⌉, and the sketch is just a count per bucket. Two sketches merge by adding their counts, and the paper's abstract calls it "the first fully-mergeable, relative-error quantile sketching algorithm with formal guarantees."

```python
import math
import random


class DDSketch:
    """Log-spaced buckets; every answer is within alpha."""
    def __init__(self, alpha=0.01):
        self.gamma = (1 + alpha) / (1 - alpha)
        self.lg = math.log(self.gamma)
        self.b, self.n = {}, 0

    def add(self, x):
        i = math.ceil(math.log(x) / self.lg)
        self.b[i] = self.b.get(i, 0) + 1
        self.n += 1

    def merge(self, other):
        for i, c in other.b.items():
            self.b[i] = self.b.get(i, 0) + c
        self.n += other.n

    def quantile(self, q):
        rank, seen = q * (self.n - 1), 0
        for i in sorted(self.b):
            seen += self.b[i]
            if seen > rank:
                return 2 * self.gamma ** i / (self.gamma + 1)


def exact(vals, q):
    s = sorted(vals)
    return s[int(q * (len(s) - 1))]


def nodes(rng, loads=(50_000, 20_000, 10_000, 5_000, 1_000)):
    """Busy nodes are fast, quiet ones slow (ms, log-normal)."""
    out = []
    for k, n in enumerate(loads):
        mu = math.log(20 * (1 + k))
        out.append([rng.lognormvariate(mu, 0.6)
                    for _ in range(n)])
    return out
```

We built five nodes with very different traffic, 50,000, 20,000, 10,000, 5,000 and 1,000 requests, with the busy nodes fast and the quiet ones slower, and a latency spread like real services (log-normal). The experiment compares three ways of getting a fleet-wide figure, with a 1% accuracy setting.

| Quantile | True value (ms) | Average of per-node values | Merged sketches | Sketch error |
|---|---|---|---|---|
| Median | 28.4 | 60.3 | 28.5 | 0.31% |
| 99th percentile | 193.2 | 246.2 | 194.4 | 0.63% |
| 99.9th percentile | 336.4 | 362.9 | 333.7 | 0.81% |

Averaging the per-node figures was off by 112% on the median and by 27% on the 99th percentile, because the quiet nodes get as much say as the busy ones. The merged sketch was within 1% at every level, and it stored 284 buckets in place of 86,000 values. The Datadog page gives a sizing for real use: "275 buckets, hence a sketch of about 2kB if 64-bit counters are used" for latencies from 1 millisecond to 1 minute at 2% accuracy.

### 6.7 A real story: percentiles at Datadog

The authors of the DDSketch paper work at Datadog, and the engineering blog says "We now use DDSketch at scale at Datadog." The reason is the second headache of this section: a monitoring service receives latency measurements from many hosts and has to answer "what was the 99th percentile across all of them?" for any time window and any grouping, without keeping the raw measurements. Our averaging experiment shows what is at stake if it merges the wrong thing. This is the vendor's own account of its design, and I have not seen an independent evaluation.

### 6.8 Which sketch for which question?

- How many different items? **HyperLogLog**, error about 1.04/√m, merge by max.
- Has this item appeared? **Bloom filter**, false positives only (Chapter 19).
- How often did this item appear, and who are the heaviest? **Count-Min**, overcounts only, good for heavy keys.
- What is the 99th percentile across machines? **A mergeable quantile sketch**, error within a chosen percentage.
- Exact answer required (billing, audits, limits that must hold)? **Not a sketch.**

Merging a Count-Min sketch is, by my reasoning, adding the two grids cell by cell, since counters add; we did not test that here.

### 6.9 Common misconceptions

**"An approximation is a wrong answer."** An approximation with a stated error is a precise promise. In our runs the HyperLogLog error followed its formula.

**"A sketch error is random noise."** It has a direction. A Bloom filter errs only toward "yes," a Count-Min sketch only toward "too high," and a HyperLogLog either way.

**"Average the percentiles from each machine."** In our run that was wrong by 27% at the 99th percentile and by 112% at the median.

**"Count-Min tells you how many times a key was seen."** It tells you that at most the true count plus an error that is the same size for every key. Rare keys drown in it.

**"More hash functions always help."** More rows lower the chance of a bad overcount, and each costs memory and time. The authors tie d to δ, the failure probability, and no more is needed for a chosen δ.

### 6.10 What we traded away

We chose HyperLogLog and gave up exact counts and the ability to list the members, in return for 16 KB and a merge that cannot double-count. We chose Count-Min and gave up accuracy on rare keys, in return for a fixed grid and one-sided error. We chose a quantile sketch and paid a percentage of error, which we picked, in return for numbers that add up across machines.

*Notice that every merge in this section was an operation whose order and repetition did not matter, a max or a sum of counts, and that property, once named and generalized, is what lets replicas accept writes independently and still agree, which is the next section.*

## 7. CRDTs and Conflict Resolution

### 7.1 The headache

Two people open the same shared shopping list on their phones, on a train with no signal. One deletes "milk" and adds "oat milk." The other changes the quantity of "milk" and adds "eggs." When both phones reconnect, the app has to produce one list, and it has no way to ask either person what they meant.

The previous section already showed the cheap answer going wrong. When two halves of a store kept accepting orders and merged by "newest write wins," about 48% of the confirmed orders vanished from the count. Newest-write-wins is a merge rule, and a lossy one. This section asks whether a merge rule can be designed so that no update is ever lost, replicas agree whatever order the updates arrive in, and nobody has to coordinate before writing.

For some kinds of data, the answer is yes, and the structures that do it have a name. For other kinds the answer is provably no, and knowing which is which is the skill.

### 7.2 Building the vocabulary

A **conflict** is two updates, made at different replicas without either having seen the other, to the same piece of data. A **merge function** is the rule that combines two replicas' states into one. A **CRDT**, a conflict-free replicated data type, is a data structure whose merge function always succeeds and whose replicas always end up in the same state once they have seen the same updates.

The 2011 paper that named them defines the guarantee, called **strong eventual consistency**, in three parts: "An update delivered at some correct replica is eventually delivered to all correct replicas," "All method executions terminate," and "Correct replicas that have delivered the same updates have equivalent state." Compare that to plain eventual consistency from the last section, which only promised convergence when writes stop. Here, replicas agree as soon as they have seen the same updates, and do not need writes to stop first.

The way to get there is to design the merge so that three things hold. **Order does not matter**: merging A into B gives the same as merging B into A. **Grouping does not matter**: merging three replicas in any grouping gives the same result. **Repeating does not matter**: merging the same state twice changes nothing. The paper's version of this is that states form a **semilattice**, which in plain words is a set where any two states have a single smallest state above both, and that merge computes it. Updates must only move a state upward, and the paper's Theorem 1 says any state-based object with these properties is strongly eventually consistent.

Two terms that come back later: a **tag** is a unique identifier attached to each addition, so that two additions of the same item can be told apart, and a **tombstone** is a record that something was deleted, kept so that the deletion can be merged too.

### 7.3 What must it do, and how big is it?

- Accept writes at every replica, with no coordination.
- Lose no acknowledged update unless the application says so.
- Converge to one state when replicas have seen the same updates.
- Keep metadata small enough to ship and store.

The sizing is a matter of bytes per node and per item, on assumptions. A counter that tracks increments and decrements per node holds two 8-byte numbers per node: 80 bytes for 5 nodes and 1.6 KB for 100. A set with tags needs one tag per addition, say 16 bytes, plus the tag of every removed addition remembered as a tombstone. The experiment below measures how that second part grows.

### 7.4 The merge rule we started with: last-write-wins

The simplest merge is **last-write-wins**: every update carries a timestamp, and the merge keeps the update with the larger one. It always converges and it is easy to build. The CRDT paper's own remark on it is that "LWW ensures a total order of operations, at the cost of losing concurrent updates."

The cost has a second source besides concurrency, and we have already met it: the timestamps come from wall clocks. Take a user who edits a field, then a second node that reads it and edits it 1 to 3 ms later. The second edit is truly newer, and last-write-wins keeps it only if its timestamp comes out larger.

```python
import random


def lww_loses(limit, trials=100_000, seed=1):
    """A user edits a field; a second node reads it and edits
    it 1-3 ms later. Last-write-wins compares the timestamps.
    Returns how often the truly newer edit is discarded."""
    rng = random.Random(seed)
    lost = 0
    for _ in range(trials):
        err_a = rng.uniform(-limit, limit)
        err_b = rng.uniform(-limit, limit)
        t1 = rng.uniform(0, 1000)
        t2 = t1 + rng.uniform(1, 3)           # truly later
        lost += (t2 + err_b) < (t1 + err_a)   # stamped earlier
    return lost / trials
```

This is the experiment from the first section of the chapter, now read as data loss.

| Clock error limit | Newer edit thrown away |
|---|---|
| 0 ms | 0.0% |
| ±1 ms | 2.1% |
| ±2 ms | 13.6% |
| ±5 ms | 32.1% |
| ±50 ms | 48.1% |

A last-write-wins register with clocks off by 5 ms discards one in three correct, causally later updates. Hybrid clocks from Section 2 would remove the second source, since they never stamp an effect lower than its cause, but they do not remove the first: two truly concurrent updates still force one to lose.

### 7.5 Counters: merging by keeping tallies

Many conflicts are really additions. Stock goes down by one per sale, a like counter goes up by one per click. Storing "the current number" turns every update into a race over one value. A **PN-counter** (positive-negative) stores instead one tally per node: how much each node has added, and how much it has subtracted. The value is the sum of all additions minus the sum of all subtractions. Merging two replicas takes the larger of each node's tally. A node only ever increases its own tallies, so "larger" always means "more recent," and nothing is lost, reordered or double-counted.

```python
import random


class PNCounter:
    """Per-node tallies; merge keeps the larger of each."""
    def __init__(self, nodes):
        self.up = [0] * nodes        # increments, by node
        self.down = [0] * nodes      # decrements, by node

    def add(self, node, n=1):
        self.up[node] += n

    def sub(self, node, n=1):
        self.down[node] += n

    def merge(self, other):
        self.up = [max(a, b) for a, b in zip(self.up, other.up)]
        self.down = [max(a, b)
                     for a, b in zip(self.down, other.down)]

    def value(self):
        return sum(self.up) - sum(self.down)


def partition(rng, stock=100_000, seconds=60, rps=200):
    """Five nodes split 3|2; orders reach random nodes."""
    nodes = [PNCounter(5) for _ in range(5)]
    nodes[0].add(0, stock)           # initial stock, at node 0
    for n in nodes:
        n.merge(nodes[0])
    taken, t = 0, rng.expovariate(rps)
    while t < seconds:
        k = rng.randrange(5)
        nodes[k].sub(k)              # sale at node k
        taken += 1
        t += rng.expovariate(rps)
    # Cable repaired: every node merges with every other.
    for _ in range(2):
        for a in nodes:
            for b in nodes:
                a.merge(b)
    return taken, nodes[0].value(), stock - taken


def with_shares(rng, stock=10_000, seconds=60, rps=200):
    """Each node sells only its own share; load is uneven."""
    load = (0.40, 0.30, 0.15, 0.10, 0.05)
    share = [stock // 5] * 5
    sold = refused = 0
    t = rng.expovariate(rps)
    while t < seconds:
        k = rng.choices(range(5), load)[0]
        if share[k] > 0:
            share[k] -= 1
            sold += 1
        else:
            refused += 1
        t += rng.expovariate(rps)
    return sold, refused, sum(share)
```

We reran the partition from the last section: five nodes, 200 orders a second for 60 seconds, orders landing on random nodes, no communication until the cable is repaired, then every node merges with every other. In the run, 12,027 orders were accepted, and the counter showed 87,973 units left, which is exactly 100,000 minus 12,027. **No accepted order was lost.** Last-write-wins in the same scenario lost an average of 5,773 of about 11,998.

Now the honest limit. We started the stock at 10,000 instead of 100,000. The same procedure accepted 11,769 orders and the merged counter ended at **-1,769**. The merge was perfectly correct and the shop had still sold units it did not have. A merge can combine updates; it cannot stop two replicas from independently spending the same last unit, because "never go below zero" is a property of the whole system and no single replica can check it alone. That follows from what a CRDT promises: convergence, and nothing about rules that cut across replicas, which need coordination somewhere.

One workable pattern is to pre-split the stock, so that each node may sell only its own share and nobody coordinates per sale. Our last function tries it with 2,000 units per node and uneven load, where one node gets 40% of orders and another 5%. The result was no oversell, and 7,570 units sold, 4,306 orders refused, and 2,430 units left unsold at the quiet nodes. That is one run with one random seed, and the shape is what matters: safety bought with refused sales and idle stock, rebalanced by occasional coordination, which is my reasoning and not a measured design.

### 7.6 Sets: what does "remove" mean when someone else is adding?

Sets are harder than counters, because two operations on the same element can contradict each other. A removes "x" while B, who has not seen the removal, adds "x" again. Which one wins? A **two-phase set** keeps one set of additions and one of removals and shows the difference, which works only if an element is never re-added, since a removal is permanent. The **observed-remove set**, or OR-Set, fixes this with the tags from the vocabulary. Every addition gets a unique tag. A removal deletes only the tags the remover has seen. A concurrent re-addition has a new tag nobody removed, so it survives. The rule is called **add-wins**, and the paper uses the same semantics for graphs: for a concurrent removal and addition, "the addVertex wins."

```python
import itertools
import random


class ORSet:
    """Add-wins set. Every add gets a unique tag."""
    def __init__(self, me):
        self.me, self.n = me, 0
        self.adds = {}               # element -> set of tags
        self.dead = set()            # tags that were removed

    def add(self, x):
        self.n += 1
        self.adds.setdefault(x, set()).add((self.me, self.n))

    def remove(self, x):
        """Remove only the adds this replica has seen."""
        self.dead |= self.adds.get(x, set())

    def merge(self, other):
        for x, tags in other.adds.items():
            self.adds.setdefault(x, set()).update(tags)
        self.dead |= other.dead

    def value(self):
        return {x for x, tags in self.adds.items()
                if tags - self.dead}

    def records(self):
        return sum(len(t) for t in self.adds.values())


def clone(s):
    c = ORSet(s.me)
    c.n, c.dead = s.n, set(s.dead)
    c.adds = {x: set(t) for x, t in s.adds.items()}
    return c


def converges(rng, ops=30, replicas=3):
    """Random edits, then merge in two different orders."""
    rs = [ORSet(i) for i in range(replicas)]
    for _ in range(ops):
        r, x = rng.choice(rs), rng.randrange(5)
        if rng.random() < 0.6:
            r.add(x)
        else:
            r.remove(x)
        if rng.random() < 0.3:       # two replicas sync
            a, b = rng.sample(rs, 2)
            a.merge(b)
    outcomes = []
    for order in (list(range(replicas)),
                  list(reversed(range(replicas)))):
        c = [clone(r) for r in rs]
        for i, j in itertools.permutations(order, 2):
            c[i].merge(c[j])
        for i, j in itertools.permutations(order, 2):
            c[i].merge(c[j])         # repeats are harmless
        outcomes.append([x.value() for x in c])
    first = outcomes[0][0]
    return all(v == first for o in outcomes for v in o)


def churn(rng, ops=100_000, live=1_000):
    """Steady traffic: replace a random item with a new one."""
    s, present = ORSet(0), []
    for i in range(ops):
        if len(present) < live:
            s.add(i)
            present.append(i)
        else:
            j = rng.randrange(len(present))
            s.remove(present[j])
            s.add(i)
            present[j] = i
    return len(s.value()), s.records(), len(s.dead)


def concurrent_add_remove():
    """A removes x while B, unaware, adds x again."""
    a, b = ORSet("A"), ORSet("B")
    a.add("x")
    b.merge(a)                       # both see the first x
    a.remove("x")                    # A deletes it...
    b.add("x")                       # ...B re-adds, unaware
    a.merge(b)
    b.merge(a)
    return a.value(), b.value()
```

The first test is the story above. A adds "x," B receives it, then A removes it while B adds it again. After the two replicas merge, both show `{'x'}`. The second test checks the convergence claim directly: 2,000 random histories of edits, with three replicas that sometimes sync and then merge fully in two different orders, with every merge repeated. In **2,000 of 2,000** histories every replica ended in the same state under both orders.

Add-wins is a policy, and the data type forces you to pick one. If a customer deletes an item from a cart while their other device adds it again, the item stays. For a shopping list that is usually right. For revoking a user's access, it is exactly wrong, which is why such cases need a stronger tool than a set.

### 7.7 The bill: metadata that remembers everything

Tags and tombstones are what make the merge safe, and they have a cost. The set has to remember that a tag was removed even after the item is long gone, because some replica may still be about to send an addition with that tag. We simulated steady traffic: 1,000 live items, and 100,000 operations, each replacing a random item with a new one.

At the end, the set held **1,000 live items** and stored **100,000 add records and 99,000 tombstones**. The metadata is 100 times the live data, and it grows with the history instead of the size. A set that looks small to the user is large on disk.

Clearing old tombstones is safe only after every replica has seen the removal, and knowing that is a coordination problem again. That is my reasoning, and real systems handle it with periodic cleanup rounds that do need agreement.

### 7.8 A real story: Figma chooses a simpler rule

Figma's multiplayer editor is a good place to see the trade in practice, and its own account is candid about it. Its engineers write that they "didn't want to use operational transforms," which they call "the standard multiplayer algorithm" (a family of methods that rewrite each edit to account for the edits made concurrently), and also: "Figma isn't using true CRDTs though," and instead "Figma's tech is instead inspired by something called CRDTs."

What they built is last-write-wins at a fine grain: for each property of each object, the document keeps "the latest value that any client has sent for a given property on a given object." Two users moving the same rectangle end up with whichever move reached the server last, and users editing different properties of the object do not conflict at all. The reason this is acceptable is that Figma is centralized, "our server is the central authority," so there is one clock to order updates by, and the clock-skew problem of our experiment does not arise. And where an invariant spans objects, the server enforces it, as in "Figma's multiplayer servers reject parent property updates that would cause a cycle," which keeps the object tree from becoming a loop. That mirrors our stock example: the merge is simple, and the rule that cuts across replicas needs an authority.

### 7.9 Which tool for which data?

- A number that goes up and down: a **PN-counter**, accepting that "never below zero" needs reserved shares or coordination.
- A collection with adds and removes: an **observed-remove set**, accepting that adds win and metadata grows.
- A single field edited by one person at a time: **last-write-wins**, with a hybrid clock so that later edits are never stamped earlier.
- A field two people really can edit at once, such as a document's text: a **sequence CRDT or operational transforms**, which this section does not cover.
- A rule across items (uniqueness, limits, access): **coordination or a central authority**, not a merge.

### 7.10 Common misconceptions

**"Conflict-free means no conflicts."** It means the merge never fails. Concurrent updates still happen, and the data type decides what the outcome is, such as add-wins.

**"CRDTs give you strong consistency."** They give strong *eventual* consistency: replicas that have seen the same updates agree. A replica that has not seen an update still returns old data, and our counter went to -1,769.

**"Last-write-wins is a CRDT, so it's safe."** It converges and loses updates. With 5 ms of clock error it dropped 32.1% of correct later edits in our test.

**"Tombstones are an implementation detail."** In our run they were 99 times the live data.

**"Real products use full CRDTs."** Figma says it does not, and uses a simpler per-property rule backed by a server.

### 7.11 What we traded away

We chose counters and gave up the ability to enforce a floor without reserved shares, in return for writes that never wait. We chose add-wins sets and gave up "remove means gone," in return for a merge that always succeeds, and we paid in metadata that grows with history. We chose last-write-wins in the case where a central server gives it one clock, and gave up merging truly concurrent edits.

*All of this assumed replicas could at least reach each other eventually; the final concept section puts them in different regions, where the round trip itself is the cost, and asks what it takes to accept writes in several places at once.*

## 8. Multi-Region Active-Active Design

### 8.1 The headache

A company serves customers in three parts of the world from one data center. Users far away wait through a long round trip on every click, and one night the data center loses power, and the whole business is down until it returns. The fix looks obvious: run copies in other regions, and let each user talk to the nearest one.

The first half of that sentence is easy and the second half is where the trouble lives. If every region can accept writes, the same record can be changed in two places at once. If only one region accepts writes, the far-away users are slow again, and the "backup" regions are idle machines the company pays for and has never tested under load.

This section is about choosing, deliberately, where writes are allowed, what each choice costs in latency and conflicts, and how much data a regional failure takes with it. We use the three-region assumptions from the consistency section, which are illustrative numbers and not measurements of any cloud provider.

### 8.2 Building the vocabulary

A **region** is a cluster of data centers in one geographic area. The time for a message to go to another region and back is the **round-trip time**, or RTT. In an **active-passive** design one region serves all traffic and others wait to take over. In an **active-active** design several regions serve traffic at once, each accepting reads and, usually, writes.

**Replication lag** is how long a write takes to appear in another region after it was made. **Failover** is moving traffic from a failed region to a healthy one. Two measures grade a failover. The **recovery point objective**, or RPO, is how much recent data you can afford to lose, stated as a span of time. The **recovery time objective**, or RTO, is how long you can afford to be down.

Where a write is accepted decides everything else, so the designs are named after it. With a **single leader**, one region takes all writes. With **home-region ownership**, each record has an owning region that takes its writes, and other regions hold copies. With **multi-leader**, every region accepts writes to every record, and the copies are merged afterwards, using the rules of the last two sections. With **synchronous majority**, a write is confirmed only after a majority of regions have it. **Data residency** is a legal or contractual rule that certain data must stay within a country or region.

### 8.3 What must it do, and how big is it?

- Keep write latency low for users everywhere.
- Survive the loss of a whole region.
- Lose little or no acknowledged data when it does.
- Keep conflicts rare, or at least resolvable.

Our assumptions: three regions, A, B and C, holding 50%, 30% and 20% of users. The round trip is 70 ms between A and B, 90 ms between A and C and 150 ms between B and C, and 1 ms within a region. Everything below is computed from these.

### 8.4 Where the write is accepted: latency

For each design we compute how long a write takes for a user in each region, and the average across users.

```python
SHARE = {"A": 0.5, "B": 0.3, "C": 0.2}     # where users are
RTT = {("A", "B"): 70, ("A", "C"): 90, ("B", "C"): 150}
LOCAL = 1                       # ms inside a region


def rtt(x, y):
    if x == y:
        return 0
    return RTT.get((x, y)) or RTT[(y, x)]


def single_leader(user, leader="A"):
    return LOCAL + rtt(user, leader)


def home_region(user, at_home=0.95):
    """Owner takes the write; 5% of users are away."""
    others = [r for r in SHARE if r != user]
    away = sum(rtt(user, r) for r in others) / len(others)
    return LOCAL + (1 - at_home) * away


def multi_leader(user):
    return LOCAL


def majority(user):
    """Wait for the nearest other region to confirm."""
    near = min(rtt(user, r) for r in SHARE if r != user)
    return LOCAL + near


def report(fn):
    per = {u: fn(u) for u in SHARE}
    mean = sum(SHARE[u] * per[u] for u in SHARE)
    rounded = {u: round(v, 1) for u, v in per.items()}
    return rounded, round(mean, 1)
```

The designs are as follows. Single leader sits in A. In the home-region design, 95% of writes come from users in the owning region, and 5% come from users who are away, such as someone traveling, and those pay the round trip to the owner. In synchronous majority, the writing region waits for the nearest other region to confirm.

| Design | Users in A | Users in B | Users in C | Average |
|---|---|---|---|---|
| Single leader in A | 1 ms | 71 ms | 91 ms | 40.0 ms |
| Home-region ownership | 5.0 ms | 6.5 ms | 7.0 ms | 5.9 ms |
| Multi-leader | 1 ms | 1 ms | 1 ms | 1.0 ms |
| Synchronous majority | 71 ms | 71 ms | 91 ms | 75.0 ms |

Multi-leader is the fastest, since every write is local. Home-region ownership is nearly as good, as long as users mostly write their own data. A single leader is fast for the region it sits in and slow for the others. Synchronous majority is the slowest and is also the only one that guarantees an acknowledged write survives the loss of a region. Look at what it costs: 75 ms on average, nearly double the single leader's average. That is the price in the consistency section's PACELC terms, paid on every write and not only during failures.

### 8.5 Multi-leader: how many conflicts, really?

Multi-leader's speed has a price, which is conflicts, and the price depends on one number: how often the same record is written in two regions within the replication lag. We simulate two regions writing one record at the same rate each, with a lag of 35 ms plus a random 15 ms on average, and count writes that overlapped one from the other region. Two writes conflict if neither had reached the other region before the other was made.

```python
import bisect
import random


def lag(rng):
    """Seconds for a write to reach the other region."""
    return 0.035 + rng.expovariate(1 / 0.015)


def arrivals(rate, seconds, rng):
    t, out = rng.expovariate(rate), []
    while t < seconds:
        out.append((t, lag(rng)))
        t += rng.expovariate(rate)
    return out


def conflicted(rate, writes=20_000, seed=5):
    """Share of writes overlapping one from the other region.
    Two writes conflict if neither reached the other region
    before the other was made."""
    rng = random.Random(seed)
    seconds = writes / rate
    a = arrivals(rate, seconds, rng)
    b = arrivals(rate, seconds, rng)
    starts = [t for t, _ in b]
    hit = 0
    for t, la in a:
        lo = bisect.bisect_left(starts, t - 0.5)
        hi = bisect.bisect_right(starts, t + 0.5)
        for tb, lb in b[lo:hi]:
            if tb < t + la and t < tb + lb:
                hit += 1
                break
    return hit / len(a), len(a)
```

| Writes per second to one record, per region | Writes in conflict |
|---|---|
| 0.01 | 0.09% |
| 0.1 | 0.98% |
| 1 | 9.31% |
| 10 | 63.77% |

A record touched once every 100 seconds almost never conflicts. A record touched once a second per region conflicts on about 9% of writes, and a hot record at ten writes a second is in conflict most of the time. The rows follow a simple rule of thumb that I derived from the setup and checked against the table: the chance is about 1 − e^(−λ × 2 × lag), where λ is the write rate per region, and with a 50 ms average lag that gives 9.5% at 1 write a second and 63% at 10.

Most data in most applications is the first kind: user profiles, orders, documents edited by one person. A few records are the second kind: counters, inventories, "latest" pointers. The design choice follows the data. Give hot, shared records a merge rule that cannot lose updates, such as the counter from the last section. Or give them a single owner and a home region.

How the conflict is resolved matters as much as how often it occurs. DynamoDB's global tables, in their default mode, say it plainly: "If the same item is modified in multiple Regions simultaneously, DynamoDB will resolve the conflict by using the modification with the latest internal timestamp on a per-item basis, referred to as a 'last writer wins' conflict resolution method." You have already seen what that rule discards when timestamps and clocks are imperfect.

### 8.6 When a region dies: how much is lost?

The active-active design fails over by sending users to a healthy region. The data question is what the dead region had acknowledged but not yet copied out. In asynchronous replication, a write is confirmed to the user as soon as the local region has it, and the copy to other regions follows. If the region fails right then, those in-flight writes are gone until, and unless, the region comes back.

The simulation counts them. A region accepts 500 writes a second, each takes 35 ms plus a random delay to reach the other region, and the region fails at a random moment. We try three mean extra delays: 15 ms for a healthy link, 0.5 s for a congested one and 5 s for a badly lagging one.

```python
import random


def lost_writes(rate, mean_lag, base=0.035, runs=2_000, seed=9):
    """A region dies. Writes acknowledged locally but not yet
    copied out are gone. Returns (average, worst) over runs."""
    rng = random.Random(seed)
    counts = []
    for _ in range(runs):
        t, n = 0.0, 0                # seconds before failure
        while True:
            t += rng.expovariate(rate)
            if t > base + 10 * mean_lag:
                break                # older writes are safe
            lag = base + rng.expovariate(1 / mean_lag)
            n += t < lag             # still on its way
        counts.append(n)
    return sum(counts) / runs, max(counts)
```

| Extra delay (average) | Acknowledged writes lost, average | Worst of 300 runs |
|---|---|---|
| 15 ms | 25 | 39 |
| 0.5 s | 268 | 304 |
| 5 s | 2,517 | 2,651 |

The average loss is just the write rate times the average delay, 500 × 0.05 s = 25 for the healthy link. That is an RPO of about 50 ms, and it grows in direct proportion to the lag, so a bad day on the network is a bad day for the data. Synchronous majority drives the loss to zero, at the 75 ms average cost from the latency table.

Time is the other half of failover. Suppose, as an assumption, that the failure detector has a 5-second timeout, which Section 3 showed averages 4.5 seconds to notice a crash, that promoting a replacement takes about 10 seconds, and that callers' cached addresses have a 60-second time to live, so on average half a minute passes before they move. The sum, 4.5 + 10 + 30, is about 45 seconds of RTO. The promotion and cache figures are assumptions, and each can be tightened, but the detection term is a trade against false failovers, as Section 3 measured.

### 8.7 A real story: the October 2025 outage in us-east-1

On October 19 and 20, 2025, Amazon Web Services had a long outage in its N. Virginia region. In AWS's own post-event summary, the trigger was "a latent defect within the service's automated DNS management system," a race condition in DynamoDB's DNS management that left the regional endpoint with an empty DNS record. The event "started at 11:48 PM PDT on October 19 and ended at 2:20 PM PDT on October 20," with DynamoDB API errors lasting from 11:48 PM to 2:40 AM.

For this section, the interesting line concerns global tables, DynamoDB's multi-region feature. AWS says customers with global tables "experienced prolonged replication lag to and from the replica tables in the N. Virginia (us-east-1) Region," and, as the summary describes it, those customers could still connect to and send requests to their replicas in other regions. Read that against our table: the other regions were alive and serving, and the data that should have flowed between them was late. In RPO terms, a region you are failing away from can hold writes the others have not received, the same kind of gap as the 5-second row of the table, though AWS describes the lag only as prolonged. AWS's summary does not say how much data was affected, and I did not find a figure, so the connection to our simulation is an illustration, not a measurement of that event.

### 8.8 Strong consistency across regions, and what it says in practice

Providers now sell both ends of the dial. DynamoDB's documentation for its default multi-region mode warns that strongly consistent reads "return the latest version of an item if that item was last updated in the Region where the read occurred, but may return stale data if the item was last updated in a different Region." And it describes a second mode, which it abbreviates MRSC, in which "Strongly consistent read operations on any MRSC replica always return the latest version of an item." The documentation I read gives no more detail on how the second mode works, so I cannot describe its mechanism or latency here. The point is that the first mode's guarantee stops at the region's border, which is exactly the home-region and multi-leader trade in the table.

### 8.9 Data residency changes the menu

If a user's data must stay in one country, then copies in other regions are not allowed for that data, and the choices narrow. Multi-leader and synchronous majority replicate across regions, which a residency rule may forbid. Home-region ownership with copies only inside the allowed area does fit. The cost is that a user who travels reads and writes at long distance, and that a regional failure has no cross-region copy to fall back on. This is my reasoning about the designs, and not legal advice, since the rules vary by country and contract.

### 8.10 Which design for which data?

- Mostly user-owned data, such as profiles, orders and settings: **home-region ownership**, with copies for reads and failover.
- Shared hot records that can merge, like counters and sets: **multi-leader with a lossless merge**.
- Money and inventory limits: **a single owner or synchronous majority**, accepting the round trip.
- Anything with an RPO of zero: **synchronous majority**, accepting about 75 ms in our setup.
- Data with residency rules: **ownership inside the allowed region only.**
- All of it: **detect, fence the old region, and rehearse failover**, since an untested standby is a guess.

### 8.11 Common misconceptions

**"Active-active means every region takes every write."** It is one choice among four, and the table shows the others are often better for the data.

**"Replication is fast, so failover loses nothing."** At 15 ms of extra delay, 25 acknowledged writes were still lost at 500 writes a second, and at 5 seconds, 2,517.

**"Conflicts are rare."** They are rare for most records and constant for hot ones: 0.09% at 0.01 writes a second, 63.77% at 10.

**"Strong consistency is a setting you turn on."** The documentation separates a default mode, where reads can be stale across regions, from a mode with different guarantees. Choosing between them is a design decision with a latency cost.

**"A standby region is free insurance."** It is insurance whose terms, RPO and RTO, you have to measure, and one that can be as late as the replication stream.

### 8.12 What we traded away

We chose multi-leader and gave up conflict-free writes in return for 1 ms writes everywhere. We chose home-region ownership and paid with slow writes for the traveler, in return for no conflicts. We chose synchronous majority and paid 75 ms on every write, in return for losing nothing when a region falls. And whatever we chose, we accepted that the failover's time to detect and to switch is real, and that a better detector buys speed at the price of false alarms.

*That is the last of the concepts, and what remains is to pull the whole chapter back together into the habits a designer carries into the next system, which is the takeaway.*

---

## 9. Takeaway

### 9.1 What eight sections kept saying

Put the sections side by side and the same few ideas hold them up. Each was measured in this chapter, in a simulation or in arithmetic on stated assumptions, and each is worth knowing by heart.

**A clock is a claim, not a fact.** A 5 ms error reversed 32.1% of related events in the first experiment, and last-write-wins threw away the truly newer edit just as often. Logical and hybrid stamps put causes first without trusting anyone's wall clock, and where wall time matters, the honest design measures its uncertainty and pays to wait it out, as Spanner does.

**Every answer to "who is in charge?" expires.** A timeout cannot tell dead from slow: 3 seconds wrongly suspected a healthy node 130 times in a day, and 5 seconds once. So leadership comes as a lease, and the lease comes with a number, a term or a fencing token, that the resource itself checks, so that a leader who wakes up late is harmless.

**A quorum promises less than it sounds like.** R + W > N held perfectly after the acknowledgement, and 2.91% of back-to-back reads still went from new to old during the write. A sloppy quorum acknowledged writes that no home replica held. Hints, read repair and anti-entropy form a ladder by speed and completeness: after 3 million reads, 389 records were still divergent, and only the scheduled repair reaches those.

**Consistency is a setting per operation, and latency is its price even on good days.** In the partition, the consistency-first side refused 40% of orders and kept every confirmation true. The availability-first side confirmed everything and lost 48%. A local read of a hot key was stale 49.7% of the time, and a version token gave one user a sane view for 37.5% extra reads at the leader.

**A merge rule is a design decision.** A counter that merges by tallies lost none of the orders that last-write-wins lost 5,773 of, and the same counter still sold -1,769 units it did not have. Merging combines updates; rules that cut across replicas need an owner. The price of the safe merge was metadata: 99,000 tombstones behind 1,000 live items.

**Approximate answers are fine when they are labeled and mergeable.** A 16 KB HyperLogLog counted distinct items within 0.72% where an exact set took 800 KB, and merging by max never double-counted. Averaging each machine's 99th percentile was wrong by 27%, and merged sketches were within 1%.

**Distance is a cost you choose.** Write latency averaged 40.0 ms with a single leader, 5.9 ms with home-region ownership, 1.0 ms with multi-leader and 75.0 ms with a synchronous majority. The acknowledged data lost in a regional failure was 25, 268 or 2,517 writes as the replication lag went from 15 ms to 0.5 s to 5 s, and the conflicts that multi-leader accepts ranged from 0.09% to 63.77% of writes depending on how hot the record was.

### 9.2 The first questions at the whiteboard

- Which clock decides order here, and what happens if it is wrong by 5 ms?
- Who is in charge, how does that expire, and what does the resource do with a stale holder?
- For each read and write: how many replicas, and what does the reader see before the write is acknowledged?
- What does this operation give up during a partition, and what does it give up when nothing is broken?
- If two writes collide, which merge rule applies, and which rule can no replica enforce alone?
- Where would an approximate, mergeable answer do?
- Where is the write accepted, and how much does a lost region take with it?

### 9.3 The closing thought

Everything in this chapter began with a comfort a single machine gives you for free: one clock, one order of events, one owner, one copy. A network takes each one away, and every technique here is a way of buying a smaller, cheaper, more honest version of it back. The craft is to know what you are buying, to measure what it costs, and to leave the expensive guarantees for the few places that need them.

---

## Sources

- Time and ordering: Leslie Lamport, "Time, Clocks, and the Ordering of Events in a Distributed System" (Communications of the ACM 21, 7, July 1978, pp. 558-565), quoted from the author's commentary on the paper's Microsoft Research page; Kulkarni, Demirbas et al., "Logical Physical Clocks and Consistent Snapshots in Globally Distributed Databases" (University at Buffalo), abstract, Figure 4, Corollary 1 and sections 3.4 and 6.2; "Spanner: Google's Globally-Distributed Database" (OSDI 2012), section 3 and section 4.1.2. Figures from earlier chapters of this textbook are cited where used. Leases and coordination: Raft, "In Search of an Understandable Consensus Algorithm" (Ongaro and Ousterhout), sections 5.1, 5.2 and 9.3; Apache ZooKeeper Programmer's Guide (release 3.9.0), sessions, ephemeral and sequence nodes, watches; ZooKeeper Recipes and Solutions, Leader Election and Locks; Netflix Eureka wiki, "Understanding Eureka Peer to Peer Communication"; Fahim Farook, "The Mystery of Eureka Self-Preservation" (DZone), a single author's account of Eureka's defaults and behavior. Heartbeat, registry and election figures are from simulations written for this section under the stated assumptions. Quorums and repair: "Dynamo: Amazon's Highly Available Key-value Store" as summarized in a university course's lecture slides (slides on sloppy quorum, hinted handoff and anti-entropy; not the paper's own text); Apache Cassandra documentation, "Hints" (operating guide, version 4.0). Staleness, read-repair and Merkle-tree figures are from simulations written for this section under the stated assumptions, including a 10% chance of a missed write and 1/k read popularity. Consistency and availability: Gilbert and Lynch, "Brewer's Conjecture and the Feasibility of Consistent, Available, Partition-Tolerant Web Services" (2002), sections 2.1-2.3, 3.1, 4.2 and 4.4; Daniel Abadi, "Consistency Tradeoffs in Modern Distributed Database System Design" (IEEE Computer, 2012); Eric Brewer, "CAP Twelve Years Later: How the 'Rules' Have Changed" (IEEE Computer, 2012). Partition, staleness and session figures are from simulations written for this section, and the region round-trip times are illustrative assumptions. Probabilistic structures: Flajolet, Fusy, Gandouet and Meunier, "HyperLogLog: the analysis of a near-optimal cardinality estimation algorithm" (DMTCS, 2007), abstract, sections 1 and 4; Cormode and Muthukrishnan, "An Improved Data Stream Summary: The Count-Min Sketch and its Applications" (LATIN 2004), section 3 and Theorem 1; Masson, Rim and Lee, "DDSketch: A Fast and Fully-Mergeable Quantile Sketch with Relative-Error Guarantees" (VLDB 2019), abstract, Definition 1 and section 2.1; Masson and Watt, "Computing accurate percentiles with DDSketch" (Datadog engineering blog, 2019), a vendor's account of its own system. Error and merge figures are from simulations written for this section; the 4-byte counter and 1-byte register sizes are our assumptions. CRDTs: Shapiro, Preguica, Baquero and Zawirski, "Conflict-free Replicated Data Types" (SSS 2011), sections 2.2, 2.3, 3.3, 4.1, 4.2, 5.3 and 6; Evan Wallace, "How Figma's multiplayer technology works" (Figma, 2019), a company's own account of its design. Counter, set, last-write-wins and tombstone figures are from simulations written for this section; the share-splitting run is a single seed. Multi-region: Amazon DynamoDB Developer Guide, "How DynamoDB global tables work" (conflict resolution and strongly consistent reads across Regions); Amazon Web Services, "Summary of the Amazon DynamoDB Service Disruption in the Northern Virginia (US-EAST-1) Region" (post-event summary, October 2025), a provider's own account. Latency, conflict and failover-loss figures are computed or simulated for this section from illustrative round-trip times and assumed write rates, not measured on any provider.

Verified on: 2026-12-09