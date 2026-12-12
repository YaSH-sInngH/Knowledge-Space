<a id="topic-3-5-4"></a>
# 3.5.4 Alembic and Django migration internals

The document service now has a safe migration plan, and somebody asks whether Alembic or Django can generate the whole thing. A tool can see that one field disappeared and another appeared. It cannot see that old workers still run, that two names temporarily mean the same thing, or that a location assignment needs a business decision.

Migration frameworks make changes repeatable by recording operations and dependencies. Understanding those records lets us use the frameworks without confusing a successful command with a safe service transition. This lesson follows the same document table through two small migration histories.

## 3.5.4.1 Three representations that can disagree

The application model describes the schema current code expects. Migration files describe the steps for reaching states over time. The live database contains the actual tables and a ledger recording applied migrations. A ledger is simply a record of which migration identifiers the tool believes have run.

```text
model definition -> candidate migration -> reviewed file
                                                |
                                      dependency planner
                                                |
                                  operations sent to database
                                                |
                                    applied-history ledger
```

The model is not the live table, and the history ledger is not a continuous audit of that table. Manually editing schema can create drift: disagreement between the expected and actual state. Marking a revision applied can create the opposite disagreement by changing history without changing tables.

A migration graph represents dependencies as directed relationships. If revision B depends on A, A must be available before B is applied. A head is a revision with no later dependent revision on that branch. Multiple developers can produce multiple heads; filenames sorted alphabetically do not resolve that branch structure. Review the operations and dependencies when merging branches, because a graph merge alone does not prove the underlying changes are compatible.

