"""Serialized ownership model, not a live distributed migration."""

class Migration:
    def __init__(self):
        self.owner = {'Acme': ('legacy', 0), 'Beta': ('legacy', 0)}
        self.stores = {'legacy': {('Acme', 7): 1, ('Beta', 7): 1}, 'new': {}}
        self.pending = []
        self.unmigrated_writers = {'nightly_sql_job'}
        self.phase = 'shadow'

    def backfill(self):
        self.stores['new'].update({key: value for key, value in self.stores['legacy'].items()
                                  if key[0] == 'Acme'})

    def write(self, tenant, document, revision, owner, generation):
        if self.owner[tenant] != (owner, generation):
            raise RuntimeError('obsolete ownership')
        self.stores[owner][tenant, document] = revision
        if tenant == 'Acme' and owner == 'legacy':
            # This append models a transactional outbox with the write.
            self.pending.append(((tenant, document), revision))

    def replicate(self):
        for key, revision in self.pending:
            self.stores['new'][key] = revision
        self.pending.clear()

    def cutover(self):
        if self.phase != 'shadow':
            raise RuntimeError('invalid migration phase')
        if self.unmigrated_writers:
            raise RuntimeError('shared-data writers still bypass ownership')
        if self.pending:
            raise RuntimeError('destination is behind')
        source = {k: v for k, v in self.stores['legacy'].items() if k[0] == 'Acme'}
        if self.stores['new'] != source:
            raise RuntimeError('projection differs')
        # One serialized model transition, not a two-system atomic commit.
        self.owner['Acme'] = ('new', 1)
        self.phase = 'cutover'

    def read(self, tenant, document):
        owner, _ = self.owner[tenant]
        return self.stores[owner][tenant, document]


def main():
    migration = Migration()
    migration.backfill()
    migration.write('Acme', 7, 2, 'legacy', 0)
    for remove_dependency in (False, True):
        if remove_dependency:
            migration.unmigrated_writers.clear()  # after the modeled dependency audit
        try:
            migration.cutover()
        except RuntimeError:
            pass
        else:
            raise AssertionError('unsafe early cutover')
    migration.replicate()
    migration.cutover()
    assert migration.read('Acme', 7) == 2
    assert migration.read('Beta', 7) == 1
    try:
        migration.write('Acme', 7, 99, 'legacy', 0)
    except RuntimeError:
        pass
    else:
        raise AssertionError('stale owner wrote after cutover')
    migration.write('Acme', 7, 3, 'new', 1)
    assert migration.read('Acme', 7) == 3
    assert migration.stores['legacy']['Acme', 7] == 2  # blind route rollback is stale
    print('dependency gate, catch-up, tenant cutover, obsolete writer, rollback divergence passed')


if __name__ == '__main__':
    main()
