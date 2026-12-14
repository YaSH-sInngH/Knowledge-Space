"""mini_gpt_numpy.py: a tiny decoder-only transformer language model with its own autograd, in pure NumPy.
Companion to section 6.7 of QA-Transformer-Architecture.md. No PyTorch needed: `python mini_gpt_numpy.py`
runs the sanity checks (loss at init, causality, gradient check, overfit one batch) and a short training run."""
import numpy as np, time

# ---------------- a tiny tensor autograd (reverse mode) ----------------
def unbroadcast(g, shape):
    while g.ndim > len(shape): g = g.sum(0)
    for i, s in enumerate(shape):
        if s == 1 and g.shape[i] != 1: g = g.sum(i, keepdims=True)
    return g

class T:
    def __init__(self, data, parents=()):
        self.data = np.asarray(data, dtype=np.float64); self.grad = np.zeros_like(self.data)
        self._parents, self._back = parents, (lambda: None)
    shape = property(lambda s: s.data.shape)
    def __add__(s, o):
        o = o if isinstance(o, T) else T(o); out = T(s.data + o.data, (s, o))
        def b(): s.grad += unbroadcast(out.grad, s.shape); o.grad += unbroadcast(out.grad, o.shape)
        out._back = b; return out
    def __mul__(s, o):
        o = o if isinstance(o, T) else T(o); out = T(s.data * o.data, (s, o))
        def b(): s.grad += unbroadcast(out.grad * o.data, s.shape); o.grad += unbroadcast(out.grad * s.data, o.shape)
        out._back = b; return out
    def __sub__(s, o): return s + (o * -1.0 if isinstance(o, T) else -o)
    def __pow__(s, k):
        out = T(s.data ** k, (s,))
        def b(): s.grad += k * s.data ** (k - 1) * out.grad
        out._back = b; return out
    def matmul(s, o):
        out = T(np.matmul(s.data, o.data), (s, o))
        def b():
            s.grad += unbroadcast(np.matmul(out.grad, np.swapaxes(o.data, -1, -2)), s.shape)
            o.grad += unbroadcast(np.matmul(np.swapaxes(s.data, -1, -2), out.grad), o.shape)
        out._back = b; return out
    def transpose(s, axes):
        out = T(s.data.transpose(axes), (s,)); inv = np.argsort(axes)
        def b(): s.grad += out.grad.transpose(inv)
        out._back = b; return out
    def reshape(s, *shape):
        out = T(s.data.reshape(shape), (s,))
        def b(): s.grad += out.grad.reshape(s.shape)
        out._back = b; return out
    def sum(s, axis=None, keepdims=False):
        out = T(s.data.sum(axis=axis, keepdims=keepdims), (s,))
        def b():
            g = out.grad
            if axis is not None and not keepdims: g = np.expand_dims(g, axis)
            s.grad += np.broadcast_to(g, s.shape)
        out._back = b; return out
    def exp(s):
        out = T(np.exp(s.data), (s,))
        def b(): s.grad += out.data * out.grad
        out._back = b; return out
    def log(s):
        out = T(np.log(s.data), (s,))
        def b(): s.grad += out.grad / s.data
        out._back = b; return out
    def relu(s):
        out = T(np.maximum(0, s.data), (s,))
        def b(): s.grad += (s.data > 0) * out.grad
        out._back = b; return out
    def rows(s, idx):                       # embedding lookup
        out = T(s.data[idx], (s,))
        def b(): np.add.at(s.grad, idx, out.grad)
        out._back = b; return out
    def pick(s, tgt):                       # s: (B,T,V) -> value at the target class, (B,T)
        B, Tt, _ = s.shape; bi, ti = np.arange(B)[:, None], np.arange(Tt)[None, :]
        out = T(s.data[bi, ti, tgt], (s,))
        def b(): g = np.zeros_like(s.data); g[bi, ti, tgt] = out.grad; s.grad += g
        out._back = b; return out
    def backward(s):
        order, seen = [], set()
        def visit(v):
            if id(v) not in seen:
                seen.add(id(v)); [visit(p) for p in v._parents]; order.append(v)
        visit(s); s.grad = np.ones_like(s.data)
        for v in reversed(order): v._back()

