"""Online B. Route graph is separate from exact account pricing. No send path."""

import itertools
import math
from collections import Counter, defaultdict, deque

from .feed import mono

SOL = "So11111111111111111111111111111111111111112"
USD = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
ANCH = {SOL: "WSOL", USD: "USDC"}
WON = {SOL: 80150 / 1e9, USD: 1351 / 1e6}
C = {
    "krw": [2000, 5000, 10000, 15000, 20000, 25000, 30000, 40000, 50000, 60000, 75000, 88000, 100000],
    "cost": 25000,
    "reserve": 872000,
    "marginBp": 10,
    "target": 100,
    "hot": 6,
    "lagMs": 10,
    "ttlMs": 1000,
    "impulseBp": 15,
    "frequencyMs": 250,
}
BASEFEE = C["cost"] * WON[SOL]
GUARD = C["reserve"] * WON[SOL]
COST = BASEFEE + GUARD
GRID = {k: tuple(int(n / v) for n in C["krw"]) for k, v in WON.items()}
MR = "MriyaNN8TMp6qRWjfr723PK7xgQK7yCt7Kg2v2PQu7X"
OWN = {
    "cpmm": "GpMZbSM2GgvTKHJirzeGfMFoaZ8UR2X7F4v8vHTvxFbL",
    "pro": "FSUXyUKbTJ4A5Ccz5M6Uo4J2myc3RsDKTPU9vZwyeXru",
    "damm": "HLnpSz9h2S4hiLQ43rnSD9XkcUThA7B8hQMKmDaiTLcC",
}
EXACT = {"pump", "dlmm", "pro", "damm"}


# Last-trade screening only. Never use score for P/L. No assumption of CP pricing for CL pools.
def prep(s, slot):
    a, b = s["before"]
    x, y = s["after"]
    dx, dy = abs(x - a), abs(y - b)
    rate = dy / dx
    # Approximate reverse haircut and partial available depth are prioritization heuristics.
    return (
        slot,
        (rate * (0.99 if a > x else 1), dx),
        (1 / rate * (0.99 if a < x else 1), dy),
        s["after"],
    )


def rough(levels, anchor):
    # Reject amounts larger than the previous observed trade. Does not assert repeatability.
    last = 1.0
    limit = math.inf
    for rate, depth in levels:
        limit = min(limit, depth / last)
        last *= rate
    factor = last * 0.999 - 1
    if factor <= 0:
        return -1, 0
    for n in reversed(GRID[anchor]):
        if n <= limit:
            return n * factor * WON[anchor] - COST, n
    return -1, 0


def ident(a, pools):
    return (a, *sorted(pools))


def tiny(s):
    k = s["pool"]
    return dict(
        pool=k,
        vaults=s["vaults"],
        mints=s["mints"],
        name=s["name"],
        program=s["program"],
        owner=s.get("owner") or OWN.get(s["name"], k),
    )


def other(mints, x):
    if mints[0] == x:
        return mints[1]
    if mints[1] == x:
        return mints[0]
    raise ValueError


