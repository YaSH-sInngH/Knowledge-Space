"""Election choice and resource activation are deliberately separate boundaries."""
class Authority:
    def __init__(self):
        self.epoch, self.owner = 0, None

    def elect(self, owner):
        self.epoch += 1
        self.owner = owner
        return self.epoch

    def current(self, epoch, owner):
        return (epoch, owner) == (self.epoch, self.owner)


class Resource:
    def __init__(self):
        self.epoch, self.owner, self.value = 0, None, "initial"

    def activate(self, epoch, owner):
        if epoch <= self.epoch:
            raise ValueError("activation must advance authority")
        self.epoch, self.owner = epoch, owner

    def write(self, epoch, owner, value):
        if (epoch, owner) != (self.epoch, self.owner):
            return False
        self.value = value
        return True


if __name__ == "__main__":
    authority, resource = Authority(), Resource()
    old = authority.elect("A")
    resource.activate(old, "A")
    checked_before_pause = authority.current(old, "A")
    new = authority.elect("B")
    assert checked_before_pause and not authority.current(old, "A")
    assert resource.write(old, "A", "before resource activation")
    resource.activate(new, "B")
    assert not resource.write(old, "A", "stale")
    assert resource.write(new, "B", "current")
    unsafe_value = "current"
    if checked_before_pause:
        unsafe_value = "stale"
    assert unsafe_value == "stale" and resource.value == "current"
    assert not resource.write(new, "A", "wrong owner")
    try:
        resource.activate(old, "A")
    except ValueError:
        pass
    else:
        raise AssertionError("old activation accepted")
    print("election alone leaves old resource authority; activation closes that boundary")
    print("check-then-write is stale; resource-conditioned write rejects old epoch")
