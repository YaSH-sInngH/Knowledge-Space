<a id="topic-3-6-3"></a>
# 3.6.3 SQL vs NoSQL

The document service now processes invoices, notes, and inspection reports. An invoice has a supplier and an extracted total; a note has an audience; tomorrow a new report may add fields nobody predicted. One engineer proposes a document database because the fields vary. Another insists on relational tables because every document belongs to a business and location.

Both noticed something real. The service has variable content and stable relationships. Choosing a database requires deciding which facts belong together, which rules must survive concurrency, and which questions must remain cheap—not assigning the entire service to one side of a slogan.

## 3.6.3.1 Separate the language, the model, and the deployment

SQL is a language for expressing operations on relational data. A relational model represents facts in relations, commonly implemented as tables with rows and columns, and connects them through keys. Relational systems can enforce relationships and let queries combine facts without requiring every combination to be stored in advance.

NoSQL is an umbrella label for several database families, not a single opposite architecture. A document database stores records with nested structure. A key-value store retrieves a value through a key. A wide-column system organizes rows around partition and clustering keys with product-specific query rules. A graph database makes nodes and relationships central to its traversal model. These choices emphasize different operations, and individual products often support more than one model.

Three independent questions are being mixed in the original argument. What data representation fits the document? What operations and consistency guarantees does the engine offer? How is it deployed, partitioned, replicated, backed up, and operated? A relational engine can store JSON. A document database can validate fields and offer transactions. A distributed system can expose SQL. Inspect the concrete product and configuration rather than inferring all three answers from the label.

## 3.6.3.2 Start with a read that fits in one document

A reader opens invoice 7 and needs its title, supplier, extracted total, and line items together. Embedding those related fields in one document can match that read naturally. An aggregate is a group of facts treated as one meaningful unit for loading or updating; invoice 7 and a bounded set of its line items may form one.

Embedding avoids fetching each small part independently. It can also make an atomic single-document update fit the business operation. But the boundary must be deliberate: an ever-growing history or millions of attached items is not a bounded invoice aggregate. Large shared records can increase transfer cost and make otherwise independent writers contend on the same unit.

Now put the location name inside every invoice. Location 10 changes from `North` to `North Hub`. Should every stored name change? If the field means the current location name, every duplicate requires maintenance. If it means the name printed on the original invoice, preserving `North` may be correct.