class Graph:
    def __init__(self):
        self.edges = {}
        self.adj = defaultdict(lambda: defaultdict(set))
        self.by = defaultdict(set)
        self.hot = defaultdict(lambda: defaultdict(set))
        self.expiry = deque()
        self.seen = set()
        self.fresh = set()
        self.paths = []
        self.id = {}
        self.state = {}
        self.count = Counter()
        self.recent = {}
        self.live = set()
        self.base = set()
        self.last = {}
        self.vaultIndex = {}
        self.since = {}

    def link(self, a, pp):
        key = ident(a, pp)
        if key in self.id:
            return
        n = len(self.paths)
        pool = tuple(pp)
        current = a
        idx = []
        for p in pool:
            m = self.edges[p]["mints"]
            idx.append(m.index(current))
            current = other(m, current)
        assert current == a and len(set(pp)) == len(pp)
        kind = "B34" if key in self.base else "T" if len(pool) == 3 else "D"
        self.paths.append(
            dict(
                id=n,
                anchor=a,
                quote=ANCH[a],
                pools=pool,
                idx=idx,
                type=kind,
                exact=all(self.edges[p]["name"] in EXACT for p in pool),
            )
        )
        self.id[key] = n
        for p in pool:
            self.by[p].add(n)

    def add(self, s, slot=0, j=-1, t=0):
        p = s["pool"]
        old = self.edges.get(p)
        if old:
            if old["program"] != s["program"] or dict(zip(old["vaults"], old["mints"])) != dict(
                zip(s["vaults"], s["mints"])
            ):
                self.count["conflict"] += 1
                self.state.pop(p, None)
                return False
            return True
        u, v = s["mints"]
        if u == v:
            return False
        self.edges[p] = tiny(s)
        self.vaultIndex[tuple(sorted(s["vaults"]))] = p
        self.since[p] = (slot, j, t)
        for q in sorted(self.adj[u].get(v, ())):
            for a in (u, v):
                if a in ANCH:
                    self.link(a, [p, q])
        for w in sorted(self.adj[u].keys() & self.adj[v].keys()):
            if u not in ANCH and v not in ANCH and w not in ANCH:
                continue
            for x, y in itertools.product(sorted(self.adj[v][w]), sorted(self.adj[w][u])):
                if u in ANCH:
                    self.link(u, [p, x, y])
                if v in ANCH:
                    self.link(v, [x, y, p])
                if w in ANCH:
                    self.link(w, [y, p, x])
        self.adj[u][v].add(p)
        self.adj[v][u].add(p)
        return True

    def req(self, i, **more):
        r = self.paths[i]
        return dict(id=i, quote=r["quote"], legs=[self.edges[k] for k in r["pools"]], **more)

    def neighbors(self, p, affected):
        u, v = self.edges[p]["mints"]
        a = self.hot
        for q in a[u].get(v, ()):
            if p == q:
                continue
            for m in (u, v):
                if m in ANCH:
                    affected.add(self.id[ident(m, (p, q))])
        for w in a[u].keys() & a[v].keys():
            for x, y in itertools.product(a[v][w], a[w][u]):
                for m in (u, v, w):
                    if m in ANCH:
                        affected.add(self.id[ident(m, (p, x, y))])

    def transaction(self, tr, t):
        start = mono()
        slot = tr["slot"]
        j = tr["index"]
        affected = set()
        self.count["tx"] += 1
        while self.expiry and slot - self.expiry[0][0] > 5:
            at, p = self.expiry.popleft()
            if self.state.get(p, [None])[0] != at:
                continue
            u, v = self.edges[p]["mints"]
            for x, y in ((u, v), (v, u)):
                self.hot[x][y].discard(p)
                if not self.hot[x][y]:
                    del self.hot[x][y]
        for s in tr["swaps"]:
            p = s["pool"]
            self.live.add(p)
            self.count[s["name"]] += 1
            if not self.add(s, slot, j, t):
                continue
            if s["mints"] != self.edges[p]["mints"]:
                s = {**s, "before": s["before"][::-1], "after": s["after"][::-1]}
            if p in self.state and self.state[p][3] != s["before"]:
                self.count["discontinuity"] += 1
            self.state[p] = prep(s, slot)
            u, v = s["mints"]
            self.hot[u][v].add(p)
            self.hot[v][u].add(p)
            self.expiry.append((slot, p))
            self.neighbors(p, affected)
        # Every pool in the same transaction has been updated before route scoring.
        groups = Counter()
        scores = []
        for i in sorted(affected):
            r = self.paths[i]
            kind = r["type"]
            pp = r["pools"]
            groups[kind] += 1
            self.last[i] = (slot, j, t)
            self.recent.pop(i, None)
            v = [self.state.get(p) for p in pp]
            if None in v:
                continue
            groups[kind + "full"] += 1
            if any(slot - z[0] > 5 for z in v):
                continue
            self.fresh.add(i)
            groups[kind + "fresh"] += 1
            levels = tuple(z[1 + d] for z, d in zip(v, r["idx"]))
            rev = tuple(z[2 - d] for z, d in zip(v, r["idx"]))[::-1]
            f = rough(levels, r["anchor"])
            b = rough(rev, r["anchor"])
            val, n = max(f, b)
            if r["exact"]:
                self.recent[i] = (slot, val)
            if val >= C["target"]:
                groups[kind + "pass"] += 1
                scores.append([i, int(b > f), n, round(val, 3)])
                if r["exact"]:
                    groups[kind + "queue"] += 1
        self.count.update(groups)
        return [slot, j, t, start, mono(), dict(groups), scores]
