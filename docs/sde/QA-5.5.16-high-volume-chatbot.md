<a id="topic-5-5-16"></a>
# 5.5.16 Tier 3 (AI/data): high-volume chatbot (1M requests; consistent answers; caching)

Guide is asked to serve one million chatbot requests. That number sounds large, but without a time interval it says little about required capacity. The team also wants repeated questions to receive consistent answers and proposes a global answer cache. We will first resolve the traffic model, then follow how reuse can save expensive work—or replay another user's private, obsolete answer very efficiently.

## 5.5.16.1 Turn one million into a load model

For this hypothetical design, interpret the requirement as one million requests per day, with a sustained peak ten times the daily mean. Average arrival is about 11.57 requests per second and peak arrival about 115.74. One million requests in one minute would instead average about 16,667 per second; those are very different services.

Assume four seconds of mean model-slot occupancy and the earlier hypothetical 32 active-call limit. With no reuse, the peak requires roughly 463 active calls on average under a stable throughput assumption. A cache hit rate of 80% still leaves about 23.15 model calls per second, or about 92.6 active calls. Merely saying “most requests hit cache” does not close the capacity gap.

At these assumptions, fitting the mean active demand below 32 would require a peak-effective hit rate above roughly `1 - 32/(115.74*4)`, or 93.1%, before safety margin, retries, or tail effects. That is a constraint to test, not a target that authorizes unsafe reuse. Fresh questions or private conversational contexts may make such a hit rate impossible.

Admission, queuing with useful deadlines, provider quota changes, shorter bounded work, and product-level deferral are additional levers. More API replicas do not create model capacity. Separate incoming request count, new logical questions, cache lookups, model calls, and billed tokens in measurements.

## 5.5.16.2 Define consistency without promising identical prose universally

Answer consistency can mean repeated intent replays the same retained result, repeated equivalent factual questions use the same policy version, or outputs follow stable formatting. These are different promises. A low-temperature configuration is not a universal guarantee of byte-identical output across provider changes, backend implementations, or tool results.

Pin and record prompt/model/configuration, source generation, relevant tool state, locale, and conversation context. Use deterministic formatting and schema validation where possible. A retained result for the same logical operation supplies stronger replay identity than hoping regeneration returns the same words.

Exact response caching reuses a completed answer when its input and eligibility meaning agree. **Semantic caching** reuses an answer for a sufficiently similar query. Similarity can confuse “can export” with “cannot export,” or two questions about different effective dates. Evaluate false reuse on adversarial and domain-specific pairs before enabling it; some personalized or action-bearing requests should remain ineligible.

```text
request -> current identity/eligibility -> exact cache key
                                           |
                       hit -> revalidate -> serve
                       miss -> join/create one inference
                                           |
                          validate generation -> cache + serve
```

## 5.5.16.3 Separate response reuse from prompt-prefix reuse

A response cache can avoid generation entirely. A provider's prompt-prefix cache may reduce repeated input processing while still generating a new answer. It does not provide application-level authorization, answer equivalence, or guaranteed availability of a cache hit.

Amazon Bedrock documents model/API-specific prompt caching and explicitly describes implicit hits as best effort. The design here assumes no provider-specific token thresholds, prices, or retention settings. Verify those against the selected model and deployment before using them in a cost model.

A response cache key should include every dimension that can change allowed output: tenant, principal or verified audience, normalized question, relevant conversation history, corpus/permission generation, prompt/model version, locale, and material tool-state identity. A source-only generation may be insufficient when two users have different document permissions. The fixture conservatively keys by user as well as tenant.

## 5.5.16.4 Coalesce misses without sharing the wrong computation

A **single-flight** mechanism lets simultaneous identical eligible misses join one computation. Its key must match the response-reuse identity. Coalescing solely on question text would send Acme and Beta through one result even if the later cache itself were correctly namespaced.

The partial admission of one computation is:

```python
if key not in self.inflight:
    task = asyncio.create_task(self.generate_and_store(key))
    self.inflight[key] = task
```

This is safe only under the serialized scheduling assumptions used before the next await in this event-loop fixture. A multi-threaded or multi-host implementation needs its own coordination and failure protocol. A distributed lease can expire while inference continues, so duplicate work still needs a budget and a retained owner/recovery policy.

Each caller awaits a shielded shared task so cancelling one waiter does not automatically cancel work needed by another. That choice creates an owner obligation: bound the shared task's deadline and reap its result/error even if all callers disappear. Our test has live awaiters; it is not a complete production background-task manager.

Runnable file: [answer_cache.py](code/5.5.16/answer_cache.py). From `docs/sde`, run `python code/5.5.16/answer_cache.py`. The complete file is reproduced below.

