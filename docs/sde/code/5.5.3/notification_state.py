"""Serialized state model; deliberately sends no email or SMS."""
class Notifications:
    def __init__(self):
        self.jobs, self.events, self.consent = {}, {}, {('Acme', 'alice'): True}

    def accept(self, tenant, key, recipient, template):
        identity = (tenant, key)
        meaning = (recipient, template)
        if identity in self.jobs:
            if self.jobs[identity]['meaning'] != meaning:
                raise ValueError('request identity conflict')
            return identity
        self.jobs[identity] = {'meaning': meaning, 'state': 'pending', 'provider': None}
        return identity

    def dispatch(self, identity, lose_reply=False):
        job = self.jobs[identity]
        if job['state'] != 'pending':
            return job['state']
        recipient, _ = job['meaning']
        if not self.consent.get((identity[0], recipient), False):
            job['state'] = 'suppressed'
            return 'suppressed'
        # Synthetic external acceptance may precede a lost response.
        if lose_reply:
            job['state'] = 'unknown'
        else:
            job['provider'], job['state'] = 'provider-7', 'accepted'
        return job['state']

    def reconcile(self, identity, provider_id):
        job = self.jobs[identity]
        if job['state'] != 'unknown':
            raise ValueError('not awaiting reconciliation')
        job['provider'], job['state'] = provider_id, 'accepted'

    def event(self, identity, provider_id, event_id, state):
        job = self.jobs[identity]
        if provider_id != job['provider'] or state not in {'accepted', 'delivered', 'failed'}:
            raise ValueError('unmatched verified provider event')
        event_key = (provider_id, event_id)
        meaning = (identity,state)
        if event_key in self.events:
            if self.events[event_key] != meaning:
                raise ValueError('provider event identity conflict')
            return
        if job['state'] in {'delivered', 'failed'} and state != job['state']:
            if state == 'accepted':
                self.events[event_key] = meaning
                return
            raise ValueError('conflicting terminal facts require reconciliation')
        self.events[event_key] = meaning
        job['state'] = state


def main():
    service = Notifications()
    job = service.accept('Acme', 'import-ready:7', 'alice', 'ready-v2')
    assert service.accept('Acme', 'import-ready:7', 'alice', 'ready-v2') == job
    assert service.dispatch(job, lose_reply=True) == 'unknown'
    assert service.dispatch(job) == 'unknown'  # no blind resend
    service.reconcile(job, 'provider-7')
    service.event(job, 'provider-7', 'e1', 'delivered')
    service.event(job, 'provider-7', 'e1', 'delivered')
    service.event(job, 'provider-7', 'e2', 'accepted')
    assert service.jobs[job]['state'] == 'delivered'
    try:
        service.event(job,'provider-7','e1','failed')
    except ValueError:
        pass
    else:
        raise AssertionError('conflicting event identity was silently ignored')
    other = service.accept('Acme', 'import-ready:8', 'alice', 'ready-v2')
    service.consent['Acme', 'alice'] = False
    assert service.dispatch(other) == 'suppressed'
    print('intent replay, ambiguous send, reconciliation, late event, consent recheck passed')


if __name__ == '__main__':
    main()
