import sqlite3

class LeaseAuthority:
    # Serialized deterministic authority; not a network lock service.
    def __init__(self):
        self.current = None
        self.counter = 0
        self.last_ms = 0

    def acquire(self, owner, now_ms, ttl_ms):
        if type(now_ms) is not int or type(ttl_ms) is not int:
            raise ValueError('integer times required')
        if now_ms < self.last_ms or ttl_ms <= 0:
            raise ValueError('invalid time or duration')
        self.last_ms = now_ms
        if self.current is not None and now_ms < self.current[2]:
            return None
        self.counter += 1
        self.current = (owner, self.counter, now_ms + ttl_ms)
        return self.counter

    def release(self, owner, token):
        if self.current is None or self.current[:2] != (owner, token):
            return False
        self.current = None
        return True

with sqlite3.connect(':memory:') as db:
    db.execute('CREATE TABLE resource (id INTEGER PRIMARY KEY, fence INTEGER, value TEXT)')
    db.execute("INSERT INTO resource VALUES (7,0,'initial')")
    db.commit()
    def write(token, value):
        with db:
            changed = db.execute('UPDATE resource SET fence=?,value=? '
                                 'WHERE id=7 AND fence<=?',
                                 (token, value, token)).rowcount
        return changed == 1

    leases = LeaseAuthority()
    a = leases.acquire('worker-A', 0, 10)
    assert a == 1 and write(a, 'A before pause')
    assert leases.acquire('worker-B', 9, 10) is None
    b = leases.acquire('worker-B', 10, 10)
    assert b == 2 and write(b, 'B current result')
    assert not leases.release('worker-A', a)
    assert not write(a, 'A delayed result')
    assert db.execute('SELECT fence,value FROM resource').fetchone() == (2, 'B current result')
    assert leases.release('worker-B', b)
print('lease expiry, ownership-safe release, stale-write fencing passed')
