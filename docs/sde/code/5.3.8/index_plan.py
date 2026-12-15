import sqlite3

with sqlite3.connect(':memory:') as db:
    db.execute('CREATE TABLE revisions (tenant TEXT, document INTEGER, revision INTEGER, body TEXT)')
    rows = [(f'tenant-{t}', d, r, f'body-{r}')
            for t in range(20) for d in range(50) for r in range(1, 6)]
    db.executemany('INSERT INTO revisions VALUES (?, ?, ?, ?)', rows)
    sql = ('SELECT revision, body FROM revisions WHERE tenant=? AND document=? '
           'ORDER BY revision DESC LIMIT 1')
    args = ('tenant-3', 7)
    before = db.execute('EXPLAIN QUERY PLAN ' + sql, args).fetchall()
    expected = db.execute(sql, args).fetchall()
    db.execute('CREATE INDEX revision_lookup ON revisions (tenant, document, revision DESC)')
    db.execute('ANALYZE')
    after = db.execute('EXPLAIN QUERY PLAN ' + sql, args).fetchall()
    assert db.execute(sql, args).fetchall() == expected == [(5, 'body-5')]
    assert any('revision_lookup' in row[3] for row in after)
    print('SQLite', sqlite3.sqlite_version)
    print('before:', [row[3] for row in before])
    print('after:', [row[3] for row in after])
print('same result; selected index appears in observed plan')
