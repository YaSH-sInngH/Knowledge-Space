"""Durable approval/action identity fixture; synthetic provider, no model calls."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(local, external):
    with closing(sqlite3.connect(local)) as db:
        db.executescript('''CREATE TABLE workflow(id INTEGER PRIMARY KEY,version INTEGER,remaining INTEGER,
          plan TEXT,approved INTEGER,state TEXT,effect_key TEXT);
          INSERT INTO workflow VALUES (1,0,2,NULL,0,'planning',NULL);''')
    with closing(sqlite3.connect(external)) as db:
        db.execute('CREATE TABLE effects(key TEXT PRIMARY KEY,plan TEXT,result TEXT)');db.commit()


def propose(local, tool, arguments):
    if tool != 'reserve_import' or set(arguments) != {'document','units'}:
        raise ValueError('tool/argument allowlist refusal')
    if arguments['document'] != 7 or type(arguments['units']) is not int or not 1 <= arguments['units'] <= 5:
        raise ValueError('trusted Acme scope or cost policy refusal')
    plan = json.dumps({'tool':tool,'arguments':arguments},sort_keys=True,separators=(',',':'))
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            version,remaining,state = db.execute('SELECT version,remaining,state FROM workflow').fetchone()
            if state not in {'planning','awaiting_approval'} or remaining <= 0:
                raise ValueError('workflow state or planning budget refusal')
            db.execute("UPDATE workflow SET version=?,remaining=remaining-1,plan=?,approved=0,"
                       "state='awaiting_approval' WHERE id=1",(version+1,plan))
            return version+1


def approve(local, expected_version):
    # Caller is an already authenticated, authorized human reviewer in this fixture.
    with closing(sqlite3.connect(local)) as db:
        with db:
            return db.execute("UPDATE workflow SET approved=1 WHERE id=1 AND version=? "
                              "AND state='awaiting_approval'",(expected_version,)).rowcount == 1


def execute(local, external, lose_result=False):
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            version,plan,approved,state,key = db.execute(
                'SELECT version,plan,approved,state,effect_key FROM workflow').fetchone()
            if state == 'completed':
                return 'completed'
            if state == 'awaiting_approval' and approved:
                key = f'Acme:w1:step1:v{version}'
                db.execute("UPDATE workflow SET state='dispatching',effect_key=? WHERE id=1",(key,))
            elif state != 'dispatching':
                raise PermissionError('current plan approval required')
    with closing(sqlite3.connect(external)) as provider:
        with provider:
            provider.execute('INSERT INTO effects VALUES (?,?,?) ON CONFLICT DO NOTHING',(key,plan,'reserved'))
            if provider.execute('SELECT plan FROM effects WHERE key=?',(key,)).fetchone() != (plan,):
                raise ValueError('external identity conflict')
    if lose_result:
        raise RuntimeError('external accepted; local completion unknown')
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute("UPDATE workflow SET state='completed' WHERE id=1 AND version=? AND effect_key=?",
                       (version,key))
    return 'completed'


def main():
    with TemporaryDirectory() as directory:
        local,external = [Path(directory)/name for name in ('workflow.db','provider.db')]
        setup(local,external)
        first = propose(local,'reserve_import',{'document':7,'units':2})
        assert not approve(local,first-1) and approve(local,first)
        second = propose(local,'reserve_import',{'document':7,'units':3})
        try:
            execute(local,external)
        except PermissionError:
            pass
        else:
            raise AssertionError('old approval authorized changed arguments')
        assert approve(local,second)
        try:
            execute(local,external,lose_result=True)
        except RuntimeError:
            pass
        assert execute(local,external) == 'completed'
        assert execute(local,external) == 'completed'
        with closing(sqlite3.connect(external)) as db:
            assert db.execute('SELECT count(*) FROM effects').fetchone() == (1,)
        try:
            propose(local,'delete_tenant',{'tenant':'Beta'})
        except ValueError:
            pass
        else:
            raise AssertionError('unapproved tool accepted')
    print('version-bound approval, frozen dispatch, stable external identity, resume, tool refusal passed')


if __name__ == '__main__':
    main()