```python file=answer_cache.py
"""Async exact-answer reuse and single-flight; deterministic fake inference."""
import asyncio


class Chatbot:
    def __init__(self):
        self.members = {('alice','Acme'),('bob','Beta')}
        self.corpus = {'Acme':1,'Beta':1}
        self.policy = {'Acme':1,'Beta':1}
        self.cache, self.inflight = {}, {}
        self.calls = 0
        self.gate = None
        self.started = asyncio.Event()

    def key(self, user, tenant, question, history):
        if (user,tenant) not in self.members:
            raise PermissionError('current membership required')
        return (user,tenant,question.strip(),tuple(history),self.corpus[tenant],
                self.policy[tenant],'model-v1','prompt-v2','en')

    async def ask(self, user, tenant, question, history=()):
        key = self.key(user,tenant,question,history)
        if key in self.cache:
            return self.cache[key]
        if key not in self.inflight:
            task = asyncio.create_task(self.generate_and_store(key))
            self.inflight[key] = task
            task.add_done_callback(lambda _: self.inflight.pop(key,None))
        return await asyncio.shield(self.inflight[key])

    async def generate_and_store(self, key):
        user,tenant,question,history,corpus,policy,*_ = key
        self.calls += 1
        self.started.set()
        await asyncio.sleep(0)
        if self.gate is not None:
            await self.gate.wait()
        # Stable deterministic fake; no factual quality claim.
        answer = f'{tenant}: {question}; corpus={corpus}; history={history}'
        if self.key(user,tenant,question,history) != key:
            raise RuntimeError('eligibility/configuration changed during generation')
        self.cache[key] = answer
        return answer


async def main():
    bot = Chatbot()
    first, second = await asyncio.gather(bot.ask('alice','Acme','policy?'),bot.ask('alice','Acme','policy?'))
    assert first == second and bot.calls == 1
    assert await bot.ask('alice','Acme','policy?') == first and bot.calls == 1
    assert 'Beta:' in await bot.ask('bob','Beta','policy?')
    bot.corpus['Acme'] = 2
    assert await bot.ask('alice','Acme','policy?') != first
    bot.gate = asyncio.Event(); bot.started.clear()
    pending = asyncio.create_task(bot.ask('alice','Acme','new question'))
    await bot.started.wait()
    bot.members.remove(('alice','Acme'))
    bot.gate.set()
    try:
        await pending
    except PermissionError:
        pass
    else:
        raise AssertionError('revoked result was served')
    assert not any(key[2] == 'new question' for key in bot.cache)
    print('single-flight, exact hits, tenant/corpus keys, and in-flight revocation passed')


if __name__ == '__main__':
    asyncio.run(main())
```


The executed asyncio test joins two misses into one fake inference, verifies a later exact hit, isolates Beta's answer, misses after Acme's corpus changes, and removes Alice during another generation. The final eligibility check refuses that result and does not cache it. A key checked only at the beginning would miss this particular state change.

Execution used CPython 3.13.11. Inference is a deterministic string function; no model quality, provider cache, GPU throughput, or one-million-request load was tested. Authority is an in-memory serialized model. Rechecking before output cannot undo private bytes already supplied to a provider under an earlier authorization snapshot; deployments must define that boundary explicitly.

## 5.5.16.5 Keep freshness and failure inside the reuse contract

Retain cited source identities with answers and revalidate current eligibility on reuse. A TTL limits time, but cannot make a wrong audience key safe or immediately honor a deletion by itself. If the current source version is unavailable, decide whether to return unavailable, a clearly allowed historical answer, or an abstention. Do not serve stale private policy merely to improve hit rate.

Cache capacity affects model demand: eviction or restart can turn a warm fleet cold, causing many misses together. Apply single-flight, bounded admission, and recovery capacity. A cache should not contain the only copy of accepted operation receipts when the API promises durable replay.

Measure peak hit rate by route/audience, false reuse, stale refusals, coalesced wait time, model-call occupancy, input/output tokens, and deadline failures. Average daily hit rate can conceal a peak dominated by novel questions. Cost estimates should use observed model-call and token distributions, then current provider pricing where relevant; this lesson makes no price claim.

## 5.5.16.6 Try the tempting shared answer

Alice and Bob ask “What is my remaining budget?” with the same model and prompt. Is the question string plus model enough for an exact hit?

No. Identity, current account/tool state, and conversational meaning differ. Prefer a direct authorized tool result with explicit freshness rather than pretending a generic semantic answer is reusable.

For another exercise, increase cache TTL until capacity math fits. If policy updates or permission revocations require shorter freshness, the desired hit rate is unattainable under that contract. Change capacity or product behavior rather than changing the meaning of correctness to match a spreadsheet.

A high-volume chatbot becomes cheaper when it avoids work that really is the same. The hardest part is proving “the same” includes the user, evidence, history, and moment that make the answer valid.

## Sources

- [Amazon Bedrock prompt caching](https://docs.aws.amazon.com/bedrock/latest/userguide/prompt-caching.html) — Distinction between reusable prompt processing and application response reuse; model/API-specific, best-effort implicit hits.
- [Redis key eviction](https://redis.io/docs/latest/develop/reference/eviction/) — Capacity-driven cache loss and eviction policies; no Redis instance used in this fixture.
- [HTTP Caching, RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html) — Reusable representation identity and freshness concepts; application cache is not presented as an HTTP-cache implementation.

Verified on: 2026-12-15