# ---------------- the model: decoder-only, pre-norm, tied embeddings ----------------
class GPT:
    def __init__(s, V, Tmax, d=32, h=2, L=2, dff=128, seed=0):
        r = np.random.default_rng(seed); s.V, s.Tmax, s.d, s.h, s.L = V, Tmax, d, h, L
        n = lambda *sh, sc=0.02: T(r.normal(size=sh) * sc)
        s.E, s.P = n(V, d), n(Tmax, d)
        s.blocks = [dict(g1=T(np.ones(d)), Wq=n(d, d), Wk=n(d, d), Wv=n(d, d), Wo=n(d, d, sc=0.02 / np.sqrt(2 * L)),
                         g2=T(np.ones(d)), W1=n(d, dff), W2=n(dff, d, sc=0.02 / np.sqrt(2 * L))) for _ in range(L)]
        s.gf = T(np.ones(d))
    def params(s): return [s.E, s.P, s.gf] + [p for b in s.blocks for p in b.values()]
    def n_params(s): return sum(p.data.size for p in s.params())
    @staticmethod
    def rms(x, g):
        ms = (x * x).sum(axis=-1, keepdims=True) * (1.0 / x.shape[-1])
        return x * (ms + 1e-6) ** -0.5 * g
    def forward(s, idx):                    # idx: (B,T) ints -> logits (B,T,V)
        B, Tn = idx.shape; d, h = s.d, s.h; dk = d // h
        x = s.E.rows(idx) + s.P.rows(np.arange(Tn))
        mask = T(np.triu(np.full((Tn, Tn), -1e9), 1))
        for b in s.blocks:
            z = s.rms(x, b['g1'])
            sp = lambda W: z.matmul(W).reshape(B, Tn, h, dk).transpose((0, 2, 1, 3))
            q, k, v = sp(b['Wq']), sp(b['Wk']), sp(b['Wv'])
            sc = q.matmul(k.transpose((0, 1, 3, 2))) * (1.0 / np.sqrt(dk)) + mask
            e = (sc - T(sc.data.max(-1, keepdims=True))).exp()
            p = e * (e.sum(axis=-1, keepdims=True)) ** -1
            y = p.matmul(v).transpose((0, 2, 1, 3)).reshape(B, Tn, d).matmul(b['Wo'])
            x = x + y
            x = x + s.rms(x, b['g2']).matmul(b['W1']).relu().matmul(b['W2'])
        x = s.rms(x, s.gf)
        return x.matmul(s.E.transpose((1, 0)))
    def loss(s, idx, tgt):
        lg = s.forward(idx)
        z = lg - T(lg.data.max(-1, keepdims=True))
        logp = z - z.exp().sum(axis=-1, keepdims=True).log()
        return logp.pick(tgt).sum() * (-1.0 / tgt.size)

class Adam:
    def __init__(s, ps, lr=3e-3, b1=0.9, b2=0.99):
        s.ps, s.lr, s.b1, s.b2, s.t = ps, lr, b1, b2, 0
        s.m = [np.zeros_like(p.data) for p in ps]; s.v = [np.zeros_like(p.data) for p in ps]
    def step(s):
        s.t += 1
        for i, p in enumerate(s.ps):
            s.m[i] = s.b1 * s.m[i] + (1 - s.b1) * p.grad; s.v[i] = s.b2 * s.v[i] + (1 - s.b2) * p.grad ** 2
            mh, vh = s.m[i] / (1 - s.b1 ** s.t), s.v[i] / (1 - s.b2 ** s.t)
            p.data -= s.lr * mh / (np.sqrt(vh) + 1e-8)
    def zero(s):
        for p in s.ps: p.grad[:] = 0


