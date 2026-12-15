import sqlite3

with sqlite3.connect(':memory:') as db:
    db.executescript('''
    CREATE TABLE inbox (consumer TEXT, event TEXT, PRIMARY KEY(consumer,event));
    CREATE TABLE documents (tenant TEXT, document INTEGER, revision INTEGER,
                            PRIMARY KEY(tenant,document));
    INSERT INTO documents VALUES ('Acme',7,1);
    ''')
    def process(event, revision, fail=False):
        with db:
            inserted = db.execute('INSERT INTO inbox VALUES (?,?) ON CONFLICT DO NOTHING',
                                  ('ingestion', event)).rowcount
            if not inserted:
                return 'duplicate'
            db.execute('UPDATE documents SET revision=? '
                       'WHERE tenant=? AND document=? AND revision<?',
                       (revision, 'Acme', 7, revision))
            if fail:
                raise RuntimeError('failure before commit')
        return 'committed'

    try:
        process('e2', 2, fail=True)
    except RuntimeError:
        pass
    assert db.execute('SELECT revision FROM documents').fetchone() == (1,)
    assert db.execute('SELECT count(*) FROM inbox').fetchone() == (0,)
    assert process('e2', 2) == 'committed'
    # Simulate losing the acknowledgement after commit.
    assert process('e2', 2) == 'duplicate'
    assert process('e3', 3) == 'committed'
    assert process('late-e2', 2) == 'committed'
    assert db.execute('SELECT revision FROM documents').fetchone() == (3,)
print('rollback, committed redelivery, and older-revision guard passed')
