"""Chronological hybrid fanout model; retained candidates are never authorization."""
class Feed:
    def __init__(self):
        self.posts, self.inboxes = {}, {}
        self.follows = {'alice': {'ann', 'ben', 'celebrity'}}
        self.blocked = set()
        self.pull_authors = {'celebrity'}

    def publish(self, post, author, time):
        meaning = (author,time)
        if post in self.posts:
            if self.posts[post] != meaning:
                raise ValueError('post identity conflict')
            return
        self.posts[post] = meaning
        if author not in self.pull_authors:
            for user, follows in self.follows.items():
                if author in follows:
                    self.inboxes.setdefault(user,set()).add(post)

    def page(self, user, limit, before=None):
        follows = self.follows.get(user,set())
        candidates = set(self.inboxes.get(user,set()))
        candidates.update(post for post,(author,_) in self.posts.items()
                          if author in follows and author in self.pull_authors)
        eligible = []
        for post in candidates:
            author, time = self.posts[post]
            order = (time,post)
            if author in follows and (user,author) not in self.blocked:
                if before is None or order < before:
                    eligible.append(order)
        return sorted(eligible, reverse=True)[:limit]


def main():
    feed = Feed()
    feed.publish('p1','ann',10)
    feed.publish('p2','ben',10)
    feed.publish('p3','celebrity',11)
    feed.publish('p2','ben',10)
    first = feed.page('alice',2)
    assert first == [(11,'p3'),(10,'p2')]
    feed.publish('p4','ann',12)
    assert feed.page('alice',2,before=first[-1]) == [(10,'p1')]
    feed.follows['alice'].remove('ann')
    assert 'p4' in feed.inboxes['alice']
    assert feed.page('alice',10) == [(11,'p3'),(10,'p2')]
    feed.blocked.add(('alice','ben'))
    assert feed.page('alice',10) == [(11,'p3')]
    print('fanout dedupe, pull author, tied timestamps, cursor, unfollow, and block passed')


if __name__ == '__main__':
    main()