if __name__ == "__main__":
    import numpy as np, time
    sentences = ["the cat sat on the mat.", "the dog ran to the park.", "a bird sang in the tree.", "the cat saw the dog.", "the dog sat on the log.", "a fish swam in the lake."]
    rng = np.random.default_rng(1)
    text = " ".join(sentences[i] for i in rng.integers(0, len(sentences), 400))
    chars = sorted(set(text)); V = len(chars); stoi = {c: i for i, c in enumerate(chars)}; itos = {i: c for c, i in stoi.items()}
    data = np.array([stoi[c] for c in text]); n = int(0.9 * len(data)); train, val = data[:n], data[n:]
    Tn = 32
    def batch(src, B, r):
        ix = r.integers(0, len(src) - Tn - 1, B); return np.stack([src[i:i+Tn] for i in ix]), np.stack([src[i+1:i+Tn+1] for i in ix])
    print("characters in vocabulary:", V, " text length:", len(text), " ln(V) =", round(np.log(V), 3))
    m = GPT(V, Tn, d=32, h=2, L=2, dff=128)
    d, L, dff = 32, 2, 128
    print("parameters:", m.n_params(), " formula:", V*d + Tn*d + L*(4*d*d + 2*d*dff + 2*d) + d)
    r = np.random.default_rng(0); x, y = batch(train, 16, r)
    l0 = m.loss(x, y); print("loss at init:", round(float(l0.data), 4))
    # causality check
    lg = m.forward(x[:2]).data; x2 = x[:2].copy(); x2[:, 20] = (x2[:, 20] + 1) % V; lg2 = m.forward(x2).data
    print("causal: logits before position 20 unchanged:", np.allclose(lg[:, :20], lg2[:, :20]), "| position 20 changed:", not np.allclose(lg[:, 20], lg2[:, 20]))
    # gradient check on a few entries
    m.params()[0].grad[:] = 0
    for p in m.params(): p.grad[:] = 0
    l = m.loss(x, y); l.backward()
    def numeric(p, idx, eps=1e-6):
        old = p.data[idx]; p.data[idx] = old + eps; a = float(m.loss(x, y).data); p.data[idx] = old - eps; b = float(m.loss(x, y).data); p.data[idx] = old; return (a - b) / (2 * eps)
    for name, p, idx in [("Wq[0][3,4]", m.blocks[0]['Wq'], (3, 4)), ("W1[1][5,7]", m.blocks[1]['W1'], (5, 7)), ("E[3,2]", m.E, (3, 2)), ("g1[0][4]", m.blocks[0]['g1'], (4,))]:
        an = p.grad[idx]; nu = numeric(p, idx); print(f"grad check {name}: analytic {an:.6e} numeric {nu:.6e} rel err {abs(an-nu)/max(abs(nu),1e-12):.1e}")
    # overfit one batch
    m1 = GPT(V, Tn, d=32, h=2, L=2, dff=128, seed=2); opt = Adam(m1.params(), lr=1e-2)
    for i in range(150):
        opt.zero(); l = m1.loss(x, y); l.backward(); opt.step()
        if i in (0, 49, 149): print("overfit one batch, step", i, "loss", round(float(l.data), 4))
    # real training
    m2 = GPT(V, Tn, d=32, h=2, L=2, dff=128, seed=0); opt = Adam(m2.params(), lr=3e-3); r = np.random.default_rng(0)
    t0 = time.time()
    for i in range(601):
        xb, yb = batch(train, 16, r); opt.zero(); l = m2.loss(xb, yb); l.backward(); opt.step()
        if i in (0, 100, 300, 600):
            xv, yv = batch(val, 64, np.random.default_rng(5)); print(f"step {i:3d} train loss {float(l.data):.3f}  val loss {float(m2.loss(xv, yv).data):.3f}")
    print("seconds:", round(time.time() - t0, 1))
    # generate
    def generate(m, start, n, temp=1.0, seed=0):
        r = np.random.default_rng(seed); ids = [stoi[c] for c in start]
        for _ in range(n):
            ctx = np.array(ids[-Tn:])[None, :]; lg = m.forward(ctx).data[0, -1] / temp
            p = np.exp(lg - lg.max()); p /= p.sum(); ids.append(int(r.choice(V, p=p)))
        return "".join(itos[i] for i in ids)
    print(repr(generate(m2, "the ", 120)))
