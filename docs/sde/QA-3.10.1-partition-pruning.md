<a id="topic-3-10-1"></a>
# 3.10.1 Partition pruning

The document service's monthly processing report asks for February, but its plan still examines events from January and March. An index helped individual document lookups; this report wants many rows from one time interval and none from the others. We need to make the irrelevant data's boundaries visible to the planner.

This hypothetical workload will split one logical events table into monthly physical pieces, then inspect whether PostgreSQL excludes pieces that cannot contain an answer. That exclusion is partition pruning. It is different from finding rows efficiently inside a selected piece.

## 3.10.1.1 Put the month boundary into the storage definition

A partitioned table is a logical parent with child tables whose bounds divide a key space. In this fixture the key is `occurred_on`, a date in an agreed reporting calendar. Range partitioning assigns each child a half-open interval: include its lower bound and exclude its upper bound.

```sql
CREATE TABLE events_02 PARTITION OF events
FOR VALUES FROM ('2026-02-01') TO ('2026-03-01');
```

This fragment creates February after the parent exists in the complete program. January and March are defined the same way. A row dated February 1 belongs to February; a row dated March 1 belongs to March, never both.

```text
logical events table
       |
       +-- January: [Jan 1, Feb 1)
       +-- February: [Feb 1, Mar 1)
       +-- March: [Mar 1, Apr 1)
```

The diagram's brackets describe included/excluded boundaries, not array syntax. PostgreSQL routes an INSERT into the matching child and enforces its bound. Ordinary declarative partitioning here remains within one PostgreSQL instance. It does not distribute these children over independent database servers or create additional CPU capacity by itself.

A shard is a data subset assigned to a separately routed database placement, often on another server. Partitioning and sharding both divide data, but their transaction, routing, and operating boundaries can differ. The next units examine those wider boundaries rather than treating a local child table as an independent machine.

## 3.10.1.2 Let the predicate prove which children are irrelevant

The fixture stores 9,000 one-page events evenly over January through March 2026. Each calendar date has 100 rows. February has 28 dates, so the expected total is 2,800 pages.

The report states the key range directly:

```sql
SELECT SUM(pages) FROM events
WHERE occurred_on>=date '2026-02-01'
  AND occurred_on<date '2026-03-01';
```

January's bound cannot overlap this predicate. March's bound cannot overlap it either. The planner can therefore exclude those children and scan only `events_02`. It does not have to read every January row to discover that its date is wrong.

