import json

history = [(1, 'accepted'), (2, 'extracting'), (3, 'ready')]

def replay(last_id):
    if not isinstance(last_id, int) or not 0 <= last_id <= history[-1][0]:
        raise ValueError('unknown cursor: request a fresh snapshot')
    return [(number, state) for number, state in history if number > last_id]

def frame(number, state):
    # JSON escapes newlines inside the value; event framing stays intact.
    return f'id: {number}\ndata: {json.dumps(state)}\n\n'.encode('utf-8')

seen = set()
rendered = []
def receive(events):
    for number, state in events:
        if number not in seen:
            seen.add(number)
            rendered.append(state)

receive(replay(0)[:2])
receive(replay(1))  # reconnect from an older retained cursor
assert rendered == ['accepted', 'extracting', 'ready']
assert frame(3, 'ready') == b'id: 3\ndata: "ready"\n\n'
assert frame(4, 'a\nb').count(b'\n') == 3
try:
    replay(99)
except ValueError:
    pass
else:
    raise AssertionError('unknown cursor accepted')
print('cursor replay, duplicate suppression, and SSE framing passed')
