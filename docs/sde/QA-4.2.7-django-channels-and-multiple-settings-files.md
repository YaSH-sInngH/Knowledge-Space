<a id="topic-4-2-7"></a>
# 4.2.7 Django Channels and multiple settings files

Acme opens two browser tabs watching job 7. Both should receive progress, neither should join Beta's job, and reconnecting after a missed update must not silently invent an accurate history. The local prototype works in one process, then loses broadcasts when a second application process starts. At the same time, a deployment accidentally imports development settings.

These are two forms of hidden scope: where a live connection belongs and which configuration a process owns. This page covers [4.2.7](README.md#topic-4-2-7). Use [2.3.7's WebSocket/replay distinctions](QA-2.3.7-sse-websocket-polling-and-http.md#topic-2-3-7), [4.1.3's origin boundary](QA-4.1.3-headers-and-cors.md#topic-4-1-3), and [4.2.5's Django initialization](QA-4.2.5-django-drf-orm-and-serializers.md#topic-4-2-5).

## 4.2.7.1 Route a connection before handling its events

Django Channels extends an ASGI application with consumers and routing for long-lived protocols such as WebSocket. A consumer is the application object responsible for one connection's event handling. ASGI supplies a connection scope and receive/send events; a router selects the consumer from that scope. It does not pick a different consumer for each arbitrary message on an existing connection.

A full service can use ProtocolTypeRouter to direct HTTP scopes to Django's ordinary application and WebSocket scopes through origin validation, authentication, URL routing, and a consumer. Our runnable fixture deliberately implements only the WebSocket branch. Its consumer must not be mistaken for a complete HTTP application.

```text
WebSocket scope -> origin check -> trusted identity
               -> URL route -> one consumer instance
                                  |
                         channel-layer membership
```

`JobConsumer.as_asgi()` supplies the callable that creates/manages a consumer for the connection. URLRouter captures the integer job ID and places it in the route context. connect decides whether to accept; receive_json handles client messages; disconnect releases group membership. The fixture rejects inbound commands because it is a server-to-client progress channel, rather than allowing a received JSON object to update arbitrary job state.

WebSocket origin checking is not ordinary CORS response sharing. A browser can initiate a WebSocket from another site, potentially with applicable cookies, so use the connection's Origin policy as well as genuine authentication and job authorization. ALLOWED_HOSTS controls accepted service host names; an allowed editor origin is a different scheme/host/port decision. Neither field proves the user's identity.

## 4.2.7.2 Derive the group only after authorization

A channel identifies a receiving application instance; a group is a named set of channels to which the layer can deliver an event. Groups are useful for sending job progress to several currently connected tabs. They are not an authorization database or a durable event log.

The fixture injects a trusted test tenant into the communicator scope. Missing identity is refused, and an identity that does not own the requested job receives no connection. The custom close codes 4401, 4404, and 4400 are application-defined WebSocket codes, not HTTP statuses. A real service must populate scope through actual authentication, for example an appropriately configured AuthMiddlewareStack for supported Django session authentication. The test injection is not a safe identity mechanism for untrusted network clients.

Only after checking ownership do we derive `job.acme.7` from server-approved values and add this consumer's channel. Never accept an arbitrary client-supplied group name as permission to join it. Permissions can also change during a long-lived connection; define revalidation/revocation behavior rather than treating one initial check as perpetual authorization for all future actions.

The send side publishes a high-level event:

```python
await layer.group_send('job.acme.7', {
    'type': 'job.progress', 'sequence': 2, 'state': 'complete'
})
```

The type value selects the consumer handler, converting periods to underscores, so job.progress dispatches to job_progress. That method sends the agreed JSON fields over the WebSocket. The event's business meaning, tenant boundary, and sequence are application choices; Channels does not manufacture them from the socket.

## 4.2.7.3 Give cross-process delivery a real shared layer

The development settings select InMemoryChannelLayer. Its messages and group state belong to this process. Two consumer instances in the same test can exchange group events, but another process has a different in-memory layer. Adding application workers does not make those dictionaries shared.

Channels documents channels_redis as its official Django-maintained production layer. A production configuration can select that backend and a Redis address, but cross-process communication still needs a reachable, correctly operated service, capacity policy, and failure handling. Our production-settings check below neither instantiates that backend nor contacts Redis; it verifies the selected configuration and missing-value behavior only. Running it does not establish that a Redis deployment works.

Messages also need recovery semantics. The experiment sends sequence 2 to two live connections, disconnects both, and emits sequence 3 with nobody listening. A new connection receives only the fixture's deliberately fixed queued snapshot at sequence 1. This is an observable counterexample to durable replay, not the correct recovery algorithm for a real job service.

A production progress channel should reload authoritative current state or replay a retained history according to its contract. Define what a cursor means, how clients detect gaps, what happens after history expires, and how a snapshot is coordinated with subscribing so an update cannot disappear between those steps. The disconnect handler exercises the normal cleanup path; abrupt process loss needs the selected backend's expiry/failure behavior and is not tested by that handler. A successful group_send is not proof that every browser consumed and persisted an event.

Async consumers must also respect database ownership. Use supported async ORM operations or database_sync_to_async for synchronous database work rather than running blocking ORM calls directly on the event loop. Long-lived connections need appropriate connection cleanup and capacity management. Our ownership fixture uses a fixed dictionary so it does not claim to exercise async database sessions or authorization queries.

## 4.2.7.4 Select settings before Django initializes

Django settings are Python modules. DJANGO_SETTINGS_MODULE names the selected module before application initialization. A base module can hold shared choices, while development and production modules deliberately override environment-specific behavior. The import order matters: later assignments replace earlier names, and mutable settings are ordinary Python objects.

The development module uses an explicit fixture secret, debug mode, and an in-memory channel layer. The production example sets DEBUG=False and requires separate secret, hosts, editor origins, and Redis location inputs. Missing or empty required values raise ImproperlyConfigured instead of silently falling back to the development secret or broker. These are laboratory configuration boundaries, not a complete hardened deployment template.

Each process gets its settings snapshot at initialization. Changing DJANGO_SETTINGS_MODULE after settings have already loaded does not reconfigure all imported applications and clients. Tests therefore start fresh subprocesses to inspect production configuration rather than pretending an in-process environment assignment creates a separate Django installation.

Do not print secrets or include a real production settings dump in a lesson. The fixture passes only invented values to its subprocess and observes success/failure. A full deployment also needs appropriate HTTPS/proxy/session settings, databases, logging, and a secret-management/rotation policy. `DEBUG=False` is necessary for that production intent but does not supply all those properties.

## 4.2.7.5 Run two live consumers and the configuration checks

Use CPython 3.13.11, Django 5.2.9, Channels 4.3.2, and Daphne 4.2.1. Install `Django==5.2.9 channels==4.3.2 daphne==4.2.1` in a virtual environment. Daphne supplies a required testing import dependency here; the test does not launch its network server. Save the settings package and script below, then run `python channels_lab.py` from their directory.

An actual Redis-backed deployment additionally needs a compatible channels_redis package and a running Redis service. The shown test does not claim to install or execute that backend. Start from verified package/service versions when extending the fixture instead of treating the backend's string name as an integration test.

```python file=channel_settings/__init__.py
# Settings are selected explicitly for each process.
```
```python file=channel_settings/base.py
INSTALLED_APPS = ['channels']
ASGI_APPLICATION = 'channels_lab.application'
USE_TZ = True
```
```python file=channel_settings/development.py
from .base import *
SECRET_KEY = 'local-fixture-only'
DEBUG = True
ALLOWED_HOSTS = ['localhost','testserver']
CHANNEL_LAYERS = {'default':{'BACKEND':'channels.layers.InMemoryChannelLayer'}}
WS_ORIGINS = ['http://localhost']
```
```python file=channel_settings/production.py
import os
from django.core.exceptions import ImproperlyConfigured
from .base import *
DEBUG = False
try:
    SECRET_KEY = os.environ['SDE_LESSON_SECRET'].strip()
    REDIS_URL = os.environ['SDE_LESSON_REDIS_URL'].strip()
    ALLOWED_HOSTS = [v.strip() for v in os.environ['SDE_LESSON_HOSTS'].split(',')]
    WS_ORIGINS = [v.strip() for v in os.environ['SDE_LESSON_WS_ORIGINS'].split(',')]
except KeyError as error:
    raise ImproperlyConfigured('Required production configuration is missing') from error
if not SECRET_KEY or not REDIS_URL or not all(ALLOWED_HOSTS) or not all(WS_ORIGINS) or SECRET_KEY=='local-fixture-only':
    raise ImproperlyConfigured('Invalid production fixture configuration')
CHANNEL_LAYERS = {'default':{'BACKEND':'channels_redis.core.RedisChannelLayer','CONFIG':{'hosts':[REDIS_URL]}}}
```

WebsocketCommunicator drives the actual ASGI consumer handshake and messages in process. peer adds only the test identity; production identity must already have been established before the consumer trusts it. Rejected peers and accepted peers are all disconnected so the test checks cleanup rather than leaving connections alive at interpreter exit.

```python file=channels_lab.py
import asyncio
import os
from pathlib import Path
import subprocess
import sys

if __name__ == '__main__':
    os.environ['DJANGO_SETTINGS_MODULE'] = 'channel_settings.development'

import django
django.setup()
from django.conf import settings
from django.urls import path
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.layers import get_channel_layer
from channels.routing import URLRouter
from channels.security.websocket import OriginValidator
from channels.testing import WebsocketCommunicator

owners = {7:'acme',8:'beta'}


class JobConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        tenant = self.scope.get('tenant')
        job = self.scope['url_route']['kwargs']['job']
        if tenant is None:
            await self.close(code=4401)
            return
        if owners.get(job)!=tenant:
            await self.close(code=4404)
            return
        self.group = f'job.{tenant}.{job}'
        await self.channel_layer.group_add(self.group,self.channel_name)
        await self.accept()
        await self.send_json({'sequence':1,'state':'queued'})

    async def receive_json(self,content,**kwargs):
        await self.close(code=4400)  # This fixture is server-to-client only.

    async def job_progress(self,event):
        await self.send_json({'sequence':event['sequence'],'state':event['state']})

    async def disconnect(self,code):
        if hasattr(self,'group'):
            await self.channel_layer.group_discard(self.group,self.channel_name)


application = OriginValidator(URLRouter([path('ws/jobs/<int:job>/',JobConsumer.as_asgi())]),settings.WS_ORIGINS)


def peer(tenant,path='/ws/jobs/7/',origin='http://localhost'):
    connection = WebsocketCommunicator(application,path,headers=[(b'origin',origin.encode())])
    # Trusted test identity injection; production needs real authentication.
    if tenant is not None:
        connection.scope['tenant'] = tenant
    return connection


async def check():
    for connection in [peer(None),peer('beta'),peer('acme',origin='http://evil.invalid')]:
        accepted,_ = await connection.connect()
        assert not accepted
        await connection.disconnect()
    first,second = peer('acme'),peer('acme')
    for connection in (first,second):
        assert (await connection.connect())[0]
        assert await connection.receive_json_from()=={'sequence':1,'state':'queued'}
    layer = get_channel_layer()
    await layer.group_send('job.acme.7',{'type':'job.progress','sequence':2,'state':'complete'})
    for connection in (first,second):
        assert await connection.receive_json_from()=={'sequence':2,'state':'complete'}
        await connection.disconnect()
    await layer.group_send('job.acme.7',{'type':'job.progress','sequence':3,'state':'complete'})
    later = peer('acme')
    assert (await later.connect())[0]
    assert await later.receive_json_from()=={'sequence':1,'state':'queued'}
    await later.disconnect()
    assert not layer.groups


if __name__ == '__main__':
    asyncio.run(check())
    environment = dict(os.environ,DJANGO_SETTINGS_MODULE='channel_settings.production')
    for name in ('SDE_LESSON_SECRET','SDE_LESSON_REDIS_URL','SDE_LESSON_HOSTS','SDE_LESSON_WS_ORIGINS'):
        environment.pop(name,None)
    missing = subprocess.run([sys.executable,'-c','import django; django.setup()'],env=environment,cwd=Path(__file__).parent,capture_output=True,text=True,timeout=5)
    assert missing.returncode!=0 and 'Required production configuration' in missing.stderr
    environment.update(SDE_LESSON_SECRET='fixture-production-secret',SDE_LESSON_REDIS_URL='redis://127.0.0.1:6379/15',SDE_LESSON_HOSTS='api.example.test',SDE_LESSON_WS_ORIGINS='https://editor.example.test')
    configured = subprocess.run([sys.executable,'-c','import django; django.setup(); from django.conf import settings; assert not settings.DEBUG; assert settings.CHANNEL_LAYERS["default"]["BACKEND"]=="channels_redis.core.RedisChannelLayer"'],env=environment,cwd=Path(__file__).parent,capture_output=True,text=True,timeout=5)
    assert configured.returncode==0,configured.stderr
    environment['SDE_LESSON_REDIS_URL'] = ' '
    empty = subprocess.run([sys.executable,'-c','import django; django.setup()'],env=environment,cwd=Path(__file__).parent,capture_output=True,text=True,timeout=5)
    assert empty.returncode!=0 and 'Invalid production fixture configuration' in empty.stderr
    print('origin/identity/job isolation; two consumers; group cleanup; no replay; separate settings imports fail closed/configure Redis without contacting it')
```

The executed checks rejected missing identity, another tenant's job, and an unapproved origin. Two authorized consumers both received sequence 2, then group membership emptied after disconnect. A reconnect did not replay the missed sequence 3. Separate settings subprocesses failed when required configuration was absent and succeeded with the intended Redis backend name when fixture values were supplied, and rejected an empty Redis location. No Redis connection, real browser WebSocket, HTTP route, session login, or cross-process broadcast was tested.

## 4.2.7.6 Try scaling the local success

A service has two workers, each using InMemoryChannelLayer, and the producer runs in only one. Can both workers' clients receive its broadcast? **Explanation:** no cross-process layer exists. Each process owns a different membership/message store. Introduce a supported shared layer and test two actual processes; increasing the worker count cannot fix the missing communication boundary.

For an independent variation, repair reconnect recovery using a persisted job snapshot plus monotonic event sequence. **Solution reasoning:** authorize the job, establish subscription, obtain a state/sequence boundary under a protocol that accounts for concurrent updates, then deliver a snapshot and only newer retained events. Ignore duplicate sequences and resynchronize when a gap cannot be filled. Test an update during subscription, a reconnect after disconnect, and expired history. A fixed queued message on every connect would fail the first meaningful recovery assertion even though every socket handshake succeeded.

A live connection needs a current owner, while a reliable progress story needs memory beyond that connection. Configuration must make both scopes explicit before more processes multiply the ambiguity.

## Sources

- [Channels 4.3.2: Routing](https://channels.readthedocs.io/en/stable/topics/routing.html) — connection-scope routing and consumer application construction.
- [Channels 4.3.2: Channel layers](https://channels.readthedocs.io/en/stable/topics/channel_layers.html) — groups, event dispatch, in-memory process isolation, and the Redis-backed production layer.
- [Channels 4.3.2: Security](https://channels.readthedocs.io/en/stable/topics/security.html) and [Database access](https://channels.readthedocs.io/en/stable/topics/databases.html) — WebSocket origin protection, authentication boundaries, and async-consumer database handling.
- [Django 5.2: Settings](https://docs.djangoproject.com/en/5.2/topics/settings/) — settings-module selection, initialization, and environment-specific configuration.

Verified on: 2026-12-13
