<a id="topic-4-2-5"></a>
# 4.2.5 Django/DRF ORM and serializers

The document list displays three Guide entries, their tenant names, and each document's jobs. It returns the right JSON, but the database records seven SELECTs. Meanwhile a create request includes a tenant field the caller should not control. An object mapper and a serializer can make both paths convenient without deciding either query cost or authority correctly.

This hypothetical service covers [4.2.5](README.md#topic-4-2-5). Django supplies an object-relational mapper, ORM, which constructs database operations through Python models and query objects. Django REST framework, DRF, adds API serializers and request/response tools. Build on [3.3.5's N+1 problem](QA-3.3.5-n-plus-one-queries-causes-detection-and-fixes.md#topic-3-3-5), [3.4.1's transactions](QA-3.4.1-acid.md#topic-3-4-1), and [4.2.2's input/output boundaries](QA-4.2.2-fastapi-pydantic-integration.md#topic-4-2-2).

## 4.2.5.1 Follow a query before it runs

A Django model maps fields and relationships onto database structures. Our Tenant has a name; Document belongs to a tenant and has a title; Job points to a document. A foreign key stores a reference to another row. The reverse relationship `document.jobs` gives access to jobs referring to that document; it is not a permanently preloaded Python list.

`Document.objects.filter(tenant=acme)` constructs a QuerySet, an object describing a database query. Constructing and refining it is generally lazy: the SELECT occurs when evaluation needs results. Iteration, list conversion, and serializer access can trigger that evaluation. The fact that a line resembles ordinary Python collection code does not establish that it has no database cost.

The fixture first converts the same QuerySet to a list twice. Its ordinary result cache lets the second iteration reuse evaluated rows, so the capture observes one SELECT. That cache belongs to that QuerySet instance, not every future query with similar syntax. Creating a new filtered QuerySet or calling methods that create a different query can issue new SQL. Do not mistake this for a shared application cache or a fresh view of later writes.

Filter values are passed through the ORM's parameterized query construction. This helps keep values separate from SQL syntax; it does not make arbitrary raw-SQL string interpolation safe. Tenant isolation still depends on choosing the authorized tenant in the filter. A globally unfiltered QuerySet is not rescued by a serializer that happens to hide the tenant field.

## 4.2.5.2 Let serialization reveal the repeated work

A serializer defines how internal objects become representation data and how incoming data becomes validated input. ModelSerializer can derive common fields and validation from a model, but the API still needs an explicit public/writable field selection.

Our output reads tenant_name through `source='tenant.name'` and includes a nested JobOut serializer. Accessing tenant can issue a query when that relationship is not loaded. Accessing jobs can issue another. With three distinct document objects, the naive traversal performs one document query plus three tenant lookups plus three job queries: seven SELECTs, even though all three documents belong to the same tenant.

```text
naive:
documents: 1 query
  doc 1 -> tenant query + jobs query
  doc 2 -> tenant query + jobs query
  doc 3 -> tenant query + jobs query

eager relationship loading:
documents joined to tenant: 1 query
jobs for those documents:   1 query
```

`select_related('tenant')` joins the single-valued foreign-key relationship into the document query. `prefetch_related('jobs')` performs a separate collection query and associates its rows with the relevant document objects. This difference follows the relationship shape: joining a to-many set can multiply parent rows and complicate pagination, while collecting it separately preserves the parent list.

The improved construction fragment is:

```python
Document.objects.filter(tenant=acme).select_related('tenant').prefetch_related('jobs')
```

The serializer is unchanged. Improving its input access path reduces database work without changing the representation. DRF does not automatically infer every relationship load needed by arbitrary serializer code. A SerializerMethodField, a filtered related-manager call, or a deferred field can introduce new queries despite an otherwise optimized QuerySet. Measure the actual serialization path.

Prefetching also has a consistency boundary: its separate queries can observe intervening writes under ordinary database isolation. A transaction's existence alone does not promise one historical snapshot under every isolation level. Choose the consistency requirement using [3.4.2](QA-3.4.2-isolation-levels.md#topic-3-4-2), and do not interpret two SELECTs as an automatically atomic read of the whole object graph.

## 4.2.5.3 Separate writable values from trusted arguments

For a write serializer, initial_data is the raw submitted data. `is_valid()` constructs validated_data or field/non-field errors; `save()` then invokes the creation/update path with that accepted data. `.data` is serialized representation output, not the trusted input mapping to unpack into a write.

The create path explicitly supplies the authorized tenant at save time:

```python
submitted = DocumentAPI(data={'title': 'New', 'tenant': beta.pk})
submitted.is_valid(raise_exception=True)
saved = submitted.save(tenant=acme)
```

This fragment assumes the surrounding service already authorized Acme. The serializer's declared writable field is title, so submitted tenant information cannot choose the stored owner. Additional keyword arguments to save join the validated write values under server control. The test includes both an undeclared tenant and a read-only tenant_name and observes only title in validated_data.

Read-only/undeclared fields are ignored by this default serializer path; that is different from Pydantic's explicit extra='forbid' policy in 4.2.2. If your API promises to reject unknown fields, implement and test that contract deliberately. Silence is not evidence that the supplied tenant was authorized or used.

A nested read serializer is also not an automatic nested-write algorithm. Creating a document and jobs together requires decisions about allowed identities, ordering, transactions, and partial failure. Keep fields read-only until that write contract is implemented. For updates, `partial=True` changes required-field treatment, but does not infer all business invariants involving omitted existing values.

The database declares uniqueness of `(tenant,title)`. Application validation can give an earlier friendly message, but a concurrent writer can invalidate a precheck. The final constraint remains authoritative. Django model save does not automatically call full_clean; do not assume every ORM write traverses every model/serializer validator.

## 4.2.5.4 Build the small application and count its queries

Use CPython 3.13.11, Django 5.2.9, DRF 3.16.1, and the standard SQLite backend, exercised here with SQLite 3.45.1. Install `Django==5.2.9 djangorestframework==3.16.1` in a virtual environment. Save the files below with the exact package layout, then run `python serializers_lab.py` from their directory.

The fixture configures Django once in a fresh Python interpreter, initializes its application registry before using the models, and creates temporary in-memory tables through a schema editor. This keeps the example runnable without a generated project. A real project should manage schema evolution through migrations; these direct table-creation calls are laboratory setup, not a deployment migration procedure.

Save the application package first:

```python file=lesson_app/__init__.py
# The application package is intentionally empty.
```
```python file=lesson_app/models.py
from django.db import models


class Tenant(models.Model):
    name = models.CharField(max_length=40,unique=True)


class Document(models.Model):
    tenant = models.ForeignKey(Tenant,on_delete=models.CASCADE)
    title = models.CharField(max_length=80)
    processed = models.BooleanField(default=False)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['tenant','title'],name='tenant_title_unique')]
        ordering = ['id']


class Job(models.Model):
    document = models.ForeignKey(Document,on_delete=models.CASCADE,related_name='jobs')
    state = models.CharField(max_length=20)
    class Meta:
        ordering = ['id']
```

The fixture helper configures the installed application so Django knows its model relationships. database creates the three tables before yielding to the test and closes connections afterward. Use it once per fresh script process; it does not reset an already configured Django application in an arbitrary notebook.

```python file=django_fixture.py
from contextlib import contextmanager
import django
from django.conf import settings

settings.configure(SECRET_KEY='fixture-only',INSTALLED_APPS=['lesson_app'],
    DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'}},
    DEFAULT_AUTO_FIELD='django.db.models.BigAutoField',USE_TZ=True)
django.setup()
from django.db import connection,connections
from lesson_app.models import Tenant,Document,Job


@contextmanager
def database():
    with connection.schema_editor() as editor:
        for model in (Tenant,Document,Job):
            editor.create_model(model)
    try:
        yield
    finally:
        connections.close_all()
```

Finally, CaptureQueriesContext records the SQL executed while serializer `.data` is evaluated. Both naive and optimized cases use fresh QuerySets so the earlier cache demonstration cannot hide queries. Exact counts are specific to this fixture and field set; identical output remains part of the acceptance check.

```python file=serializers_lab.py
from django_fixture import database
from django.db import connection,IntegrityError,transaction
from django.test.utils import CaptureQueriesContext
from rest_framework import serializers
from lesson_app.models import Tenant,Document,Job


class JobOut(serializers.ModelSerializer):
    class Meta:
        model = Job
        fields = ['id','state']


class DocumentAPI(serializers.ModelSerializer):
    tenant_name = serializers.CharField(source='tenant.name',read_only=True)
    jobs = JobOut(many=True,read_only=True)
    class Meta:
        model = Document
        fields = ['id','title','tenant_name','jobs']
        read_only_fields = ['id']


if __name__ == '__main__':
    with database():
        acme,beta = Tenant.objects.create(name='acme'),Tenant.objects.create(name='beta')
        for i in range(3):
            doc = Document.objects.create(tenant=acme,title='Guide '+str(i))
            Job.objects.create(document=doc,state='queued')
        Document.objects.create(tenant=beta,title='Private')
        qs = Document.objects.filter(tenant=acme)
        with CaptureQueriesContext(connection) as cached:
            assert len(list(qs))==3
            assert len(list(qs))==3
        assert len(cached)==1
        with CaptureQueriesContext(connection) as naive:
            first = DocumentAPI(Document.objects.filter(tenant=acme),many=True).data
        with CaptureQueriesContext(connection) as optimized:
            second = DocumentAPI(Document.objects.filter(tenant=acme).select_related('tenant').prefetch_related('jobs'),many=True).data
        assert first==second and len(first)==3
        assert len(naive)==7 and len(optimized)==2,(len(naive),len(optimized))
        invalid = DocumentAPI(data={'title':' '})
        assert not invalid.is_valid() and 'title' in invalid.errors
        submitted = DocumentAPI(data={'title':'New','tenant':beta.pk,'tenant_name':'beta'})
        assert submitted.is_valid(),submitted.errors
        assert set(submitted.validated_data)=={'title'}
        saved = submitted.save(tenant=acme)
        assert saved.tenant_id==acme.pk
        try:
            with transaction.atomic():
                Document.objects.create(tenant=acme,title='New')
        except IntegrityError:
            pass
        else:
            raise AssertionError('database uniqueness failed')
        assert Document.objects.filter(tenant=acme,title='New').count()==1
        assert 'processed' not in DocumentAPI(saved).data
        print('lazy queryset cache:1 query; nested naive:7 optimized:2; equal output; server-owned tenant; database uniqueness verified')
```

The executed checks observed one SELECT for two evaluations of one cached QuerySet, seven for naive nested serialization, and two with explicit relationship loading. The two serialized lists were equal and contained only Acme's three documents. Blank-title validation failed, server-supplied ownership prevailed, and the database rejected a duplicate tenant/title.

The IntegrityError is caught outside `transaction.atomic()`, so the failed transaction/savepoint has already rolled back before the next query. Catching database errors inside a still-broken atomic block and continuing to query is an unsafe recovery pattern. SQLite execution here does not establish PostgreSQL row-locking or production query-plan behavior.

## 4.2.5.5 Try optimizing the wrong access

Replace `document.jobs.all()` with a differently filtered related query inside a custom output field. Does prefetching jobs automatically guarantee no new query? **Explanation:** a differently constructed query can bypass the ordinary prefetched related cache. Either prefetch the exact intended relationship/filter with an explicit destination attribute, use an appropriate annotation, or count and accept the additional work under the actual contract.

For a larger variation, paginate documents and include each one's two newest jobs. **Solution reasoning:** limit the parent page first, specify a total job order, then use the [3.7.3 top-N-per-group reasoning](QA-3.7.3-top-n-per-group.md#topic-3-7-3) to design the bounded related selection rather than fetching all historical jobs and slicing in Python. Check parent count, per-parent results, SQL count, and the database plan. A fixed query count alone can conceal an enormous unbounded result set; use the access-path reasoning from Chapter 3 rather than treating “two queries” as the entire performance target.

The ORM describes database work, and a serializer traverses objects into a contract. Their convenience becomes dependable when the engineer can account for both the queries issued and the authority allowed into each write.

## Sources

- [Django 5.2: QuerySet API](https://docs.djangoproject.com/en/5.2/ref/models/querysets/) — lazy evaluation, result caching, select_related/prefetch_related, and query-method qualifications.
- [DRF: Serializers](https://www.django-rest-framework.org/api-guide/serializers/) and [Serializer relations](https://www.django-rest-framework.org/api-guide/relations/) — validation/save boundaries, read-only fields, nested relationships, and explicit query optimization; exercised with DRF 3.16.1.
- [Django 5.2: Model instances](https://docs.djangoproject.com/en/5.2/ref/models/instances/) — model saving and the explicit full_clean boundary.
- [Django 5.2: Database transactions](https://docs.djangoproject.com/en/5.2/topics/db/transactions/) — autocommit, atomic blocks, and handling database failures outside broken transaction scopes.

Verified on: 2026-12-13