Pruning relies on partition bounds, not on the presence of a useful index. Within February, an index may help a selective tenant/document predicate, while a sequential scan may suit a report consuming most of that month. [3.8.3](QA-3.8.3-planner-statistics-selectivity-and-join-strategies.md#topic-3-8-3) explains that remaining access-path decision.

The test disables pruning inside one transaction as a diagnostic comparison. All three children then appear as scanned relations, although the query returns the same total. That establishes a change in eligible work without inventing a latency improvement. The final answer alone cannot show which children were avoided.

## 3.10.1.3 Inspect expressions and execution-time information

An apparently equivalent filter wraps the key:

```sql
WHERE date_trunc('month',occurred_on::timestamp)
      =timestamp '2026-02-01'
```

This is a predicate fragment used in the test. PostgreSQL 18.1 scans all three children for this expression in the fixture. The optimizer did not turn the expression into the direct partition-key range needed here. This is an observed limitation of this query shape, not a claim that every expression always prevents pruning.

Prefer expressing the intended boundary directly when that preserves the business meaning. For timestamp data, define the reporting time zone and convert the period's boundaries consistently; a local calendar month and a UTC month need not start at the same instant.

A prepared query may not know its parameter values when a generic plan is built. PostgreSQL also supports pruning during execution, including initialization when parameter values become available. The reference forces a generic prepared plan, passes February's dates at EXECUTE, and observes `Subplans Removed=2`.

That field explains why seeing an Append-capable generic plan is not proof every possible child was scanned. Inspect the actual execution evidence: removed subplans, actual loops, and never-executed children where relevant. Likewise, a plan-time-only EXPLAIN cannot establish all execution-time pruning behavior.

## 3.10.1.4 Decide what happens beyond the prepared horizon

The script tries inserting April 1 before an April child exists. PostgreSQL rejects it because no partition accepts the row. A partitioning design therefore needs a creation horizon, monitoring, and a policy for late or unexpectedly dated events.

A DEFAULT partition can accept rows outside the explicit bounds. The test adds one and confirms April's event is stored there using `tableoid`, the physical table identifier exposed for each row. That avoids the immediate missing-boundary rejection, but can also hide a failed monthly-creation job unless the default's contents are monitored.

Moving such rows into later explicit partitions and attaching new children can require validation and locking. Similarly, removing an old partition can support retention without deleting each row individually, but the desired retention boundary, locks, dependencies, and recovery obligations still matter. Do not translate “partition removal is efficient” into permission to drop required history.

The parent primary key includes the partition key: `(tenant_id,event_id,occurred_on)`. PostgreSQL's partitioned uniqueness constraints must include the partition-key columns under its documented restrictions. This key does not separately enforce global uniqueness of `(tenant_id,event_id)` across different dates. If that is the business identity, design an additional suitable authority or change the key/partitioning model rather than assuming each child's unique index covers the whole parent.

## 3.10.1.5 Keep the partition count and workload in the decision

Every partition is not free metadata. Large partition counts can increase planning, metadata, and operating work. A useful time boundary for retention may not match the dominant lookup key; a query without a date restriction may still need many children.

Begin with actual query predicates, retention requirements, data size, and skew. Compare a well-indexed ordinary table with the proposed partitioned layout under representative data. Local pruning can reduce scanned children while leaving a hot current child, shared storage, or connection pressure unchanged.

This lesson proves which child relations the fixture scans, not that a production table must be partitioned at a particular row count or will become a fixed percentage faster. Its result is a mechanism you can inspect before making a capacity claim.

## 3.10.1.6 Run the pruning contrasts

Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Later connection-budget examples also use psycopg-pool 3.3.4. Prepare a virtual environment and a working Docker daemon:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install \
  'psycopg[binary]==3.3.10' 'psycopg_pool==3.3.4'
```

Save the helper below as `scale_lab.py`. It creates a uniquely named container with networking disabled, initializes a scratch PostgreSQL instance, and exposes only a temporary local Unix-socket directory. Local trust authentication and the writable socket directory are teaching conveniences. All data disappears on context exit.

The helper sets `max_connections=40` and `max_prepared_transactions=10` for later bounded examples. These are fixture settings, not sizing recommendations. It keeps an administrative connection and tracks additional connections for cleanup. `plan` actually executes EXPLAIN ANALYZE; pass it only statements appropriate for this disposable lab.

```python file=scale_lab.py
import secrets
import subprocess
import tempfile
from pathlib import Path
import time
import psycopg
from psycopg.conninfo import make_conninfo


def scalar(db,query,values=()):
    return db.execute(query,values).fetchone()[0]


def plan(db,query,values=()):
    return scalar(db,'EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) '+query,
                  values)[0]['Plan']


def nodes(root):
    yield root
    for child in root.get('Plans',[]):
        yield from nodes(child)


class ScaleLab:
    def __enter__(self):
        self.name='sde-scale-'+secrets.token_hex(5)
        self.directory=tempfile.TemporaryDirectory(prefix='pg-scale-')
        self.socket=Path(self.directory.name)
        self.socket.chmod(0o777)
        self.connections=[]
        try:
            self.docker('run','--rm','-d','--network','none',
                '--label','textbook.lesson=3.10','--name',self.name,
                '--tmpfs','/tmp',
                '-v',f'{self.socket}:/var/run/postgresql',
                '--entrypoint','sleep','postgres:18','infinity')
            self.docker('exec',self.name,'install','-d','-o','postgres','-g','postgres','/tmp/lesson-primary')
            self.docker('exec','-u','postgres',self.name,'initdb','-D','/tmp/lesson-primary',
                '-A','trust','--no-locale','-E','UTF8')
            self.docker('exec','-u','postgres',self.name,'pg_ctl','-D','/tmp/lesson-primary',
                '-l','/tmp/lesson-primary.log','-w','-t','15','-o',
                '-k /var/run/postgresql -c max_connections=40 -c max_prepared_transactions=10','start')
            deadline=time.monotonic()+15
            while True:
                try:
                    self.db=self.connect()
                    break
                except psycopg.OperationalError:
                    if time.monotonic()>=deadline:
                        raise
                    time.sleep(0.05)
            return self
        except BaseException:
            self.__exit__(None,None,None)
            raise

    def docker(self,*args):
        result=subprocess.run(['docker',*args],text=True,capture_output=True,timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr[-2000:])
        return result.stdout.strip()

    def conninfo(self,database='postgres',application='scale_lesson'):
        return make_conninfo(host=str(self.socket),user='postgres',dbname=database,
            application_name=application,connect_timeout=3,
            options='-c statement_timeout=5000 -c lock_timeout=2000')

    def connect(self,database='postgres',application='scale_lesson'):
        db=psycopg.connect(self.conninfo(database,application),autocommit=True)
        self.connections.append(db)
        return db

    def __exit__(self,*unused):
        for db in self.connections:
            db.close()
        try:
            self.docker('rm','-f',self.name)
        finally:
            self.directory.cleanup()
```

Save the next reference as `pruning_check.py` beside the helper and run `.venv/bin/python pruning_check.py`. The input data and expected February total are established before plan assertions. Fixed month strings generate only the known fixture DDL; caller values in real applications need appropriate SQL binding/composition.

```python file=pruning_check.py
from scale_lab import ScaleLab,scalar,plan,nodes
from psycopg import errors

with ScaleLab() as lab:
    db=lab.db
    print('server',scalar(db,'SHOW server_version'))
    db.execute('''CREATE TABLE events(tenant_id integer NOT NULL,event_id integer NOT NULL,
        occurred_on date NOT NULL,pages integer NOT NULL,
        PRIMARY KEY(tenant_id,event_id,occurred_on)) PARTITION BY RANGE(occurred_on)''')
    for month,next_month in [('01','02'),('02','03'),('03','04')]:
        db.execute(f'''CREATE TABLE events_{month} PARTITION OF events
            FOR VALUES FROM ('2026-{month}-01') TO ('2026-{next_month}-01')''')
    db.execute("""INSERT INTO events SELECT 1,n,date '2026-01-01'+n%90,1
        FROM generate_series(1,9000) g(n)""")
    db.execute('ANALYZE events')
    query="SELECT SUM(pages) FROM events WHERE occurred_on>=date '2026-02-01' AND occurred_on<date '2026-03-01'"
    expected=scalar(db,query)
    assert expected==2800
    pruned=plan(db,query)
    scanned={n['Relation Name'] for n in nodes(pruned) if 'Relation Name' in n}
    assert scanned=={'events_02'}
    with db.transaction():
        db.execute('SET LOCAL enable_partition_pruning=off')
        unpruned=plan(db,query)
    assert {n['Relation Name'] for n in nodes(unpruned) if 'Relation Name' in n}=={'events_01','events_02','events_03'}
    wrapped=plan(db,"SELECT SUM(pages) FROM events WHERE date_trunc('month',occurred_on::timestamp)=timestamp '2026-02-01'")
    assert len({n['Relation Name'] for n in nodes(wrapped) if 'Relation Name' in n})==3
    db.execute('SET plan_cache_mode=force_generic_plan')
    db.execute('PREPARE month_report(date,date) AS SELECT SUM(pages) FROM events WHERE occurred_on>=$1 AND occurred_on<$2')
    dynamic=plan(db,"EXECUTE month_report('2026-02-01','2026-03-01')")
    assert any(n.get('Subplans Removed',0)==2 for n in nodes(dynamic))
    try:
        db.execute("INSERT INTO events VALUES(1,10001,'2026-04-01',1)")
    except errors.CheckViolation:
        pass
    else:
        raise AssertionError('missing partition accepted')
    db.execute('CREATE TABLE events_other PARTITION OF events DEFAULT')
    db.execute("INSERT INTO events VALUES(1,10001,'2026-04-01',1)")
    assert scalar(db,"SELECT tableoid::regclass::text FROM events WHERE event_id=10001")=='events_other'
    print('February pages',expected,'pruned scans',sorted(scanned))
    print('disabled/wrapped scanned3; generic plan removed2 at execution; missing boundary rejected then routed to DEFAULT')
```

The executed assertions confirmed 2,800 February pages and only the February child scanned. Disabling pruning and wrapping the key each exposed all three child relations. The generic plan removed two subplans at execution, and April's missing-boundary insert failed before the DEFAULT child accepted it.

No production latency benchmark, large partition-count test, time-zone boundary fixture, live attach/detach, or distributed shard placement was tested. The script prints the actual server version because the Docker major-version tag can resolve to a different patch when reproduced.

## 3.10.1.7 Try interpreting a fast-looking plan

A report returns two rows after grouping, but its WHERE clause has no partition-key restriction. Can that small result establish effective pruning?

No. Grouping can collapse a large scan into a tiny output. Inspect which children executed and which predicates excluded them, then evaluate work within those children. Result cardinality and scanned data are different observations.

For an investigation variation, request February's tenant 1 events plus all dates for tenant 2 using an OR condition. Predict why the unrestricted second branch can require other month partitions even though one branch is date-bounded. Test the actual plan before rewriting the predicate, and preserve the intended rows rather than changing the question to obtain pruning.

Partition pruning saves work by proving that a storage region cannot contain an answer. Its effectiveness follows from aligned bounds and predicates, while indexing and capacity planning handle the work that remains.

## Sources

- [PostgreSQL 18: Table Partitioning](https://www.postgresql.org/docs/18/ddl-partitioning.html) — bounds, pruning stages, DEFAULT partitions, constraints, and operating trade-offs.
- [PostgreSQL 18: Using EXPLAIN](https://www.postgresql.org/docs/18/using-explain.html) — actual plan inspection and subplan behavior.
- [PostgreSQL 18: PREPARE](https://www.postgresql.org/docs/18/sql-prepare.html) — generic/custom prepared plans and execution parameters.
- [PostgreSQL 18: System Columns](https://www.postgresql.org/docs/18/ddl-system-columns.html) — tableoid used to verify physical routing.

Verified on: 2026-12-12