We will make a simple chain: create documents with `title`, then add nullable `summary`. Using `summary` keeps this framework experiment independent of the live-rename bridge in [3.5.2](QA-3.5.2-zero-downtime-and-phased-migrations.md#topic-3-5-2). After understanding the machinery, we will ask what happens when a model instead renames `title`.

## 3.5.4.2 Follow an Alembic revision into the database

Alembic uses SQLAlchemy, a Python SQL toolkit, to connect to the database and express schema operations. Its migration environment includes `env.py`, which configures the database connection and migration context. The context holds the configuration needed to apply operations and track revision progress.

Our first revision declares its graph identity explicitly:

```python
revision = 'r1'
down_revision = None
```

`None` means it has no parent revision. Its `upgrade()` creates the table. The second revision sets `revision='r2'` and `down_revision='r1'`; its upgrade adds the new column. These are deliberately short fixture identifiers, not a recommendation to replace a project's usual generated revision IDs.

The consequential operation in revision r2 is:

```python
op.add_column('documents', sa.Column('summary', sa.Text, nullable=True))
```

`op` is Alembic's operations interface. `sa.Column` describes the field being added, and `nullable=True` permits existing rows to lack it. The framework dispatches this operation through its database implementation; the actual SQL and transactional guarantees depend on the backend.

`command.upgrade(config,'r1')` loads the environment and applies the path to r1. We insert `(1,'Guide')` at that state. Upgrading to `head` applies r2 and records r2 in `alembic_version`. With branches, that table can have more than one current head; do not generalize this fixture's single row into a universal schema-history rule.

Now set summary to `Manual`, downgrade to r1, and upgrade again. The downgrade drops the column. Re-adding an empty nullable column produces NULL, not `Manual`. A supplied `downgrade()` provides an operation to run backward; it does not guarantee that discarded information can be reconstructed.

The fixture uses `engine.begin()` for application writes, which commits on success and rolls back on exception. `engine.connect()` is used for observations. The `env.py` connection and migration context own the migration execution boundary. In a production environment, keep the project's reviewed environment configuration instead of replacing it with this deliberately minimal fixture.

## 3.5.4.3 Test what generation and stamping cannot know

Autogeneration compares database structure with SQLAlchemy's target `MetaData`, an in-memory description of desired tables. It produces candidate operations. It cannot reliably infer that removing `title` and adding `display_title` expresses a rename rather than deleting one concept and adding another.

The executable test defines target metadata with `display_title` replacing `title`, then calls:

```python
differences = compare_metadata(MigrationContext.configure(db), desired)
kinds = {change[0] for change in differences}
assert {'add_column','remove_column'} <= kinds
```

`MigrationContext.configure(db)` supplies a live connection for comparison. Each difference describes a proposed structural change; the set comprehension extracts its operation type. The assertion checks for add and remove proposals. It deliberately does not apply them, because that could discard existing titles.

Edit generated migrations to reflect the reviewed plan. A direct rename can be appropriate when all callers can change together; an overlapping fleet needs the expansion and contraction taught earlier. Autogeneration also cannot infer the mapping source or product meaning from [3.5.3](QA-3.5.3-defend-your-business-to-location-scoped-migration.md#topic-3-5-3).

Next the fixture calls `command.stamp(config,'r1')` while the actual database still has `summary`. It then confirms that the ledger reports r1 and the column still exists. Stamping changes revision bookkeeping without executing the upgrade or downgrade operations. It is useful only when you have independently established which schema state should be recorded, such as a carefully verified baseline. It is dangerous as a way to silence a migration error.

Restore the ledger to head afterward; this controlled mismatch exists only to show the distinction. The exact commands and assertions are in the complete reference below.

## 3.5.4.4 Reconstruct the model Django had at the time

Django stores migration dependencies and a list of declarative `Operation` objects. An operation such as `AddField` contributes to two processes: updating the historical model state and making the corresponding database change. Django can reconstruct a model state by replaying migration operations in memory, without requiring the current application model to look like an earlier version.

This matters for data migrations. After adding `summary`, our data operation derives it from `title`. Importing today's application model in that migration would make old history depend on future code. Tomorrow that model may rename `title` or acquire another required field; replaying the migration on a fresh database would then ask the wrong model to query an intermediate table.

Use the historical app registry supplied to `RunPython`:

```python
def fill_summary(apps, schema_editor):
    Document = apps.get_model('labapp', 'Document')
    alias = schema_editor.connection.alias
    for document in Document.objects.using(alias).all():
        document.summary = document.title.upper()
        document.save(using=alias, update_fields=['summary'])
```

`apps.get_model` retrieves the model as it exists at this operation's point in history. Because `AddField` appears before `RunPython` in the migration, that state includes `summary`. Historical models do not carry all custom behavior from current model classes; keep migration logic self-contained or preserve the referenced support code as documented.

`schema_editor.connection.alias` identifies the database connection executing this migration. `.using(alias)` selects that database for the query, and `save(using=alias,...)` uses it for the write. Otherwise a multi-database project could read or update the default database while migrating another one. Project routing rules also need review.

For the one fixture row, `Guide.upper()` produces `GUIDE`; assigning it updates the Python object, and `save(update_fields=['summary'])` writes that field. This row-by-row loop is intentionally small. A large repair needs the batching, resumability, and operational controls developed in 3.5.1, often implemented as a separately controlled worker rather than one long framework migration.

The reverse function is `RunPython.noop`, meaning this operation performs no reverse data transformation. Reversing the earlier `AddField` still drops summary afterward. An uppercased string does not contain enough information to recover original capitalization; in this fixture the original title remains, but discarded manually edited summaries would still be lost.

## 3.5.4.5 Inspect the graph, historical state, and emitted SQL

`MigrationExecutor` combines loaded files, dependency information, and applied records into an execution plan. In the empty fixture database the plan for 0002 is 0001 followed by 0002. The `backwards` flag is false for each, indicating forward application.

Apply only 0001. The current Python model already defines `summary`, but the historical model reconstructed at 0001 does not. Inserting `Guide` using that historical model matches the table that actually exists. The test checks both model field sets so this distinction is visible rather than assumed.

Create a fresh executor after the first migration to reload applied state, then migrate to 0002. `AddField` changes the schema, and `RunPython` fills the row. `MigrationRecorder` reads the `django_migrations` ledger; both migration identities must be present.

Finally `sqlmigrate` renders SQL for inspection. The output includes the column addition; it cannot fully render arbitrary Python data logic into a SQL script. Inspect SQL alongside the Python operation, deployment plan, and backend lock requirements. The presence of a harmless-looking ALTER statement says little about the volume of work a following Python function may perform.

Django's `--fake` is another history-only mechanism: it changes applied status without applying the associated schema operations. As with Alembic stamping, use it only with independently verified state. It does not repair an incomplete migration.

## 3.5.4.6 Put transaction boundaries where the database requires them

PostgreSQL supports transactional execution of many schema changes, and Django migrations on a backend supporting transactional schema changes are atomic by default. Atomic means the migration's database work is intended to commit or roll back together. This convenience can hold locks for longer than a staged service rollout permits.

A PostgreSQL concurrent index build cannot execute inside a transaction block. In Django, its PostgreSQL `AddIndexConcurrently` operation therefore requires a non-atomic migration, typically `atomic=False` on the migration class. In Alembic, `op.get_context().autocommit_block()` provides an explicit autocommit boundary when needed. That boundary can commit preceding work; it is not a nested savepoint with ordinary rollback semantics.

Keep such operations deliberately separated and resumable. If a non-atomic migration fails after one operation, the ledger may not say the whole migration completed even though some database work remains. Inspect the real schema and index validity before retrying. Do not assume that rerunning an unconditional CREATE statement will safely resume an interrupted operation.

Django's `SeparateDatabaseAndState` can pair a database operation with the state change Django should remember. It is useful for advanced operations not directly expressed by an ordinary field or index change. Its two sides must describe the same intended result; incorrect state operations can make later generated migrations unsafe. It is a precise escape hatch, not a reason to skip schema verification.

The frameworks provide operation ordering and bookkeeping. The database provides locks and constraint enforcement. Application compatibility, business mapping, pause criteria, and recovery decisions remain the engineer's responsibility.

## 3.5.4.7 Run the two complete framework experiments

These scripts use temporary directories and separate SQLite databases; no PostgreSQL server or helper from earlier lessons is needed. They were executed with CPython 3.13.11, SQLite 3.45.1, Alembic 1.20.1, SQLAlchemy 2.0.59, and Django 5.2.20. SQLite is useful here for inspecting history and state. Its schema-change and concurrency behavior does not establish PostgreSQL lock behavior.

```bash
python3.13 -m venv .venv-frameworks
.venv-frameworks/bin/python -m pip install   'alembic==1.20.1' 'SQLAlchemy==2.0.59' 'Django==5.2.20'
.venv-frameworks/bin/python alembic_check.py
.venv-frameworks/bin/python django_check.py
```

Save each following block under its indicated filename. `TemporaryDirectory` creates an isolated directory and removes it when its context exits. The scripts write miniature migration projects there so their files, databases, and assumptions are fully reproducible. They are teaching fixtures, not replacements for a project's generated scaffolding.

```python file=alembic_check.py
from pathlib import Path
from tempfile import TemporaryDirectory
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
import sqlalchemy as sa

with TemporaryDirectory() as directory:
    root = Path(directory)
    versions = root / 'versions'
    versions.mkdir()
    (root / 'env.py').write_text('''
from alembic import context
from sqlalchemy import create_engine
engine = create_engine(context.config.get_main_option('sqlalchemy.url'))
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
''')
    (versions / 'r1.py').write_text('''
from alembic import op
import sqlalchemy as sa
revision = 'r1'
down_revision = None
def upgrade():
    op.create_table('documents', sa.Column('id', sa.Integer, primary_key=True),
                    sa.Column('title', sa.Text, nullable=False))
def downgrade():
    op.drop_table('documents')
''')
    (versions / 'r2.py').write_text('''
from alembic import op
import sqlalchemy as sa
revision = 'r2'
down_revision = 'r1'
def upgrade():
    op.add_column('documents', sa.Column('summary', sa.Text, nullable=True))
def downgrade():
    op.drop_column('documents', 'summary')
''')
    config = Config()
    config.set_main_option('script_location', str(root))
    config.set_main_option('sqlalchemy.url', f'sqlite:///{root / "database.sqlite"}')
    engine = sa.create_engine(config.get_main_option('sqlalchemy.url'))
    command.upgrade(config, 'r1')
    with engine.begin() as db:
        db.execute(sa.text("INSERT INTO documents VALUES(1,'Guide')"))
    command.upgrade(config, 'head')
    assert ScriptDirectory.from_config(config).get_heads() == ['r2']
    with engine.begin() as db:
        assert db.scalar(sa.text('SELECT version_num FROM alembic_version')) == 'r2'
        db.execute(sa.text("UPDATE documents SET summary='Manual'"))
    command.downgrade(config, 'r1')
    command.upgrade(config, 'head')
    with engine.connect() as db:
        assert db.scalar(sa.text('SELECT summary FROM documents')) is None
        desired = sa.MetaData()
        sa.Table('documents', desired,
                 sa.Column('id', sa.Integer, primary_key=True),
                 sa.Column('display_title', sa.Text, nullable=False),
                 sa.Column('summary', sa.Text))
        differences = compare_metadata(MigrationContext.configure(db), desired)
        kinds = {change[0] for change in differences}
        assert {'add_column','remove_column'} <= kinds
    command.stamp(config, 'r1')
    with engine.connect() as db:
        assert db.scalar(sa.text('SELECT version_num FROM alembic_version')) == 'r1'
        assert 'summary' in {c['name'] for c in sa.inspect(db).get_columns('documents')}
    command.stamp(config, 'head')
    engine.dispose()
    print('r1 -> r2; downgrade lost summary data; rename proposed as add/drop; stamp changed ledger only')
```

The Alembic run confirmed the r1-to-r2 graph, the ledger value, loss of `Manual` after downgrade/re-upgrade, add/drop rename proposals, and a stamped ledger disagreeing with the still-present column. All database connections were closed before temporary cleanup.

```python file=django_check.py
from pathlib import Path
from tempfile import TemporaryDirectory
from io import StringIO
import sys
import django
from django.conf import settings

with TemporaryDirectory() as directory:
    root = Path(directory)
    app = root / 'labapp'
    migrations = app / 'migrations'
    migrations.mkdir(parents=True)
    (app / '__init__.py').write_text('')
    (migrations / '__init__.py').write_text('')
    (app / 'models.py').write_text('''
from django.db import models
class Document(models.Model):
    title = models.TextField()
    summary = models.TextField(null=True)
''')
    (migrations / '0001_initial.py').write_text('''
from django.db import migrations, models
class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.CreateModel(name='Document', fields=[
        ('id', models.AutoField(primary_key=True)),
        ('title', models.TextField()),
    ])]
''')
    (migrations / '0002_summary.py').write_text('''
from django.db import migrations, models
def fill_summary(apps, schema_editor):
    Document = apps.get_model('labapp', 'Document')
    alias = schema_editor.connection.alias
    for document in Document.objects.using(alias).all():
        document.summary = document.title.upper()
        document.save(using=alias, update_fields=['summary'])
class Migration(migrations.Migration):
    dependencies = [('labapp', '0001_initial')]
    operations = [
        migrations.AddField(model_name='document', name='summary',
                            field=models.TextField(null=True)),
        migrations.RunPython(fill_summary, migrations.RunPython.noop),
    ]
''')
    sys.path.insert(0, str(root))
    settings.configure(INSTALLED_APPS=['labapp'], SECRET_KEY='local-fixture',
        DEFAULT_AUTO_FIELD='django.db.models.AutoField',
        DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3',
                              'NAME': str(root / 'django.sqlite')}})
    django.setup()
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from django.db.migrations.recorder import MigrationRecorder
    from django.core.management import call_command
    from labapp.models import Document as CurrentDocument
    first = ('labapp','0001_initial')
    second = ('labapp','0002_summary')
    executor = MigrationExecutor(connection)
    assert [(m.name, backwards) for m, backwards in executor.migration_plan([second])] == [
        ('0001_initial',False), ('0002_summary',False)]
    executor.migrate([first])
    HistoricalDocument = executor.loader.project_state([first]).apps.get_model('labapp','Document')
    assert 'summary' not in {f.name for f in HistoricalDocument._meta.fields}
    assert 'summary' in {f.name for f in CurrentDocument._meta.fields}
    HistoricalDocument.objects.create(title='Guide')
    executor = MigrationExecutor(connection)
    executor.migrate([second])
    assert CurrentDocument.objects.get().summary == 'GUIDE'
    applied = MigrationRecorder(connection).applied_migrations()
    assert first in applied and second in applied
    rendered = StringIO()
    call_command('sqlmigrate','labapp','0002',stdout=rendered)
    assert 'summary' in rendered.getvalue() and 'ALTER TABLE' in rendered.getvalue()
    connection.close()
    print('graph ordered two migrations; historical model omitted summary; RunPython produced GUIDE; ledger and SQL checked')
```

The Django run confirmed graph ordering, the absence of summary from the 0001 historical model, `GUIDE` after the data migration, both applied records, and rendered SQL containing the column addition. It does not test Django's PostgreSQL concurrent-index operation; that behavior was checked against the official documentation rather than executed in this SQLite fixture.

## 3.5.4.8 Try diagnosing a false success

A teammate manually adds `summary` in production, then stamps the database at r2 because the migration would otherwise report a duplicate column. What must be established before accepting that action?

Compare the complete intended migration with reality: field type, nullability, defaults, constraints, indexes, any data transformation, dependencies, and prior revision state. A matching column name alone is insufficient. If the real revision also filled summaries, stamping would skip that work. Capture evidence and choose an explicit repair or verified baseline rather than merely changing the ledger to make a command pass.

For an independent variation, change Django's data function to import the current `Document` directly, then add a later required field to the current model without adding it to 0001 or 0002. Predict why a fresh replay can fail even though an already-upgraded database appears healthy. Restore historical model lookup and explain which schema state each query now uses.

With the direct import, an ordinary query on the current model selects the later field even though the intermediate database has no such column. That can fail before the loop updates anything. The historical registry instead supplies the fields available at the RunPython operation's position, so the query and its save match the intermediate schema. The later field belongs to a later state and is introduced only when its migration runs.

Migration history is executable knowledge about how a database reached its present shape. Frameworks preserve and replay that knowledge; your design must still explain why each intermediate shape is safe for the people and processes using it.

## Sources

- [Alembic Tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html) — migration environments, revision dependencies, upgrade paths, and version tracking; documentation inspected for installed Alembic 1.20.1.
- [Alembic: Auto Generating Migrations](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) — candidate comparisons and the limits of rename detection.
- [Alembic Commands: stamp](https://alembic.sqlalchemy.org/en/latest/api/commands.html#alembic.command.stamp) — history stamping without migration execution.
- [Alembic Runtime Objects: autocommit_block](https://alembic.sqlalchemy.org/en/latest/api/runtime.html#alembic.runtime.migration.MigrationContext.autocommit_block) — autocommit boundaries and unconditional commit considerations.
- [Django 5.2: Migrations](https://docs.djangoproject.com/en/5.2/topics/migrations/) — graphs, historical models, backend differences, and transaction behavior.
- [Django 5.2: Migration Operations](https://docs.djangoproject.com/en/5.2/ref/migration-operations/) — RunPython, database aliases, reverse functions, and SeparateDatabaseAndState.
- [Django 5.2: PostgreSQL Migration Operations](https://docs.djangoproject.com/en/5.2/ref/contrib/postgres/operations/#concurrent-index-operations) — concurrent index operations and the non-atomic migration requirement.
- [Django 5.2: migrate command](https://docs.djangoproject.com/en/5.2/ref/django-admin/#migrate) — fake application of migration records and its risks.

Verified on: 2026-12-12
