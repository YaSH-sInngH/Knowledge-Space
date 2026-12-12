import copy

backends = ["a.example", "b.example", "c.example"]

def drop_b(cfg):
    cfg.remove("b.example")

view = backends
print("same object:", view is backends, id(view) == id(backends))
drop_b(view)
print("backends after worker edit:", backends)

backends = ["a.example", "b.example", "c.example"]
view = list(backends)
drop_b(view)
print("copy edit -> view:", view, " original:", backends, " same object:", view is backends)

routes = {"eu": ["a.example", "b.example"], "us": ["c.example"]}
shallow = dict(routes)
shallow["eu"].append("z.example")
print("shallow copy edit -> original eu:", routes["eu"])
print("inner lists same object:", shallow["eu"] is routes["eu"])
routes = {"eu": ["a.example", "b.example"], "us": ["c.example"]}
deep = copy.deepcopy(routes)
deep["eu"].append("z.example")
print("deep copy edit -> original eu:", routes["eu"], " deep eu:", deep["eu"])

x = 5
y = x
y += 1
print("ints:", x, y, " ids equal before +=? (rebinding) ")
a = [1, 2]
b = a
b += [3]
print("list += mutates in place:", a, b, a is b)
a = (1, 2)
b = a
b += (3,)
print("tuple += rebinds:", a, b, a is b)
