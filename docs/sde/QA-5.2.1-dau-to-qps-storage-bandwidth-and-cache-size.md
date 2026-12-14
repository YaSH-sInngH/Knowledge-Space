<a id="topic-5-2-1"></a>
# 5.2.1 From DAU to QPS, storage, bandwidth, and cache size

Guide's launch worksheet contains three reassuring entries: 10,000 users, fewer than ten questions per second, and 365 gigabytes of documents after a year. Then Beta imports its manual collection, the metadata cache starts empty, and several resource estimates change at once. The arithmetic was not necessarily wrong. The worksheet counted the wrong boundary for each decision.

We will extend the hypothetical tenant-owned document service from [5.1.1](QA-5.1.1-requirements-to-failure-analysis.md#topic-5-1-1). That lesson established the product and traced acceptance, revisions, and recovery. Here we follow its workload through requests, database operations, retained representations, network links, and cached identities. Every workload quantity and performance input below is a scenario assumption unless identified as a calculation or a documented unit definition; no production traffic measurement is being reported.

## 5.2.1.1 Begin with actions per active user

Daily active users, or DAU, counts distinct users active during a defined day. It does not count simultaneous connections, questions, or database queries. To turn users into demand, we need their actions. Guide's baseline assumes 10,000 active users and eight questions per user per day:

```text
10,000 users/day * 8 questions/user = 80,000 questions/day
80,000 questions/day / 86,400 seconds/day
    = about 0.926 questions/second
```

The units cancel because the action count is per active user and the day contains the same observation window. We use a planning day of 86,400 seconds. Queries per second, abbreviated QPS, means the number of operations arriving or completing each second at a specified boundary. In this first calculation the operation is a customer's question, not a SQL statement.

Now account for document revisions separately. The baseline assumes 500 accepted revisions per day. One possible usage mix would be 5% of the active users submitting one revision each, but that is only an illustrative way to obtain 500; the product's real uploader population must be measured. Dividing 500 by 86,400 gives about 0.00579 accepted revisions per second. The customer-facing question-to-revision ratio is 160 to one. Calling that the database's read/write ratio would be a mistake: the service performs several kinds of work per action.

An accepted revision is also not the same as every upload attempt. Failed validations, retries, and abandoned staged uploads can consume bandwidth and temporary storage without adding a revision. The baseline counts accepted business actions; later capacity work must add attempt rates when those matter. For the first worksheet, assume there are no such extra attempts and state that simplification instead of silently treating acceptance counts as wire traffic.

## 5.2.1.2 Give a peak factor a time window

A peak factor multiplies an average rate to represent a busier interval. Using Guide's assumed ten-times question peak gives about 9.26 questions per second. This is a scenario estimate for a sustained interval, not a mathematical bound on every millisecond and not the highest point on a real monitoring graph.

The choice of interval matters. Ten questions arriving together and ten questions spread over a second have the same one-second average but different short-term concurrency and queueing. A ten-minute plateau also differs from a single brief burst because a growing backlog persists. Retain the busiest-window counts and duration alongside the multiplier; averaging over a day can hide both cases.

Do not transfer one peak factor to every operation automatically. Suppose 400 of the day's 500 revisions arrive over one minute during onboarding. That minute contains about 6.67 accepted revisions per second, which is 1,152 times the full-day revision average. A ten-times revision multiplier would predict only 0.0579 revisions per second and miss the import by more than two orders of magnitude. An order of magnitude is a factor of ten; it describes scale, not decimal precision.

This one-minute upload window is a separate view of the batch used in 5.1.1's simplified processing example, where all 400 accepted jobs were treated as available together. Different boundaries need their own arrival timeline. Neither assumption is a measurement of how the real upload and worker stages overlap.

## 5.2.1.3 Trace one question before estimating backend reads

Start with each question's read and external-call path: assume one search request, one model call, one authoritative database read that checks membership and the eligibility of its selected source revisions in a batch, and three cacheable display-metadata lookups. We will add its retained-attempt and result writes below; a question is not a read-only action in this design. The authoritative read remains necessary even if all titles are cached. These operation counts are modeling choices for this design, not properties of every retrieval system or database. They project the work required to process the offered question load; they do not claim that the 32-call provider limit in 5.1.1 can sustain it. Admission failures or a changed request flow would require their own operation counts.

```text
one question -> one search request
             -> one authoritative eligibility read
             -> three display-metadata cache lookups
                -> one cache fill per miss
             -> one SQL attempt-claim transaction
             -> one model call
             -> one SQL terminal-result transaction
```

For metadata lookups, a hit means that an eligible cached representation can be reused; a miss requires loading it. Their implementation and trust boundary were developed in [4.5.1](QA-4.5.1-cache-aside.md#topic-4-5-1). The cache identities still include the tenant, document, revision, and representation where needed, and current authorization is enforced outside this arithmetic. A high hit rate is not a permission check.

For this baseline, assume an 80% hit rate for those three metadata lookups both across the day and within the peak window. These are separate provisional assumptions; one does not establish the other. Each cache miss issues one separate database read in this model, so the remaining 20% of lookups reach the database. Each question therefore induces, on average, one mandatory read plus `3 * 0.2` metadata reads: 1.6 logical database reads. Across the day that is 128,000 reads; under the same assumed peak shape it is about 14.81 reads per second. The cache itself still receives all three lookups, about 27.78 per second at question peak.

Notice what did not shrink. Search and model demand remain about 9.26 calls per second because this cache stores display metadata, not search results or generated answers. A hit in one layer does not imply a hit in another. Nor does 1.6 logical reads imply 1.6 disk reads: buffering, indexes, batching, and query plans determine physical work. Those need database-specific investigation rather than another arbitrary multiplier.

Now change one assumption: the cache is cold. Every metadata lookup misses, making four database reads per question, or about 37.04 per second at the same customer peak. This is 2.5 times the warm-cache load, not five times, because the mandatory read was never eliminated. A newly active tenant can also have poor hits while the aggregate hit rate looks healthy. Test the source under a declared cold-cache workload before depending on the warm number for a capacity promise.

The same miss that caused a source read also populates the cache in our chosen model. Assume one successful cache write, including its expiry, per miss, without batching or duplicate fills. Then `80,000 * 3 * 0.2` gives 48,000 fill writes per day, about 5.56 per second at question peak. The metadata cache receives 27.78 lookups plus 5.56 fills, about 33.33 modeled commands per second. If every lookup misses, fills rise to 27.78 per second and the combined rate becomes 55.56. These counts exclude invalidation, cache administration, replication traffic, and concurrent duplicate loads. A real adapter's batching and contention can change them.

Next carry forward the retained question-attempt identity and bounded result retention chosen in [5.1.1](QA-5.1.1-requirements-to-failure-analysis.md#topic-5-1-1). For this worksheet, choose SQL as the authoritative store for both the attempt and its serialized terminal result. After the required eligibility work, a fresh question inserts its attempt record in one transaction before calling the model. A second transaction updates that record with the completed result before a success response is returned. That is two write transactions and two logical row mutations, not two retained answer rows.

All 80,000 daily questions in this baseline are fresh, successful attempts with new identities; replay, retries, and recovery are outside this success-path count. The fresh claim is an insert checked by the database's uniqueness rule, with no separate application pre-read. A replay needs the appropriate retained-state lookup and authorization, so it requires a different operation ledger. Internal index checks performed by an insert are not extra logical SELECT statements, although they consume database work. Retaining local state also does not establish exactly-once execution of the remote model call.

The question path alone therefore needs 160,000 modeled SQL write transactions per day: about 1.85 per second averaged over the day, and 18.52 per second to serve the assumed question peak at the same rate. This is required write demand, not evidence that the existing 32-call provider quota can serve that peak. A metadata hit does not remove either retained-question write.

For revisions, choose a normal processing path with five SQL transactions. The table follows one correction from its reserved object through completed indexing; each mutation means inserting or updating one logical row, not writing one disk block:

| Revision stage | SQL transactions per revision | Logical row mutations per revision |
|---|---:|---:|
| Reserve staging identity | 1 | 1 staging record |
| Accept correction | 1 | 6: staging publication, revision, document pointer, job, outbox event, request receipt |
| Record relay publication | 1 | 1 outbox record |
| Claim worker processing | 1 | 2: revision state and job state |
| Record worker completion | 1 | 2: revision state and job state |
| Counted normal path | 5 | 12 |

These are explicit design assumptions, not universal properties of an outbox or worker framework. The daily estimate assumes balanced steady work: 500 acceptances and 500 completed processing paths, with no retries or backlog change across the accounting interval. They contribute 2,500 SQL write transactions and 6,000 row mutations. Adding question retention gives 162,500 modeled SQL write transactions per day, about 1.88 per second on average, and 166,000 logical row mutations. The SQL read estimates above still describe the eligibility and display-metadata read path; additional receipt lookups or maintenance queries require separate terms.

The busy-window calculation must preserve stage boundaries. Suppose question peak coincides with the import minute. Assume staging reservation, acceptance, and relay marking each follow its `400/60`, or 6.67-revision-per-second arrival rate. After their pipeline is busy, worker claim and completion each follow the two-revision-per-second processing rate from 5.1.1. The revision write demand in that modeled interval is:

```text
3 arrival-following transactions * (400 / 60) per second
  + 2 worker-following transactions * 2 per second
  = 24 SQL write transactions per second
```

Adding the question path's 18.52 yields about 42.52 modeled SQL write transactions per second if these windows coincide and question-serving capacity is available. This is an interval-level projection, not a bound on individual millisecond bursts. Multiplying every revision stage by 6.67 would incorrectly assume that workers drain the import as fast as it is accepted. A growing accepted backlog is precisely why that assumption fails. Changing the worker rate or the overlap of peaks changes the total.

There are writes outside SQL too. Assume one queue publication per accepted revision on the normal path, and one index batch of 200 passage entries per completed revision. That means 500 queue publications and 500 index batches per balanced day, with 100,000 indexed entries. The busy relay projects 6.67 publications per second; a two-revision-per-second worker projects two index batches or 400 entries per second, rather than 1,333 entries per second merely because that many arrive for eventual processing. Splitting batches, broker replication, or retries adds work at its own boundary.

The ledger can now summarize rates without pretending that a cache command, SQL transaction, and index batch are interchangeable. All rates are rounded here; the executable reference retains exact fractions.

| Write boundary and unit | Count per balanced day | Mean per second | Modeled busy-window rate per second |
|---|---:|---:|---:|
| Question SQL write transactions | 160,000 | 1.852 | 18.52 at served question peak |
| Revision SQL write transactions | 2,500 | 0.02894 | 24.00 under the staged import assumptions |
| Combined modeled SQL write transactions | 162,500 | 1.881 | 42.52 if the modeled windows coincide |
| Metadata-cache fill commands | 48,000 | 0.5556 | 5.56 at the warm-cache question peak |
| Queue publications | 500 | 0.005787 | 6.67 with the busy relay |
| Index batches, 200 entries each | 500 | 0.005787 | 2.00 with the busy workers |

This ledger covers only the declared fresh successful paths. Expiring retained results, retaining identity markers after payload expiry, reconciling abandoned uploads, deleting revisions, and retrying failed jobs create maintenance writes and possibly concentrated bursts; their rates depend on the selected policies and scheduling. Add them before making a whole-system capacity claim. SQL transactions also differ in row count, bytes, indexes, and log work, so equal transaction counts do not imply equal cost. We have counted demand, not measured database, cache, queue, or index capacity.

## 5.2.1.4 Count retained representations rather than just originals

The initial storage estimate is sound for one narrow quantity: 500 revisions per day, two decimal megabytes per original, retained for 365 days, produces 365,000,000,000 bytes. A decimal megabyte, MB, is one million bytes; a decimal gigabyte, GB, is one billion. Every accepted revision contributes, including a correction to an existing document. Counting only distinct document IDs would miss retained history.

Search and recovery make additional representations meaningful. Suppose each revision also retains two megabytes of indexed passage text, an average of 200 numerical vectors with 768 components each stored in four bytes per component, and 4,000 bytes of modeled metadata. A vector is a list of numbers used here to represent a passage for retrieval. These counts, dimensions, and storage formats are explicit hypothetical inputs, not a claim about any embedding model or vector database. Overlap between passages, variable document sizes, or a different numeric encoding would change them.

Each revision's raw vector payload is `200 * 768 * 4 = 614,400` bytes. Across 182,500 revisions in a 365-day year, the worksheet becomes:

| One retained representation | Modeled bytes per year | Decimal GB |
|---|---:|---:|
| Original text files | 365,000,000,000 | 365.000 |
| Indexed passage text | 365,000,000,000 | 365.000 |
| Raw vector components | 112,128,000,000 | 112.128 |
| Revision metadata | 730,000,000 | 0.730 |
| Sum of these modeled payloads | 842,858,000,000 | 842.858 |

The sum is the modeled document payload, not the full physical storage requirement. It excludes retained question attempts and generated results, index structures, storage-engine and allocation overhead, transaction logs, receipts and jobs beyond the metadata allowance, temporary files, and abandoned uploads. The four-kilobyte metadata input is a placeholder to replace with an inventory of actual retained records; it is not a demonstrated row size. The indexed-text input assumes its aggregate size equals the original, with no expansion from overlapping passages.

Now specify copies. If the plan retains two full live copies and one full snapshot of all these modeled payloads, the counted payload total becomes three times 842.858 GB, or 2.528574 decimal terabytes. That assumes a full snapshot rather than incremental backups and still excludes the omitted overheads. A managed storage service may already include replication in its logical capacity or billing contract, so multiplying a quoted billed size by three again can double-count. Capacity, copy count, and cost meters must describe the same boundary.

Retention is another input, not an automatic year-long obligation. Constant arrivals under a strict rolling retention policy eventually produce roughly arrival rate times retention duration, provided deletion actually reclaims the counted data. Retaining current originals indefinitely while deleting old vectors after 90 days requires separate terms for those populations. Guide's physical-retention policy remains an owner decision from [5.1.2](QA-5.1.2-ask-clarifying-questions-before-drawing-anything.md#topic-5-1-2); this worksheet does not silently decide which customer data may be erased.

Question retention needs its own population term rather than a revision multiplier. If a separate planning variant retains the 12,000-byte serialized result for one day, 80,000 fresh results contribute about 960 MB at a constant steady rate, before attempt metadata, longer-lived identity markers, indexes, and copies. That one-day duration is an illustrative input, not an approved retention policy or permission to forget an old attempt identity. A longer payload lifetime increases retained bytes; payload expiry creates cleanup writes that the normal-path ledger above intentionally excludes.

## 5.2.1.5 Put bytes on each network direction

An answer response is assumed to contain 12,000 application bytes, including its answer and citation representation. Multiplying by 80,000 questions gives 960 MB of response payload per day. At the assumed question peak, the same multiplication yields about 111,111 bytes per second, or 0.889 megabits per second. A byte is eight bits, and a megabit is one million bits; omitting that factor of eight changes the estimate substantially.

This is response payload leaving the API. It is not total network traffic. Question bodies arrive in the opposite direction; model prompts and results cross a provider boundary; retrieved passages travel between internal components. Transport headers, encryption records, retries, and connection establishment are not included in the payload calculation. If content is compressed or streamed, measure the relevant encoded bytes and time window rather than assuming the original text length equals bytes on the link.

For the import, 400 originals at two MB each contain 800 MB. Spreading that ingress, meaning incoming data, over 60 seconds requires about 13.33 MB/s of payload, or 106.67 Mbit/s. That is much larger than the answer-response egress, meaning outgoing data, even though question actions dominate the daily counts. If the API forwards all upload bytes to blob storage, that forwarding is another link traversal; it does not make the customer's incoming payload disappear. If clients upload directly to storage, the link boundary changes instead.

Do not add the incoming and outgoing rates and compare the sum to an unspecified network rating. Determine which interfaces and directions carry which traffic, which share a capacity limit, and what portion of the advertised rate is usable application throughput. The useful question is whether the busiest relevant interval fits its actual path, not whether the day's bytes fit in a large-sounding number.

## 5.2.1.6 Size the cache's live identities

A first attempt multiplies request count by response size. That would allocate a new cached title for every read, although repeated reads often reuse the same tenant/document/revision key. A working set is the collection of representations that must be retained to support a workload over the relevant interval. Its distinct identities, their sizes, and their lifetimes determine the data footprint.

Consider a five-second time to live (TTL): a miss inserts a key with a fixed expiry, and a hit does not extend that expiry. Three keys represent Acme document 7 revision 2, Beta document 7 revision 1, and Acme document 8 revision 1. The table follows elapsed seconds from the beginning of a controlled synthetic trace:

| Time | Requested identity | Result | Live keys afterward |
|---:|---|---|---:|
| 0 | Acme/7/2 | Miss; expires at 5 | 1 |
| 1 | Acme/7/2 | Hit; still expires at 5 | 1 |
| 2 | Beta/7/1 | Miss; expires at 7 | 2 |
| 3 | Acme/8/1 | Miss; expires at 8 | 3 |
| 5 | Acme/7/2 | Expired; miss; now expires at 10 | 3 |
| 6 | Acme/7/2 | Hit; still expires at 10 | 3 |
| 7 | Beta/7/1 | Expired; miss; now expires at 12 | 3 |

Seven requests produced two hits and a peak of three live keys. At time 5, remove the expired Acme entry before inserting its replacement; counting both would overstate the live set. The TTL boundary uses `deadline > now`, so equality means expired. The toy trace assumes every supplied key has already passed the application's eligibility checks. It neither implements authorization nor makes old revisions eligible for new questions.

The partial state update for each request is:

```python
expires = {k: deadline for k, deadline in expires.items() if deadline > now}
hit = key in expires
if not hit:
    expires[key] = now + ttl
```

`expires` remembers deadlines, not title contents. The dictionary comprehension builds a new dictionary containing only still-live entries; it does not delete entries from the dictionary while iterating it. A miss stores a new deadline, while a hit leaves the old value alone. The complete reference rejects a decreasing timeline rather than pretending that moving the clock backward is an ordinary forward step.

Save this standalone reference as `cache_trace.py` and run it with Python 3.13. Its inputs use nonnegative integer elapsed seconds in nondecreasing order. It models logical live entries with fixed TTL, no capacity eviction, and instantaneous expiry processing; it is not an implementation of Redis or a measurement of its resident memory.

```python file=cache_trace.py
"""Fixed TTL model, not Redis and not an authorization implementation."""

def trace(accesses, ttl):
    if ttl <= 0:
        raise ValueError('TTL must be positive')
    expires = {}
    rows = []
    previous = 0
    for now, key in accesses:
        if now < previous:
            raise ValueError('timestamps must be nondecreasing and nonnegative')
        previous = now
        expires = {k: deadline for k, deadline in expires.items() if deadline > now}
        hit = key in expires
        if not hit:
            expires[key] = now + ttl
        rows.append((now, hit, len(expires)))
    return rows


def main():
    acme = ('acme',7,2)
    beta = ('beta',7,1)
    other = ('acme',8,1)
    accesses = [(0,acme),(1,acme),(2,beta),(3,other),
                (5,acme),(6,acme),(7,beta)]
    rows = trace(accesses,ttl=5)
    assert rows == [(0,False,1),(1,True,1),(2,False,2),(3,False,3),
                    (5,False,3),(6,True,3),(7,False,3)]
    assert max(count for _,_,count in rows) == 3
    assert sum(hit for _,hit,_ in rows) == 2
    assert trace([],5) == []
    assert trace([(0,acme),(0,beta)],5) == [(0,False,1),(0,False,2)]
    try:
        trace([(2,acme),(1,beta)],5)
    except ValueError:
        pass
    else:
        raise AssertionError('accepted decreasing timestamps')
    print('cache trace passed: 7 requests, 2 hits, 3 peak live keys')


if __name__ == '__main__':
    main()
```

The saved script was executed successfully with Python 3.13.11. It reports:

```text
cache trace passed: 7 requests, 2 hits, 3 peak live keys
```

For a larger plan, assume 2,000 hot metadata entries. This is another provisional workload input, not a number inferred from the seven-request trace. At 1,500 value bytes, 100 key bytes, and 400 bytes of modeled per-entry overhead, each entry consumes 2,000 counted bytes, giving four MB of modeled data. The overhead is not a Redis default. Replace the estimated total entry size using representative deployed encodings and measurements. Redis's `MEMORY USAGE` reports the allocations for the key and value together with their administrative overhead; it is not an overhead-only measurement. If a future sample reported 2,080 bytes for an entry, substitute 2,080 for the entire `1,500 + 100 + 400` term, not for the 400-byte term. For 2,000 equal-sized sampled entries, that illustrative total would be 4.16 MB, not 7.36 MB from adding the raw key and value sizes again. No such Redis sample was collected here. Use representative size classes or the appropriate weighted average when entries differ; a single small key is not evidence for all keys.

If those modeled entries should occupy at most 75% of the allocated cache-data budget, divide four MB by 0.75, obtaining 5,333,334 bytes after rounding upward. Multiplying by 1.25 instead would leave only 20% of the resulting budget unused, not 25%. This data-budget calculation is not a recommendation for a five-MB server: global metadata, buffers, operating-system memory, and any process-level costs not already captured by per-key accounting remain separate. Do not add another blanket overhead allowance for costs already included in the measured entry total. Replication duplicates data budgets; sharding partitions key ownership. Neither word alone tells us the capacity available to one hot tenant.

TTL and rate can provide a useful rough ceiling on newly inserted identities only under a stated arrival model. At a constant 27.78 metadata lookups per second for 600 seconds, there are about 16,667 lookup opportunities. If every lookup were a new key, that many entries could be live with a 600-second TTL. Repeated hot keys can need far less space; bursts, old retained representations, eviction policy, and different expiry behavior change the result. A daily hit-rate assumption does not prove the working set or the peak hit rate. Record those inputs separately and validate them with representative key traces.

## 5.2.1.7 Keep a reproducible worksheet and expose its assumptions

The remaining calculations fit in a small exact-arithmetic worksheet. The following partial fragment preserves the authoritative read rather than applying the hit rate to every operation:

```python
db_reads_day = questions_day * (1 + metadata_lookups * (1-cache_hit))
cold_db_reads_day = questions_day * (1+metadata_lookups)
```

`cache_hit` is `Fraction(4, 5)`, so subtraction produces exactly one fifth. `questions_day` is 80,000 and `metadata_lookups` is three, making the warm result exactly 128,000. Dropping the initial one would remove the eligibility read from the model, predicting only 48,000 reads and teaching an unsafe resource assumption.

The write ledger uses a second helper, `write_ledger`, so its counting assumptions are visible alongside the existing read estimates. Build the question and cache terms first:

```python
question_sql_day = questions_day*2
cache_fills_day = questions_day*3*(1-metadata_hit)
peak_cache_fills = question_peak*3*(1-metadata_hit)
```

The first two-times factor is the claim and terminal-result transactions. The three-times factor is the display-metadata lookup count; only misses populate that cache. `metadata_hit` is a fraction between zero and one. With its default four fifths, the fill term is 48,000 per day; setting it to zero makes every lookup a fill while leaving the question-retention writes unchanged.

Now separate the revision lifecycle's daily count from its busy-window schedule, another partial fragment:

```python
revision_sql_day = revisions_day*5
busy_revision_sql = revision_import_qps*3 + worker_busy_qps*2
```

Five transactions belong to each normally completed revision across the balanced daily window. During the import, only three stages follow new arrivals and two follow worker processing. The complete helper returns those write transaction counts, cache fills, combined cache lookup/fill commands, row mutations, and index batches or entries with distinct names. Its focused checks also compare cold and perfect metadata caches: neither is allowed to erase durable question writes from the estimate.

The network and cache-budget pieces preserve their units as well:

```python
peak_answer_bits_second = question_qps * peak_factor * 12_000 * 8
data_budget_bytes = ceil(Fraction(modeled_cache_bytes, 1) / Fraction(3, 4))
```

`Fraction` represents an exact ratio, as introduced in [5.1.1](QA-5.1.1-requirements-to-failure-analysis.md#topic-5-1-1). `ceil`, the ceiling function, rounds upward to an integer because we cannot allocate a fraction of a byte. Save the complete reference as `capacity_worksheet.py`; it is independent of `cache_trace.py` and requires only Python 3.13's standard library.

```python file=capacity_worksheet.py
"""Hypothetical Guide workload; Python 3.13, standard library."""
from fractions import Fraction
from math import ceil


def estimate():
    day_seconds = 86_400
    questions_day = 10_000 * 8
    question_qps = Fraction(questions_day, day_seconds)
    peak_factor = 10
    metadata_lookups = 3
    cache_hit = Fraction(4, 5)
    # One authoritative batch read is retained for every question.
    db_reads_day = questions_day * (1 + metadata_lookups * (1-cache_hit))
    cold_db_reads_day = questions_day * (1+metadata_lookups)
    accepted_revisions_day = 500

    original_bytes_revision = 2_000_000
    chunk_text_bytes_revision = 2_000_000
    vector_bytes_revision = 200 * 768 * 4
    metadata_bytes_revision = 4_000
    modeled_bytes_revision = (original_bytes_revision + chunk_text_bytes_revision
                              + vector_bytes_revision + metadata_bytes_revision)
    modeled_bytes_year = accepted_revisions_day * 365 * modeled_bytes_revision

    # Each response is assumed to carry 12,000 application bytes.
    answer_payload_bytes_day = questions_day * 12_000
    peak_answer_bits_second = question_qps * peak_factor * 12_000 * 8
    batch_upload_bits_second = Fraction(400*original_bytes_revision*8, 60)
    # Assumed hot set; overhead is a placeholder, not a Redis measurement.
    hot_keys = 2_000
    modeled_entry_bytes = 1_500 + 100 + 400
    modeled_cache_bytes = hot_keys * modeled_entry_bytes
    data_budget_bytes = ceil(Fraction(modeled_cache_bytes, 1) / Fraction(3, 4))
    return {
        'question_qps': question_qps,
        'peak_question_qps': question_qps*peak_factor,
        'db_reads_day': db_reads_day,
        'peak_db_read_qps': db_reads_day/day_seconds*peak_factor,
        'cold_peak_db_read_qps': Fraction(cold_db_reads_day,day_seconds)*peak_factor,
        'revision_qps': Fraction(accepted_revisions_day,day_seconds),
        'original_bytes_year': accepted_revisions_day*365*original_bytes_revision,
        'modeled_bytes_year': modeled_bytes_year,
        'three_payload_copies_bytes': 3*modeled_bytes_year,
        'answer_payload_bytes_day': answer_payload_bytes_day,
        'peak_answer_bits_second': peak_answer_bits_second,
        'batch_upload_bits_second': batch_upload_bits_second,
        'modeled_cache_bytes': modeled_cache_bytes,
        'modeled_cache_data_budget': data_budget_bytes,
    }


def write_ledger(metadata_hit=Fraction(4,5)):
    # Fresh successful work only: no retries, expiry cleanup, or extra copies.
    if not 0 <= metadata_hit <= 1:
        raise ValueError('hit rate must be between zero and one')
    questions_day = 80_000
    revisions_day = 500
    seconds_day = 86_400
    question_peak = Fraction(questions_day,seconds_day)*10
    revision_import_qps = Fraction(400,60)
    worker_busy_qps = 2
    question_sql_day = questions_day*2
    # Reservation, acceptance, relay mark, worker claim, worker completion.
    revision_sql_day = revisions_day*5
    cache_fills_day = questions_day*3*(1-metadata_hit)
    peak_cache_fills = question_peak*3*(1-metadata_hit)
    # Reserve + accept + relay follow arrivals. Claim + complete follow workers.
    busy_revision_sql = revision_import_qps*3 + worker_busy_qps*2
    total_sql_day = question_sql_day+revision_sql_day
    return {
        'question_sql_transactions_day': question_sql_day,
        'mean_question_sql_write_tx_qps': Fraction(question_sql_day,seconds_day),
        'revision_sql_transactions_day': revision_sql_day,
        'mean_revision_sql_write_tx_qps': Fraction(revision_sql_day,seconds_day),
        'total_sql_transactions_day': total_sql_day,
        'mean_sql_write_tx_qps': Fraction(total_sql_day,seconds_day),
        'peak_question_sql_write_tx_qps': question_peak*2,
        'busy_revision_sql_write_tx_qps': busy_revision_sql,
        'coincident_sql_write_tx_qps': question_peak*2+busy_revision_sql,
        'logical_sql_row_mutations_day': questions_day*2+revisions_day*12,
        'cache_fill_writes_day': cache_fills_day,
        'mean_cache_fill_write_qps': cache_fills_day/seconds_day,
        'peak_cache_fill_write_qps': peak_cache_fills,
        'cold_peak_cache_fill_write_qps': question_peak*3,
        'peak_cache_get_set_qps': question_peak*3+peak_cache_fills,
        'cold_peak_cache_get_set_qps': question_peak*6,
        'queue_publications_day': revisions_day,
        'mean_queue_publication_qps': Fraction(revisions_day,seconds_day),
        'busy_queue_publication_qps': revision_import_qps,
        'index_batches_day': revisions_day,
        'mean_index_batch_qps': Fraction(revisions_day,seconds_day),
        'index_entries_day': revisions_day*200,
        'busy_index_entries_qps': worker_busy_qps*200,
    }


def main():
    actual = estimate()
    assert actual == {
        'question_qps': Fraction(25,27),
        'peak_question_qps': Fraction(250,27),
        'db_reads_day': Fraction(128_000),
        'peak_db_read_qps': Fraction(400,27),
        'cold_peak_db_read_qps': Fraction(1000,27),
        'revision_qps': Fraction(5,864),
        'original_bytes_year': 365_000_000_000,
        'modeled_bytes_year': 842_858_000_000,
        'three_payload_copies_bytes': 2_528_574_000_000,
        'answer_payload_bytes_day': 960_000_000,
        'peak_answer_bits_second': Fraction(8_000_000,9),
        'batch_upload_bits_second': Fraction(320_000_000,3),
        'modeled_cache_bytes': 4_000_000,
        'modeled_cache_data_budget': 5_333_334,
    }
    print(f"peak questions/s: {float(actual['peak_question_qps']):.2f}")
    print(f"peak database reads/s: {float(actual['peak_db_read_qps']):.2f}")
    print(f"cold-cache database reads/s: {float(actual['cold_peak_db_read_qps']):.2f}")
    print(f"modeled payload GB/year: {actual['modeled_bytes_year']/10**9:.3f}")
    writes = write_ledger()
    assert writes == {
        'question_sql_transactions_day':160_000,
        'mean_question_sql_write_tx_qps':Fraction(50,27),
        'revision_sql_transactions_day':2_500,
        'mean_revision_sql_write_tx_qps':Fraction(25,864),
        'total_sql_transactions_day':162_500,
        'mean_sql_write_tx_qps':Fraction(1625,864),
        'peak_question_sql_write_tx_qps':Fraction(500,27),
        'busy_revision_sql_write_tx_qps':Fraction(24),
        'coincident_sql_write_tx_qps':Fraction(1148,27),
        'logical_sql_row_mutations_day':166_000,
        'cache_fill_writes_day':Fraction(48_000),
        'mean_cache_fill_write_qps':Fraction(5,9),
        'peak_cache_fill_write_qps':Fraction(50,9),
        'cold_peak_cache_fill_write_qps':Fraction(250,9),
        'peak_cache_get_set_qps':Fraction(100,3),
        'cold_peak_cache_get_set_qps':Fraction(500,9),
        'queue_publications_day':500,
        'mean_queue_publication_qps':Fraction(5,864),
        'busy_queue_publication_qps':Fraction(20,3),
        'index_batches_day':500,
        'mean_index_batch_qps':Fraction(5,864),
        'index_entries_day':100_000,
        'busy_index_entries_qps':400,
    }
    # Cache state changes neither durable question writes nor ingestion writes.
    cold = write_ledger(metadata_hit=Fraction(0))
    assert cold['cache_fill_writes_day'] == 240_000
    assert cold['peak_cache_get_set_qps'] == Fraction(500,9)
    assert cold['total_sql_transactions_day'] == 162_500
    perfect = write_ledger(metadata_hit=Fraction(1))
    assert perfect['cache_fill_writes_day'] == 0
    assert perfect['total_sql_transactions_day'] == 162_500
    print(f"modeled SQL write transactions/day: {writes['total_sql_transactions_day']:,}")
    print(f"coincident SQL write transactions/s: {float(writes['coincident_sql_write_tx_qps']):.2f}")
    print(f"peak metadata cache fills/s: {float(writes['peak_cache_fill_write_qps']):.2f}")
    print('capacity worksheet checks passed')


if __name__ == '__main__':
    main()
```

The saved worksheet was executed successfully with Python 3.13.11, producing:

```text
peak questions/s: 9.26
peak database reads/s: 14.81
cold-cache database reads/s: 37.04
modeled payload GB/year: 842.858
modeled SQL write transactions/day: 162,500
coincident SQL write transactions/s: 42.52
peak metadata cache fills/s: 5.56
capacity worksheet checks passed
```

Its checks establish the arithmetic for fixed inputs, including the separate write ledger and the cold/perfect-cache write invariants. No database, Redis server, model provider, storage service, or network-capacity experiment was executed. In particular, the 80% hit rate, entry overhead, index sizes, and sustained service capacities have not been measured. The table makes the questions for those experiments explicit rather than supplying an unearned capacity guarantee.

## 5.2.1.8 Try changing one resource assumption

Suppose the metadata hit rate falls from 80% to 50% during onboarding. Predict peak database reads per second, and explain whether model demand also changes.

Each question now requires `1 + 3 * 0.5 = 2.5` database reads. Multiplying by `250/27` peak questions per second gives about 23.15 database reads per second. Model demand remains about 9.26 calls per second under the one-call-per-question assumption. Metadata fills rise to about 13.89 per second and the combined cache lookup/fill rate becomes 41.67 per second. The two retained-question SQL write transactions per fresh attempt remain, so their required peak rate stays 18.52 per second. A metadata cache can change source reads and cache writes without reducing generation work or removing the durable result ledger.

Next double the vector component count from 768 to 1,536 while retaining four bytes per component and the same passage count. Does the whole 842.858-GB payload sum double?

Only the vector term doubles, from 112.128 to 224.256 GB per year. The new modeled sum is 954.986 GB, before copies and omitted overheads. A blanket two-times multiplier on originals, indexed text, and metadata would count growth that the changed requirement did not create.

Finally, shorten the upload window from 60 to 30 seconds while keeping the same 800-MB batch. Required incoming payload throughput doubles to about 213.33 Mbit/s, even though daily accepted revision count and yearly retained payload are unchanged. A rate, a stored population, and a total over time answer different questions.

A useful envelope estimate carries its units, time window, and counting boundary all the way to the decision. When the workload changes, those choices tell us which term must change and which reassuring number was never relevant to the bottleneck.

## Sources

- [NIST: Prefixes for binary multiples](https://physics.nist.gov/cuu/Units/binary.html) — byte-to-bit conversion and decimal MB/GB versus binary MiB/GiB definitions; the worksheet uses decimal storage and link units.
- [Google SRE: Handling Overload](https://sre.google/sre-book/handling-overload/) — the need to reason about constrained resources and overload rather than treating request count alone as service capacity.
- [Redis: MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/) — documented per-key memory accounting, including representation overhead; available since Redis 4.0.0, not executed in this lesson.
- [Redis: Key eviction](https://redis.io/docs/latest/develop/reference/eviction/) — cache limits, eviction, and memory costs such as replication or persistence buffers outside the eviction comparison; deployment-specific accounting must be measured.

Verified on: 2026-12-13