Denormalization means storing a derived or duplicated fact to make a read easier. It is neither automatically wrong nor automatically current. Specify whether each copy is a historical snapshot, an eventually updated projection, or a value that must change atomically with its source. The consistency problem from [3.6.2](QA-3.6.2-redis-vs-postgres-for-caching.md#topic-3-6-2) applies regardless of which database holds the copy.

```text
current fact: location 10 -> North Hub
                       |
             join when current name is needed
                       |
invoice 7 -> location 10 + extracted invoice fields
                       |
             optional historical name: North
```

The arrows show two different meanings, not two competing performance claims. A snapshot should be named and documented as a snapshot so future code does not accidentally treat it as current authority.

## 3.6.3.3 Let stable relationships stay explicit

A document must belong to a location within its business. This relationship is shared by invoices and notes, even though their extracted content differs. Typed columns for ID, business, location, kind, and schema version can preserve that stable structure while a JSON column stores variable metadata.

PostgreSQL's `jsonb` stores a processed representation of JSON and supports indexing. It does not preserve input whitespace, object-key order, or duplicate keys as an exact original text copy. Keep the original uploaded artifact separately if byte-level fidelity matters. Storing a file's parsed metadata is not the same as preserving its source.

The fixture creates a composite foreign key from `(business_id,location_id)` to the location table. It also preserves location-scoped uniqueness of the external key. Those are cross-record rules; putting the location number in JSON would not create a foreign key automatically.

For extracted content, first require a JSON object:

```sql
CHECK(jsonb_typeof(metadata)='object')
```

Then express the invoice-specific rule:

```sql
CHECK(kind<>'invoice' OR (metadata ? 'extracted_total'
      AND jsonb_typeof(metadata->'extracted_total')='number'))
```

`?` asks whether the object has a key. `->` retrieves its JSON value, preserving JSON type. `jsonb_typeof` distinguishes a numeric value from a string that looks numeric. For an invoice, `{}` fails because the required key is absent, and `{"extracted_total":"4200"}` fails because its value is a string. A note is allowed to omit that field because its kind makes the first condition true.

This is deliberately limited validation. A number may still be negative or fractional, and the fixture does not establish currency or financial correctness. An extracted candidate total is not an authorized ledger entry. If a value becomes business-critical, specify units, permitted range, precision, and reconciliation rules, and consider a typed column rather than leaving those rules implicit in metadata.

The schema version records the representation contract. This fixture permits only version 1; a real evolution would introduce compatible readers, validate old forms, and migrate deliberately. Flexible storage removes the need to declare every optional field as a column. It does not remove the need for a schema understood by producers and consumers.

MongoDB also supports schema-validation rules for documents. Therefore “NoSQL has no schema” often means that the database does not require identical fields by default, not that shape and type cease to matter. Validation policy and upgrade strategy remain engineering decisions in both models.

## 3.6.3.4 Ask how the database reaches the answer

Suppose the service needs invoices from supplier `Paper`. In the hybrid PostgreSQL design, `metadata->>'supplier'` extracts text for comparison. An expression index stores the result of that expression. The fixture makes it partial by including only rows whose kind is invoice, matching the query's predicate.

```sql
CREATE INDEX invoice_supplier
ON documents((metadata->>'supplier')) WHERE kind='invoice';
```

This is an access path: a structure that can help the engine reach matching rows without examining every document. The fixture verifies query results and index creation, not a speedup. With two rows the planner may reasonably prefer a table scan. Index usefulness needs representative data distribution and an actual execution plan.

In a partition-key-oriented design, access planning often starts earlier. For example, a hypothetical DynamoDB layout could use partition key `BUSINESS#1#LOCATION#10` and sort keys beginning `DOC#...`. This groups one location's document items for a planned query. It does not make “all invoices from supplier Paper across all locations this month” cheap automatically. That requirement may need a separately designed secondary index or another representation.

A partition key determines how data is grouped for access and distribution. A sort key orders items within the selected grouping where the product supports that model. Choosing business alone as the key can concentrate one very large business's traffic. Sharding one business across more keys can spread work but requires additional requests or merge logic for business-wide reads. The relevant question is the hottest key's workload, not just the total record count.

Relational indexes also consume write work and storage, and a poorly chosen tenant predicate can make a relational query expensive. Conversely, adding secondary indexes to a NoSQL design can introduce write cost, propagation lag, and product-specific limits. New query requirements are not free in either model; they shift where the redesign appears.

## 3.6.3.5 Require the exact transaction and read behavior

An operation debits a business's processing credits and creates a document job. If one part succeeds without the other, the system violates its business rule. [3.4.1's transaction lesson](QA-3.4.1-acid.md#topic-3-4-1) explains why atomicity, the all-or-nothing property, matters here.

It is incorrect to say that every NoSQL database lacks transactions. MongoDB supports multi-document transactions on supported replica-set and sharded deployments. DynamoDB offers transactional read and write APIs within documented boundaries. Those features have configuration, isolation, resource, and scope constraints. A single-item atomic write is useful, but it is a different guarantee from an atomic operation spanning several items and relationships.

It is equally incorrect to assume every SQL operation is safe merely because transactions exist. A read-then-write outside an appropriate transaction can still race, and PostgreSQL isolation levels allow different observations. Identify which records and predicates the guarantee must cover, and use the engine's documented mechanism.

Read consistency can differ by access path within one product. DynamoDB tables and local secondary indexes support optional strongly consistent reads, while global secondary indexes provide eventual consistency. An eventually consistent read may lag a completed write; a strongly consistent read on a supported path reflects prior successful writes according to that service's guarantee. A transaction updating base items does not make every asynchronously updated index or downstream consumer an atomic snapshot.

These are documented capabilities, not measurements from this lab. No MongoDB or DynamoDB deployment is executed here, and the example keys are a hypothetical model rather than a validated production design. Before implementing, check the exact service, version, region/deployment mode, and operation documentation.

## 3.6.3.6 Introduce a partition before invoking CAP

Suppose two regions serve document permissions, and the network link between them fails. One side accepts a revocation. The other side cannot learn about it while the link is broken.

If both sides must keep answering every request, the isolated side can answer with permission information inconsistent with the revocation. If each answer must behave as if there were one current copy, some operations must wait or fail rather than return that potentially stale result.

The CAP impossibility result formalizes this conflict in a distributed setting: during a communication partition, a system cannot guarantee both linearizable behavior and availability for every request under the model's assumptions. Linearizability means completed operations can be explained by one order consistent with real-time ordering. Availability here is the formal promise that each request to a non-failing node eventually receives a response, not a monthly uptime percentage. Partition tolerance concerns behavior when messages between parts of the system are lost.

This does not say “choose any two permanently,” and it does not classify all SQL systems as consistent or all NoSQL systems as available. It also does not equate CAP consistency with the consistency letter in ACID, which concerns preserving application rules through valid transactions. Different operations may deliberately make different choices: a cosmetic heading may tolerate an old value, while a permission-sensitive action may refuse service until authority is reachable.

Replication, failover, backups, and recovery then need their own analysis. More replicas can help read capacity or survival of failures; they do not automatically supply correct conflict resolution or a tested restore. A database choice is incomplete until the failure model and recovery procedure are specified.

## 3.6.3.7 Run a hybrid model, then expose a duplicated fact

Executed with CPython 3.13.11, PostgreSQL 18.1, and Psycopg 3.3.10. Reuse `pg_lab.py` and the disposable PostgreSQL setup from 3.6.2. This script replaces only its `model_choice` schema. Save it as `model_check.py` and run `.venv/bin/python model_check.py` with the same `LESSON_DSN`.

`Jsonb(...)` tells Psycopg to adapt a Python dictionary or list as a PostgreSQL JSONB parameter. It keeps values separate from SQL text. Read the table constraints first, the valid and rejected inserts second, and the location rename last.

```python file=model_check.py
from pg_lab import connect
from psycopg import errors
from psycopg.types.json import Jsonb

with connect() as db:
    db.execute('DROP SCHEMA IF EXISTS model_choice CASCADE')
    db.execute('CREATE SCHEMA model_choice')
    db.execute('SET search_path TO model_choice')
    db.execute('''CREATE TABLE locations(
        business_id integer, location_id integer, name text NOT NULL,
        PRIMARY KEY(business_id,location_id))''')
    db.execute("INSERT INTO locations VALUES(1,10,'North'),(2,20,'Other')")
    db.execute('''CREATE TABLE documents(
        id integer PRIMARY KEY, business_id integer NOT NULL,
        location_id integer NOT NULL, external_key text NOT NULL,
        kind text NOT NULL CHECK(kind IN ('invoice','note')),
        schema_version integer NOT NULL CHECK(schema_version=1),
        metadata jsonb NOT NULL,
        FOREIGN KEY(business_id,location_id) REFERENCES locations,
        UNIQUE(business_id,location_id,external_key),
        CHECK(jsonb_typeof(metadata)='object'),
        CHECK(kind<>'invoice' OR (metadata ? 'extracted_total'
              AND jsonb_typeof(metadata->'extracted_total')='number'))
    )''')
    invoice = {'supplier':'Paper','extracted_total':4200,'location_snapshot':'North'}
    note = {'audience':'ops','location_snapshot':'North'}
    db.execute('INSERT INTO documents VALUES(7,1,10,%s,%s,1,%s)',('guide','invoice',Jsonb(invoice)))
    db.execute('INSERT INTO documents VALUES(8,1,10,%s,%s,1,%s)',('notes','note',Jsonb(note)))
    for invalid in ({'extracted_total':'4200'}, {}, []):
        try:
            db.execute('INSERT INTO documents VALUES(9,1,10,%s,%s,1,%s)',('bad','invoice',Jsonb(invalid)))
        except errors.CheckViolation:
            pass
        else:
            raise AssertionError('invalid invoice accepted')
    try:
        db.execute('INSERT INTO documents VALUES(9,1,20,%s,%s,1,%s)',('wrong-owner','note',Jsonb({})))
    except errors.ForeignKeyViolation:
        pass
    else:
        raise AssertionError('cross-business location accepted')
    db.execute('CREATE INDEX invoice_supplier ON documents((metadata->>\'supplier\')) WHERE kind=\'invoice\'')
    result = db.execute('''SELECT id FROM documents WHERE kind='invoice'
        AND metadata->>'supplier'='Paper' ''').fetchall()
    assert result == [(7,)]
    db.execute("UPDATE locations SET name='North Hub' WHERE business_id=1 AND location_id=10")
    values = db.execute('''SELECT l.name,d.metadata->>'location_snapshot'
        FROM documents d JOIN locations l USING(business_id,location_id)
        WHERE d.id=7''').fetchone()
    assert values == ('North Hub','North')
    assert db.execute('SELECT count(*) FROM documents').fetchone()[0] == 2
    print('hybrid rows=2; invalid JSON shape/types and ownership rejected; indexed predicate returns 7; duplicated name went stale')
```

The executed checks stored an invoice and note with different metadata, rejected a missing or wrongly typed invoice total and a nonobject shape, and rejected a cross-business location. The supplier predicate returned document 7. After the location rename, the join returned `North Hub` while the duplicated snapshot still said `North`.

That final observation is not evidence against document databases: both representations were stored in PostgreSQL. It demonstrates that duplication semantics and maintenance protocols matter independently of engine category. No comparative latency or distributed scaling claim is established by this two-row fixture.

## 3.6.3.8 Try making the decision defendable

The team says, “We need NoSQL because invoice fields vary.” Supply a better decision process before reading the answer.

Begin with concrete reads and writes, then identify stable identities, relationship rules, update boundaries, expected growth, hot-key distribution, and failure behavior. Variable extraction fields may fit a document store or JSONB. If location membership, credit transactions, and changing cross-document queries dominate, those requirements may favor retaining relational authority. If bounded aggregates and well-understood key access dominate, a document or key-oriented store may fit. Test representative queries and recovery, and include the team's operating capacity and migration cost.

For an independent variation, require every invoice's extracted total to be a nonnegative whole number of minor currency units. Explain why the existing numeric-type check is insufficient. One solution promotes the accepted amount to a constrained integer column and leaves untrusted extraction candidates in metadata; another uses explicit JSON type, range, and integral-value checks with careful missing/null handling. In both cases, state which value the financial workflow is allowed to trust.

Database families suggest useful starting mechanisms, not complete application guarantees. A defensible choice follows one real operation through representation, access, concurrency, and failure until the trade-off becomes visible.

## Sources

- [PostgreSQL 18: JSON Types](https://www.postgresql.org/docs/18/datatype-json.html) — JSONB representation, operators, and indexing.
- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — composite relationships, uniqueness, and check semantics.
- [MongoDB: Schema Validation](https://www.mongodb.com/docs/manual/core/schema-validation/) — flexible documents with explicit validation rules; live manual inspected on the verification date.
- [MongoDB: Transactions](https://www.mongodb.com/docs/manual/core/transactions/) — multi-document transaction capabilities and deployment considerations.
- [Amazon DynamoDB: Core Components](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.CoreComponents.html) — partition/sort keys and secondary access paths.
- [Amazon DynamoDB: Read Consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html) — table/local-index read options and eventual global-secondary-index reads.
- [Amazon DynamoDB: Transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html) — transactional operations and propagation boundaries.
- [Gilbert and Lynch: Perspectives on the CAP Theorem](https://groups.csail.mit.edu/tds/papers/Gilbert/Brewer2.pdf) — the theorem authors' exposition of the formal model and impossibility result used for the partition discussion.

Verified on: 2026-12-12
