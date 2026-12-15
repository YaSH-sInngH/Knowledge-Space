"""Deterministic retrieval-security/quotation fixture; no language model call."""
class Assistant:
    def __init__(self):
        self.members = {('alice','Acme')}
        self.current = {('Acme',7): 2, ('Beta',7): 1}
        self.sources = {('Acme',7,1): ('ready','Retain uploads for 90 days.'),
                        ('Acme',7,2): ('ready','Retain uploads for 30 days.'),
                        ('Beta',7,1): ('ready','Beta confidential payroll policy.')}
        self.model_inputs = []

    def eligible(self, user, tenant, identity):
        source_tenant, document, revision = identity
        return ((user,tenant) in self.members and source_tenant == tenant
                and self.current.get((tenant,document)) == revision
                and self.sources.get(identity,('absent',))[0] == 'ready')

    def answer(self, user, tenant, question, candidates):
        if (user,tenant) not in self.members:
            raise PermissionError('current tenant access required')
        context = [(identity,self.sources[identity][1]) for identity in candidates
                   if self.eligible(user,tenant,identity)]
        if not context:
            return {'answer': None, 'citations': [], 'status': 'insufficient_evidence'}
        self.model_inputs.append(context)
        # Fake generator supports only whole-passage quotation in this fixture.
        identity, passage = context[0]
        result = {'answer': passage, 'citations': [identity], 'status': 'quoted'}
        self.validate_quote(result,context)
        return result

    @staticmethod
    def validate_quote(result, context):
        allowed = dict(context)
        if not result['citations'] or any(identity not in allowed for identity in result['citations']):
            raise ValueError('citation outside supplied context')
        if not any(result['answer'] == allowed[identity] for identity in result['citations']):
            raise ValueError('fixture permits exact passage quotation only')


def main():
    assistant = Assistant()
    candidates = [('Beta',7,1),('Acme',7,1),('Acme',7,2)]
    result = assistant.answer('alice','Acme','How long are uploads retained?',candidates)
    assert result['answer'] == 'Retain uploads for 30 days.'
    assert assistant.model_inputs == [[(('Acme',7,2),'Retain uploads for 30 days.')]]
    assert assistant.answer('alice','Acme','unsupported',[])['status'] == 'insufficient_evidence'
    try:
        assistant.validate_quote({'answer':'Invented answer','citations':[('Acme',7,2)]},
                                 assistant.model_inputs[0])
    except ValueError:
        pass
    else:
        raise AssertionError('unsupported quote accepted')
    assistant.members.clear()
    try:
        assistant.answer('alice','Acme','retry',candidates)
    except PermissionError:
        pass
    else:
        raise AssertionError('revoked user answered')
    print('pre-model tenant/revision gate, explicit abstention, quote validation, revocation passed')


if __name__ == '__main__':
    main()
