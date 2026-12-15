<a id="topic-5-5-11"></a>
# 5.5.11 Tier 2: news feed

Guide adds an internal activity feed: Alice follows colleagues and sees newly published public-to-her updates. Most authors have a few followers, but the company announcement account has thousands. Copying every update into every follower's feed makes reads easy until that account posts. Building every feed from scratch makes writes easy until Alice follows hundreds of active people. The design must decide where to spend the repeated work.

## 5.5.11.1 Begin with a chronological promise

For the first version, order eligible posts newest first using a stable `(accepted time, post ID)` pair. A tie-breaker matters because many posts can share one timestamp. A ranking algorithm based on mutable scores is a different product and needs a separate pagination/stability policy.

A post is durable content with author, visibility scope, creation identity, and deletion/edit history. A follow edge describes a reader's subscription to an author; a block or permission rule can override it. A feed inbox is a derived list of candidate post IDs, not an independent grant to read their bodies.

The interfaces publish a post, follow/unfollow, retrieve a bounded page, and resume from a cursor. Authentication and tenant boundaries apply before graph queries. The small code model fixes one synthetic graph without tenant fields; an enterprise deployment must include them or use a verified global authorization namespace.

## 5.5.11.2 Move work to the side that can afford it

**Fanout on write** copies a candidate post reference into follower inboxes when the author publishes. If an author has f followers, a post creates roughly f inbox writes before retries and batching. Alice's page can then read a compact precomputed candidate list.

**Fanout on read** stores posts primarily by author and combines followed authors' histories when Alice requests her feed. Publication is cheap, but the read may contact many author streams. A hybrid pushes ordinary authors and pulls high-fanout authors during reads.

```text
ordinary author -> follower candidate inboxes --+
                                               v
popular author -> author history -----------> merge
                                               |
                                   current visibility filter
                                               |
                                           ordered page
```

Suppose 100 ordinary authors each publish ten times daily to 50 followers: about 50,000 candidate writes. One announcement author posting ten times to one million followers adds ten million writes by itself. These are hypothetical operation counts, not measured platform statistics. Popular-author handling should follow observed fanout, active-reader fraction, and freshness needs rather than a magical universal follower threshold.

A hybrid changes deduplication too: a post can appear through a delayed inbox update and an author-history path. Merge by stable post identity before display. An inbox rebuild must replay authoritative history without creating duplicated visible posts.

## 5.5.11.3 Keep stale candidates from becoming stale permission

An unfollow can leave old candidate IDs in a materialized inbox. Immediate physical removal from millions of derived records may be expensive, but current follow/visibility checks can prevent serving those candidates. A deleted or newly private post needs an equally explicit eligibility boundary. If the service promises a revocation bound, every cache and body-fetch path must honor it.

The partial serving condition in the fixture is:

```python
if author in follows and (user, author) not in self.blocked:
    if before is None or order < before:
        eligible.append(order)
```

The first condition checks current modeled eligibility. The second implements a chronological cursor, not an offset into a changing list. If a new post arrives above the previous page's boundary, it does not shift old items into duplicates on the next page. It will appear on a fresh view. Deletion, changing permissions, and mutable ranking can still change the visible set; a cursor alone is not a complete historical snapshot.

## 5.5.11.4 Run a popular-author and reconnect example

The complete Python 3.13 file is a serialized projection model. Candidate inboxes are sets, making repeated fanout of one post harmless in this particular chronological design. Production feed stores often need ordered bounded structures and retained generation/checkpoint metadata; this model deliberately uses a full sort for readability.

Runnable file: [feed_projection.py](code/5.5.11/feed_projection.py). From `docs/sde`, run `python code/5.5.11/feed_projection.py`. The complete file is reproduced below.

