log = []
primary = {('Acme', 7): 1}
replica = primary.copy()
applied = 0

def commit(key, value):
    primary[key] = value
    log.append((key, value))
    return len(log)

def replay_through(position):
    global applied
    if not applied <= position <= len(log):
        raise ValueError('position outside retained history')
    for key, value in log[applied:position]:
        replica[key] = value
    applied = position

receipt = commit(('Acme', 7), 2)
assert primary['Acme', 7] == 2 and replica['Acme', 7] == 1
assert applied < receipt
replay_through(receipt)
assert applied >= receipt and replica['Acme', 7] == 2
commit(('Acme', 7), None)  # deletion not yet replayed
assert replica['Acme', 7] == 2  # unsafe source of current eligibility
print('lagging read, replay barrier, and stale deletion trace passed')
