"""Request-assignment model, not a TCP/HTTP proxy. Python 3.13."""

def simulate(policy, arrivals, healthy=('A','B')):
    if policy not in ('round_robin','least_outstanding') or not healthy:
        raise ValueError('choose a supported policy and a nonempty pool')
    running = {name:[] for name in healthy}
    cursor = 0
    rows = []
    previous = 0
    for now, duration in arrivals:
        if now < previous or duration <= 0:
            raise ValueError('ordered nonnegative arrivals and positive durations required')
        previous = now
        for name in running:
            running[name] = [end for end in running[name] if end > now]
        if policy == 'round_robin':
            chosen = healthy[cursor % len(healthy)]
            cursor += 1
        else:
            chosen = min(healthy,key=lambda name:len(running[name]))
        before = tuple(len(running[name]) for name in healthy)
        running[chosen].append(now+duration)
        rows.append((now,chosen,before,now+duration))
    return rows


def main():
    arrivals = [(0,10),(1,1),(2,1),(3,1)]
    rr = simulate('round_robin',arrivals)
    least = simulate('least_outstanding',arrivals)
    assert rr == [(0,'A',(0,0),10),(1,'B',(1,0),2),
                  (2,'A',(1,0),3),(3,'B',(1,0),4)]
    assert least == [(0,'A',(0,0),10),(1,'B',(1,0),2),
                     (2,'B',(1,0),3),(3,'B',(1,0),4)]
    assert [row[1] for row in simulate('round_robin',arrivals,('B',))] == ['B']*4
    assert [row[1] for row in simulate('least_outstanding',[(0,2)]*4)] == ['A','B','A','B']
    try:
        simulate('round_robin',arrivals,())
    except ValueError:
        pass
    else:
        raise AssertionError('accepted an empty healthy pool')
    print('round robin: A B A B')
    print('least outstanding: A B B B')
    print('assignment trace checks passed')


if __name__ == '__main__':
    main()
