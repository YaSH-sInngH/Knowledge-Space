<a id="topic-4-4-3"></a>
# 4.4.3 RabbitMQ acknowledgements, redelivery, and dead-letter queues (DLQ)

Acme's summary worker commits Guide's result, then loses its connection before telling the broker it finished. Another worker receives the same message. Deleting repeated deliveries would avoid duplicate work, but deleting an unfinished delivery would lose a legitimate obligation. The broker cannot inspect the application's database to distinguish those cases.

This page covers [4.4.3](README.md#topic-4-4-3). Use [4.4.1](QA-4.4.1-celery-tasks-retries-and-idempotency.md#topic-4-4-1) for business idempotency. RabbitMQ is a messaging broker. This lesson uses AMQP 0-9-1, the Advanced Message Queuing Protocol version used by the Python client here. A connection carries protocol traffic; channels are separately identified messaging sessions multiplexed over that connection.

## 4.4.3.1 Ask which handoff was confirmed

A producer publishes a message to an exchange, a routing component that selects queues through bindings and routing keys. A queue retains messages for consumers. Our normal publication uses the default exchange, which routes to a queue matching its routing key. Dead-letter routing later uses an explicitly declared direct exchange, which matches an exact binding key.

There are two different acknowledgements:

```text
producer -- publish --> broker -- deliver --> consumer
producer <-- confirm -- broker <-- ack ----- consumer
                                               |
                                      business database
```

A publisher confirm reports the broker's acceptance under the relevant queue/storage semantics. It does not mean a consumer finished processing. A consumer acknowledgement tells the broker that a delivery can be retired; it does not notify the producer that an application result exists. Neither automatically commits a remote database transaction.

The producer enables confirms with `confirm_delivery()`. It also publishes with `mandatory=True`, requesting return of a message that cannot be routed to a queue. In Pika's blocking adapter with confirms enabled, an unroutable publication is reported as UnroutableError. A positive broker response without a routing check is not enough to conclude the intended queue retained the message.

Durable queues and persistent messages address restart retention, while replication and queue type determine additional failure tolerance. The test declares durable classic queues and `delivery_mode=2` persistent messages. It does not restart the broker or establish storage durability. Do not read those declarations as proof that any failure is survivable.

## 4.4.3.2 Keep a delivery outstanding until its effect is safe

Automatic acknowledgement can retire work before application processing completes. With manual acknowledgement, the consumer receives a delivery tag and decides when to acknowledge. Our reference uses `basic_get(..., auto_ack=False)` to pull one message at a controlled point in the experiment.

The normal effect boundary is:

```python
effect(path, body)
channel.basic_ack(method.delivery_tag)
```

This partial fragment assumes a validated delivery and established channel. `effect` commits the local result first. If the worker dies before that commit, an unacknowledged delivery can be retried. If it dies after commit but before acknowledgement, the effect already exists and the repeated delivery must reuse or ignore it safely. Acknowledging before commit instead creates a loss window: the broker has retired the obligation while the database may still roll back.

The delivery tag belongs to the channel that delivered it. Do not reconnect and acknowledge an old tag on a new channel. That number is not a global message identifier. Bulk acknowledgements with `multiple=True` cover earlier outstanding tags too, so acknowledging a later-completed delivery can accidentally retire earlier unfinished work if the consumer processes concurrently without tracking completion order.

Closing a channel or losing a connection requeues its unacknowledged deliveries after the broker observes the loss. This does not imply immediate recovery after every kind of network partition. A redelivered flag signals a prior delivery; it does not prove whether the prior consumer completed the business effect. Applications must be safe under repeated delivery regardless of whether the flag seems useful as an optimization hint.

## 4.4.3.3 Reproduce both sides of the commit gap

The experiment publishes Acme's job 7. Consumer A receives it and closes its channel without acknowledgement. Consumer B receives it with `redelivered=True`, inserts `(acme,7)` into a SQLite effect table, commits, then closes its channel too. Consumer C receives it again, attempts the same insert, and acknowledges. The table still contains one row because `(tenant,job)` is unique and the insert treats a conflict as an existing effect.

This reference's effect is precisely that database row. It is not a model-provider call, email, or object upload. A unique key protects only the operation enforced by that database. The payload also comes from our trusted fixture producer; the example does not implement production message authentication, complete schema validation, job-state verification, or tenant authorization.

The channel closures are controlled real broker events, not a simulation of RabbitMQ redelivery. They exercise the same outstanding-delivery boundary relevant to a consumer disconnect, but they are not a forced process kill, broker failure, or partition experiment. Keep that distinction when interpreting the output.

## 4.4.3.4 Give a poison message somewhere to stop

A message containing malformed JSON will fail again if immediately requeued. Such a deterministically unprocessable message is often called a poison message. Requeueing it in a tight loop consumes capacity without increasing its chance of success.

A negative acknowledgement, `basic_nack`, can request requeue or removal from the source queue. With `requeue=False`, an appropriately configured source queue dead-letters the message: it republishes it to a dead-letter exchange, DLX. A queue bound there becomes our dead-letter queue, DLQ. The exchange and the destination queue are different objects.

```text
work queue -> malformed payload -> nack, no requeue
                                      |
                                      v
                              dead-letter exchange
                                      |
                                 failed queue
```

The decisive fragment is:

```python
except json.JSONDecodeError:
    channel.basic_nack(method.delivery_tag, requeue=False)
```

The full reference declares the DLX and binds `lesson.failed` under routing key `invalid`. RabbitMQ adds `x-death` metadata describing dead-letter history; the test checks reason `rejected`. Moving a message to a DLQ does not complete the user's job. Retain an application failure state, alert on meaningful failures, protect private payloads, and provide an authorized investigation/replay procedure.

Dead-lettering can also follow message expiry, queue length policies, or applicable quorum-queue delivery limits. These are not interchangeable with task retry counts. A redelivery Boolean is not a durable integer retry budget. Choose an explicit bounded retry policy, delayed retry mechanism, and terminal destination rather than cycling every failure immediately.

The reference uses queue-declaration arguments for a self-contained fixture. RabbitMQ recommends policies for changeable production DLX configuration, because hard-coded arguments generally require redeployment and can be difficult to change on existing queues. Verify permissions and actual bindings; a configured exchange name alone does not guarantee a reachable retained destination.

## 4.4.3.5 Examine the second publication inside dead-lettering

Dead-lettering is another publication and can fail. Default dead-letter forwarding does not generally provide lossless transfer when its target is unavailable; the source can remove the message without confirmed retention at the destination. Quorum queues support an explicitly configured at-least-once dead-letter strategy with different requirements and resource consequences. Our classic-queue fixture tests successful routing only, not that stronger strategy.

A replay tool should preserve the business operation identity while recording a new administrative replay attempt. Fix the cause or migrate a versioned payload first; indiscriminately replaying a poison queue just restarts the failure loop. If dead-lettered jobs carry sensitive document text, apply retention and access rules rather than treating the DLQ as an unrestricted debug dump.

Prefetch controls how many unacknowledged messages a pushed consumer may hold. Too much prefetch lets a slow worker reserve work other workers could execute, while too little can limit throughput. It bounds reserved deliveries, not execution time or provider cost. Our pull-based `basic_get` fixture does not test consumer prefetch; RabbitMQ does not apply that limit to basic.get in the same way as pushed consumption.

## 4.4.3.6 Run the real-broker checks

Save as `rabbit_delivery.py`, plus `rabbit_fixture.py` from the next section. Install `pika==1.3.2`; Docker needs the `rabbitmq:4.4-management` image. Run `python rabbit_delivery.py`. Executed with CPython 3.13.11, SQLite 3.45.1, and RabbitMQ 4.4.1. The image tag may move, so the program prints the actual version. Broker startup can take several seconds.

```python file=rabbit_delivery.py
from contextlib import closing
from pathlib import Path
import json
import logging
import sqlite3
import tempfile
import time

import pika
from rabbit_fixture import RabbitLab


logging.getLogger('pika').setLevel(logging.CRITICAL)


def receive(channel, queue):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        method, properties, body = channel.basic_get(queue, auto_ack=False)
        if method is not None:
            return method, properties, body
        time.sleep(0.02)
    raise AssertionError('expected delivery did not arrive')


def effect(path, body):
    value = json.loads(body)
    if set(value) != {'tenant', 'job'}:
        raise ValueError('invalid payload')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('INSERT INTO effects VALUES (?,?) ON CONFLICT DO NOTHING',
                       (value['tenant'], value['job']))


def main():
    with tempfile.TemporaryDirectory() as directory, RabbitLab() as lab:
        path = Path(directory) / 'effects.db'
        with closing(sqlite3.connect(path)) as db:
            db.execute('CREATE TABLE effects(tenant TEXT,job INTEGER,PRIMARY KEY(tenant,job))')
        pub = lab.db.channel()
        pub.exchange_declare('lesson.dead', exchange_type='direct', durable=True)
        pub.queue_declare('lesson.failed', durable=True, arguments={'x-queue-type': 'classic'})
        pub.queue_bind('lesson.failed', 'lesson.dead', routing_key='invalid')
        pub.queue_declare('lesson.work', durable=True, arguments={
            'x-queue-type': 'classic', 'x-dead-letter-exchange': 'lesson.dead',
            'x-dead-letter-routing-key': 'invalid'})
        pub.confirm_delivery()
        props = pika.BasicProperties(delivery_mode=2, message_id='acme-job-7',
                                     content_type='application/json')
        pub.basic_publish('', 'lesson.work', json.dumps({'tenant': 'acme', 'job': 7}),
                          properties=props, mandatory=True)
        first = lab.connect().channel()
        method, _, body = receive(first, 'lesson.work')
        assert not method.redelivered
        first.close()  # no acknowledgement: return delivery to the queue
        second = lab.connect().channel()
        method, _, body = receive(second, 'lesson.work')
        assert method.redelivered
        effect(path, body)
        second.close()  # effect committed, but acknowledgement never sent
        third = lab.connect().channel()
        method, _, body = receive(third, 'lesson.work')
        assert method.redelivered
        effect(path, body)
        third.basic_ack(method.delivery_tag)
        # An RPC on this channel provides an ordering barrier after the ack.
        assert third.queue_declare('lesson.work', passive=True).method.message_count == 0
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT * FROM effects').fetchall() == [('acme', 7)]
        pub.basic_publish('', 'lesson.work', '{bad-json', properties=props, mandatory=True)
        method, _, body = receive(third, 'lesson.work')
        try:
            json.loads(body)
        except json.JSONDecodeError:
            third.basic_nack(method.delivery_tag, requeue=False)
        else:
            raise AssertionError('expected malformed payload')
        dead, properties, body = receive(third, 'lesson.failed')
        assert body == b'{bad-json'
        assert properties.headers['x-death'][0]['reason'] == 'rejected'
        third.basic_ack(dead.delivery_tag)
        try:
            pub.basic_publish('', 'lesson.missing', '{}', mandatory=True)
        except pika.exceptions.UnroutableError:
            pass
        else:
            raise AssertionError('unroutable publication not reported')
        print('RabbitMQ', lab.db._impl.server_properties['version'])
    print('confirmed routing; unacked and post-commit redelivery; one effect; rejected message in DLQ passed')


if __name__ == '__main__':
    main()
```

Executed output reported RabbitMQ 4.4.1 followed by `confirmed routing; unacked and post-commit redelivery; one effect; rejected message in DLQ passed`. An additional passive queue declaration creates a protocol round trip after acknowledgement before checking queue depth; the test does not assume a local method return alone proves the peer has already processed every frame.

## 4.4.3.7 Contain the disposable broker

The helper creates one uniquely named container and a random fixture credential. Only its AMQP port is published, on a random loopback port; the management port is not published. Messaging is unencrypted on this trusted local test path. Production broker authentication, authorization, protected transport, persistent volumes, and replicated queue topology are separate deployment work.

```python file=rabbit_fixture.py
import secrets
import subprocess
import time

import pika


class RabbitLab:
    def __enter__(self):
        self.name = 'sde-rabbit-' + secrets.token_hex(5)
        self.password = secrets.token_urlsafe(24)
        self.connections = []
        try:
            self.docker('run', '--rm', '-d', '--name', self.name,
                        '--label', 'textbook.lesson=4.4',
                        '-p', '127.0.0.1::5672',
                        '-e', 'RABBITMQ_DEFAULT_USER=lesson',
                        '-e', 'RABBITMQ_DEFAULT_PASS=' + self.password,
                        '-e', 'RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS=+S 2:2',
                        'rabbitmq:4.4-management')
            self.port = int(self.docker('port', self.name, '5672/tcp').rsplit(':', 1)[1])
            deadline = time.monotonic() + 60
            while True:
                try:
                    self.db = self.connect()
                    return self
                except pika.exceptions.AMQPError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.2)
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def connect(self):
        params = pika.ConnectionParameters(
            host='127.0.0.1', port=self.port,
            credentials=pika.PlainCredentials('lesson', self.password),
            socket_timeout=2, stack_timeout=5, blocked_connection_timeout=5,
            heartbeat=10, connection_attempts=1)
        connection = pika.BlockingConnection(params)
        self.connections.append(connection)
        return connection

    def docker(self, *args):
        result = subprocess.run(['docker', *args], capture_output=True,
                                text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr[-2000:])
        return result.stdout.strip()

    def __exit__(self, *unused):
        try:
            for connection in self.connections:
                if connection.is_open:
                    connection.close()
        finally:
            self.docker('rm', '-f', self.name)
```

The helper tracks and closes its connections, then removes only this container. The fixture's private client attribute is used solely to print the observed server version, not to implement delivery policy. These checks leave broker restart, disk loss, quorum failover, unavailable DLX targets, and production recovery timing unverified.

## 4.4.3.8 Try acknowledging the wrong thing

**Exercise:** A worker handles delivery tags 10 and 11 concurrently. Eleven finishes first, and the worker sends `basic_ack(11, multiple=True)`. Why can job 10 disappear even if its database transaction later rolls back?

**Explanation:** The acknowledgement covers outstanding tags up to and including 11 on that channel. The broker is allowed to retire 10 although its effect is unfinished. Acknowledge only the completed delivery, or maintain a correctly ordered completion frontier before cumulative acknowledgement. The broker cannot infer application transaction state.

**Implementation variation:** Break the DLQ binding and submit a poison message, then test the actual configured failure behavior. Compare the fixture's classic forwarding with a deliberately configured quorum at-least-once strategy on a replicated test cluster. State where the message remains, which alarm fires, and how recovery avoids duplicate business effects. Do not report a single-node successful DLQ transfer as evidence for that cluster failure case.

Acknowledgements record handoffs, not universal completion. Reliable processing follows each handoff to the next durable boundary and makes the unavoidable interval between boundaries safe to repeat.

## Sources

- [RabbitMQ 4.4: Consumer Acknowledgements and Publisher Confirms](https://www.rabbitmq.com/docs/confirms) — independent handoffs, channel-scoped tags, requeueing, acknowledgement timing, and basic.get/prefetch qualifications.
- [RabbitMQ 4.4: Dead Letter Exchanges](https://www.rabbitmq.com/docs/dlx) — causes, routing, policies, x-death, transfer failure, and quorum at-least-once dead-lettering.
- [RabbitMQ 4.4: Reliability Guide](https://www.rabbitmq.com/docs/reliability) — publisher/consumer responsibility, persistence, repeated delivery, and failure boundaries.
- [Pika 1.3.2 blocking adapter source](https://raw.githubusercontent.com/pika/pika/1.3.2/pika/adapters/blocking_connection.py) — exact client version's confirm_delivery, mandatory-publication errors, basic_get, and acknowledgement methods exercised here.

Verified on: 2026-12-13
