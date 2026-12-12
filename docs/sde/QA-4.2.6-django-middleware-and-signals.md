<a id="topic-4-2-6"></a>
# 4.2.6 Django middleware and signals

A document save triggers a notification, but the surrounding transaction later rolls back. Elsewhere an import updates the same model and sends no notification at all. Adding another receiver does not fix this inconsistency until we identify which event the code actually observes.

Our hypothetical service now separates request wrappers from model-event observers. This page covers [4.2.6](README.md#topic-4-2-6), building on [4.2.5's Django fixture](QA-4.2.5-django-drf-orm-and-serializers.md#topic-4-2-5), [4.2.3's middleware boundaries](QA-4.2.3-fastapi-lifespan-and-middleware.md#topic-4-2-3), and [4.2.4's publication gap](QA-4.2.4-fastapi-background-tasks-vs-celery.md#topic-4-2-4).

## 4.2.6.1 Follow the wrapper that actually runs

Django middleware wraps request/response processing. A middleware factory receives get_response and returns a callable accepting a request. Initialization configures the wrapper; per-request data belongs in the request call rather than shared instance attributes.

Our outer wrapper, gate, and inner wrapper appear in that order in MIDDLEWARE. For an ordinary request they enter outer to inner, invoke the view, and unwind inner to outer:

```text
outer in -> gate in -> inner in -> view
outer out <- gate out <- inner out <- response
```

If the gate returns a response without calling its inner get_response, inner and view never run. That is short-circuiting. It is how a policy can reject a request early, but it also means later middleware cannot be assumed to annotate that rejection. For example, error/CORS/tracing placement affects which responses receive the intended metadata.

A view exception also has an important boundary. Django wraps handlers with exception-to-response conversion between middleware layers. In the tested synchronous chain, the view's RuntimeError becomes a 500 response and outer wrappers still unwind. Do not assume an ordinary try/except around get_response observes every original view exception. Middleware's process_exception hook has a specific view-exception role; a general logging/error policy must respect the actual conversion path.

The fixture traces synchronous middleware. Django can adapt sync and async middleware/view combinations, but those adaptations have execution-context and performance consequences. An async server does not automatically make every installed middleware asynchronous. Declare and test supported callable modes when implementing a dual-mode wrapper rather than returning a coroutine to synchronous code by accident.

## 4.2.6.2 Observe a save without mistaking it for a commit

A signal dispatcher invokes registered receiver functions when a sender emits an event. Django's post_save signal is emitted following the relevant model save operation. Its name does not promise that the outer database transaction has committed.

Our receiver records the document ID immediately, then registers a separate action with transaction.on_commit. During an atomic block, the signal has already fired while the callback remains pending. If the transaction rolls back, the callback is discarded. If the outer transaction commits successfully, the callback runs afterward.

```text
atomic begins -> INSERT -> post_save -> callback registered
                           |
                     signal already observed

ROLLBACK -> row absent; callback discarded
COMMIT   -> row retained; callback eligible to run
```

The Python list recording received signals is not rolled back with the database. A model instance can likewise retain assigned attributes after a transaction fails. Recover by inspecting/reloading authoritative database state where appropriate; do not infer that every in-memory observation vanished because SQL rolled back.

The callback captures the current identity explicitly:

```python
transaction.on_commit(lambda pk=instance.pk: published.append(pk))
```

The default argument binds this invocation's ID when the function is created, avoiding a later closure accidentally reading a changed loop variable or mutable instance state. The append simulates publication for this test; no external message is sent. Outside an active transaction, on_commit normally runs immediately under autocommit, so the same receiver can produce different timing depending on its caller's transaction boundary.

Callbacks run after commit and cannot roll back that completed transaction if they fail. They also do not survive a process dying after commit before execution. Use [4.2.4's transactional-outbox reasoning](QA-4.2.4-fastapi-background-tasks-vs-celery.md#topic-4-2-4) when publication is a recoverable obligation. An on-commit callback solves premature publication, not the entire durable-delivery problem.

## 4.2.6.3 Find the write paths the signal never sees

A regular save is not the only way to change rows. QuerySet.update performs a database-level update without calling each model's save and without sending model pre_save/post_save signals. bulk_create likewise bypasses individual save calls and their save signals. Raw SQL is another path outside this observer's assumptions.

The fixture first uses ordinary Document creation and observes its receiver. It then inserts two documents through bulk_create and marks all documents processed through update. The database contains three processed documents, while the receiver count has not increased for those bulk paths. A business invariant implemented only as a post_save side effect would therefore depend on which writing API a caller happened to choose.

Signals are useful for decoupled integration with framework events. They are a poor substitute for an explicit service operation when all required steps, ordering, transaction scope, and failure semantics belong to one business command. Prefer visible calls and database constraints for mandatory relationships, and make remaining observers' scope clear.

Registration is another lifetime concern. A signal module must be imported for its receivers to connect; a real app commonly does that through AppConfig.ready. Avoid querying the database during application registration, and do not assume ready runs globally once across all processes/tests. dispatch_uid supplies a stable identity that can prevent accidental duplicate registration for a sender. The dispatcher uses weak receiver references by default; our fixture retains its receiver explicitly with weak=False and disconnects it afterward.

Receivers should accept the signal's documented arguments and future extra keyword arguments. The raw flag identifies fixture-loading saves where assumptions about a fully consistent related database may not hold. Our receiver skips that path. Do not turn an observer into an invisible recursive save loop by unconditionally saving the same instance from its own post_save handler.

## 4.2.6.4 Execute the request and transaction traces

Save `django_hooks_lab.py` beside django_fixture.py and the lesson_app package from [4.2.5](QA-4.2.5-django-drf-orm-and-serializers.md#topic-4-2-5). Those are its exact local dependencies. Install `Django==5.2.9 djangorestframework==3.16.1` and run `python django_hooks_lab.py` in a fresh interpreter. The executed environment was CPython 3.13.11 with SQLite 3.45.1; the request chain is driven by Django's in-process Client, not a network server.

The script installs three synchronous wrappers on its small URL configuration. Client disables exception reraising so we can inspect the converted 500. The signal tests share the same disposable database fixture but use explicit atomic blocks. Connecting the same receiver twice with one dispatch_uid must still produce one observation per ordinary save.

```python file=django_hooks_lab.py
from django_fixture import database
from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_save
from django.http import HttpResponse
from django.test import Client
from django.urls import path
from lesson_app.models import Tenant,Document

events,received,published = [],[],[]


class Outer:
    label = 'outer'
    def __init__(self,get_response):
        self.get_response = get_response
    def __call__(self,request):
        events.append(self.label+':in')
        try:
            return self.get_response(request)
        finally:
            events.append(self.label+':out')


class Gate(Outer):
    label = 'gate'
    def __call__(self,request):
        if request.path=='/blocked':
            events.extend(['gate:in','gate:out'])
            return HttpResponse('blocked',status=403)
        return super().__call__(request)


class Inner(Outer):
    label = 'inner'


def view(request):
    events.append('view')
    if request.path=='/error':
        raise RuntimeError('fixture failure')
    return HttpResponse('ok')


urlpatterns = [path('ok',view),path('blocked',view),path('error',view)]
settings.ROOT_URLCONF = __name__
settings.ALLOWED_HOSTS = ['testserver']
settings.MIDDLEWARE = [__name__+'.Outer',__name__+'.Gate',__name__+'.Inner']


def saved(sender,instance,created,raw,**kwargs):
    if raw:
        return
    received.append(instance.pk)
    transaction.on_commit(lambda pk=instance.pk:published.append(pk))


if __name__ == '__main__':
    with database():
        client = Client(raise_request_exception=False)
        assert client.get('/ok').status_code==200
        assert events==['outer:in','gate:in','inner:in','view','inner:out','gate:out','outer:out']
        events.clear()
        assert client.get('/blocked').status_code==403
        assert events==['outer:in','gate:in','gate:out','outer:out']
        events.clear()
        assert client.get('/error').status_code==500
        assert events==['outer:in','gate:in','inner:in','view','inner:out','gate:out','outer:out']
        tenant = Tenant.objects.create(name='acme')
        for _ in range(2):
            post_save.connect(saved,sender=Document,dispatch_uid='lesson.saved',weak=False)
        try:
            try:
                with transaction.atomic():
                    Document.objects.create(tenant=tenant,title='Rolled back')
                    assert len(received)==1 and published==[]
                    raise RuntimeError('rollback')
            except RuntimeError:
                pass
            assert not Document.objects.filter(title='Rolled back').exists()
            assert len(received)==1 and published==[]
            with transaction.atomic():
                committed = Document.objects.create(tenant=tenant,title='Committed')
                assert published==[]
            assert published==[committed.pk] and len(received)==2
            Document.objects.bulk_create([Document(tenant=tenant,title='Bulk 1'),Document(tenant=tenant,title='Bulk 2')])
            Document.objects.filter(tenant=tenant).update(processed=True)
            assert len(received)==2 and Document.objects.filter(processed=True).count()==3
        finally:
            post_save.disconnect(sender=Document,dispatch_uid='lesson.saved')
        print('middleware order/short circuit/error response; post_save before commit; rollback drops callback; bulk paths bypass signal; registration deduplicated')
```

The executed checks matched the normal entry/unwind order, skipped inner/view on a blocked request, and observed a 500 with ordinary unwinding after the view error. A rolled-back create fired post_save but produced no row or on-commit publication. A committed create produced one deferred publication. Bulk insertion/update changed rows without new post_save observations. No broker, email service, async middleware chain, or process crash was exercised.

## 4.2.6.5 Try a stronger-sounding observer

An engineer renames a receiver publish_after_save and assumes that makes it safe to send an external notification. What property is still missing? **Explanation:** its name does not change the event. It still runs after a save, potentially before outer commit. Deferring to on_commit avoids publishing a rolled-back write, while a durable outbox addresses recovery after commit.

For an independent variation, require an audit record for every transition to processed=True. **Solution reasoning:** decide which writer paths are authorized, then place the mandatory database audit change in an explicit transaction with the state transition, backed by suitable constraints or a database-level mechanism if all writers must be covered. Test ordinary save, bulk update, rollback, and repeated requests. A post_save-only test would miss the bulk writer entirely, and a second receiver would not change that coverage.

An observer can only promise what its triggering event establishes. Trace that event through the transaction and every writing path before making it responsible for a business guarantee.

## Sources

- [Django 5.2: Middleware](https://docs.djangoproject.com/en/5.2/topics/http/middleware/) — wrapping order, short-circuiting, exception conversion, hooks, and sync/async adaptation.
- [Django 5.2: Signals](https://docs.djangoproject.com/en/5.2/topics/signals/) and [Signal reference](https://docs.djangoproject.com/en/5.2/ref/signals/) — registration, dispatch identities, weak references, post_save arguments, and raw saves.
- [Django 5.2: Database transactions](https://docs.djangoproject.com/en/5.2/topics/db/transactions/) — on_commit ordering, rollback behavior, autocommit, and callback failure boundaries.
- [Django 5.2: QuerySet API](https://docs.djangoproject.com/en/5.2/ref/models/querysets/) — update and bulk_create bypasses of per-instance saves and save signals.

Verified on: 2026-12-13