```python file=feed_projection.py
"""Chronological hybrid fanout model; retained candidates are never authorization."""
class Feed:
    def __init__(self):
        self.posts, self.inboxes = {}, {}
        self.follows = {'alice': {'ann', 'ben', 'celebrity'}}
        self.blocked = set()
        self.pull_authors = {'celebrity'}

    def publish(self, post, author, time):
        meaning = (author,time)
        if post in self.posts:
            if self.posts[post] != meaning:
                raise ValueError('post identity conflict')
            return
        self.posts[post] = meaning
        if author not in self.pull_authors:
            for user, follows in self.follows.items():
                if author in follows:
                    self.inboxes.setdefault(user,set()).add(post)

    def page(self, user, limit, before=None):
        follows = self.follows.get(user,set())
        candidates = set(self.inboxes.get(user,set()))
        candidates.update(post for post,(author,_) in self.posts.items()
                          if author in follows and author in self.pull_authors)
        eligible = []
        for post in candidates:
            author, time = self.posts[post]
            order = (time,post)
            if author in follows and (user,author) not in self.blocked:
                if before is None or order < before:
                    eligible.append(order)
        return sorted(eligible, reverse=True)[:limit]


def main():
    feed = Feed()
    feed.publish('p1','ann',10)
    feed.publish('p2','ben',10)
    feed.publish('p3','celebrity',11)
    feed.publish('p2','ben',10)
    first = feed.page('alice',2)
    assert first == [(11,'p3'),(10,'p2')]
    feed.publish('p4','ann',12)
    assert feed.page('alice',2,before=first[-1]) == [(10,'p1')]
    feed.follows['alice'].remove('ann')
    assert 'p4' in feed.inboxes['alice']
    assert feed.page('alice',10) == [(11,'p3'),(10,'p2')]
    feed.blocked.add(('alice','ben'))
    assert feed.page('alice',10) == [(11,'p3')]
    print('fanout dedupe, pull author, tied timestamps, cursor, unfollow, and block passed')


if __name__ == '__main__':
    main()
```


The executed first page contains the celebrity post and Ben's tied-time post. After a newer Ann post arrives, the second page still returns only the remaining older post under the previous cursor. Removing Ann from current follows hides both of her cached candidates; blocking Ben removes his post too. Those tests distinguish candidate retention from serving permission.

No graph server, distributed inbox, ranking model, or load benchmark was run. The test's post tuple contains identity metadata only; a complete service would fetch bodies after current eligibility and apply deletion/edit rules. An in-memory model cannot establish durable fanout recovery.

## 5.5.11.5 Make the merge and retention budgets explicit

For read fanout, fetch bounded recent lists in sorted order and merge them instead of sorting every post ever written. With F ordered source streams and K emitted candidates, a heap-based merge can use O(K log F) selection work once suitable streams are available. Network fetches, overfetch needed for permission filtering, and source-history bounds remain additional costs.

Precomputed inboxes need maximum length or time retention. An inactive reader need not accumulate an unbounded copied history if the product supports reconstruction or a bounded feed window. Keep authoritative post history and graph state sufficient for the promised recovery, or explain when old content is no longer available.

A cache of an entire user feed can speed repeated reads but has a larger invalidation surface: follows, blocks, edits, deletions, visibility, and ranking all affect it. A cache keyed only by user but ignoring authorization generation can leak removed content. A popular graph datastore does not solve that serving policy automatically.

The TAO paper documents Facebook's read-optimized social-graph storage and its explicit tradeoffs. It is evidence about graph data access in that 2013 system, not a source for claiming our feed algorithm or a current proprietary ranking design. Here the push/pull choices follow from our own workload arithmetic.

## 5.5.11.6 Try the offset under a new post

Page one is positions 0–1. A new post arrives at the front, then page two reads positions 2–3. Can a previously seen post return?

Yes. The insertion shifted the offsets. A deterministic cursor on the chosen order avoids that simple duplication, while a frozen ranking snapshot may be needed for stronger ranked-feed continuity.

For another exercise, delete Ann from Alice's follows but skip the current visibility filter because the inbox was “preauthorized.” Old candidate IDs can still reveal her posts. Materialization remembers past selection, not permanent permission.

A feed moves selection work between publication and reading. Its derived lists are useful shortcuts only when current visibility and a stable paging contract still decide what the reader may actually see.

## Sources

- [TAO: Facebook’s Distributed Data Store for the Social Graph](https://files.usenix.org/s3fs-public/cdn/atc13-bronson.pdf) — First-party 2013 research on graph-oriented storage and read-heavy tradeoffs; not a feed-ranking specification.
- [PostgreSQL 18 LIMIT/OFFSET](https://www.postgresql.org/docs/18/queries-limit.html) — Need for unique ordering and the work retained by large offsets.
- [Python 3.13 heapq](https://docs.python.org/3.13/library/heapq.html) — Heap and sorted-stream merge primitives relevant to a scalable candidate merge; fixture uses a full sort.

Verified on: 2026-12-15
