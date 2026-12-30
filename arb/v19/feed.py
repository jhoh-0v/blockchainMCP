"""Offline v19 swap extraction adapted to normalized Solana JSON.

No mint/pool/owner allowlist. The program and instruction TAGS are explicit.
A compact row is a transaction, not a CPI-level state. Exclude repeated use
of the same pool, unknown or missing vault balances and non-opposite deltas.
price is the observed gross human-scale Y/X amount ratio, NOT a spot quote.
Event payloads are unchanged base58 including the eight-byte CPI prefix.
"""

import time
from collections import Counter, defaultdict

p = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
PROGRAMS = {
    "pump": p,
    "dlmm": "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo",
    "pro": "dPro1D5wiqnGMH8vMDG23jh35btTHoWdyqXjqkqxe8n",
    "damm": "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG",
    "cpmm": "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "clmm": "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK",
    "orca": "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
}
byname = {v: k for k, v in PROGRAMS.items()}

AL = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
DI = {ch: j for j, ch in enumerate(AL)}


def dec(s):
    if isinstance(s, bytes):
        return s
    n = 0
    for i in s:
        n = n * 58 + DI[i]
    return bytes(len(s) - len(s.lstrip("1"))) + n.to_bytes((n.bit_length() + 7) // 8, "big")


def addr(b):
    n = int.from_bytes(b, "big")
    v = ""
    while n:
        n, k = divmod(n, 58)
        v = AL[k] + v
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + v


def mono():
    return time.monotonic_ns() // 1000


M = "2b644913e9f66f94"
S = "f8c69e91e17587c8"
S2 = "414b3f4ceb5b5b88"
V2 = "2b04ed0b1ac91e62"
E = "e445a52e51cb9a1d"
# Account roles are positions in program-specific swap instructions.
LAYOUT = {
    "pump": {
        d: (0, 7, 8)
        for d in [
            "66063d1201daebea",
            "c62e1552b4d9e870",
            "c2ab1c46684d5b2f",
            "b817ee6167c5d33d",
            "33e685a4017f83ad",
            "5df6823ce7e940b2",
            M,
        ]
    },
    "dlmm": {
        d: (0, 2, 3)
        for d in [S, S2, "fa49652126cf4bb8", "2bd7f784893cf351", "38ade6d0ade49ccd", "4a62c0d6b1334b33"]
    },
    "pro": {d: (0, 3, 4) for d in [S, "8b4986425f8138c8"]},
    "damm": {d: (1, 4, 5) for d in [S, S2]},
    "cpmm": {d: (3, 6, 7) for d in ["8fbe5adac41e33de", "37d96256a34ab4ad"]},
    "clmm": {d: (2, 5, 6) for d in [S, V2]},
    "orca": {
        S: (2, 4, 6),
        V2: (4, 8, 10),
        "ba8fd11dfe02c275": (0, 9, 10),
        "c360ed6c44a2dbe6": (2, 5, 7),
    },
}


def compact(b):
    txs = {q["transactionIndex"]: q for q in b.get("transactions", []) if q.get("err") is None}
    bal = defaultdict(dict)
    ix = defaultdict(list)
    events = defaultdict(list)
    stats = Counter()
    for x in b.get("tokenBalances", []):
        if (
            x.get("preAmount") != x.get("postAmount")
            and x.get("preMint")
            and x.get("preMint") == x.get("postMint")
            and x.get("preDecimals") == x.get("postDecimals")
        ):
            bal[x["transactionIndex"]][x["account"]] = x
    for i in b.get("instructions", []):
        j = i["transactionIndex"]
        if j not in txs:
            continue
        a = i["accounts"]
        name = byname[i["programId"]]
        path = tuple(i["instructionAddress"])
        if len(a) == 1:
            events[j, name, path[:-1]].append((path, i["data"]))
            continue
        tag = dec(i["data"])[:8].hex()
        if tag in LAYOUT[name]:
            ix[j].append((path, i, name, tag))
    out = []
    for j in sorted(ix):
        t = txs[j]
        table = bal[j]
        pairs = {}
        invalid = set()
        for path, i, name, tag in sorted(ix[j], key=lambda a: a[0]):
            a = i["accounts"]
            roles = [LAYOUT[name][tag]]
            ev = [z for _, z in sorted(events.get((j, name, path), []))]
            if name == "pump" and tag == M:
                roles = []
                for z in ev:
                    raw = dec(z)
                    if len(raw) < 160:
                        continue
                    pool = addr(raw[128:160])
                    if pool not in a:
                        continue
                    k = a.index(pool)
                    roles.append((k, k + 1, k + 2))
            if name == "orca" and tag == "ba8fd11dfe02c275":
                roles = [(0, 9, 10), (1, 11, 12)]
            if name == "orca" and tag == "c360ed6c44a2dbe6":
                roles = [(2, 5, 7), (3, 9, 11)]
            for roleidx, (pi, ai, bi) in enumerate(roles):
                stats["calls"] += 1
                if len(a) <= max(pi, ai, bi):
                    stats["short"] += 1
                    continue
                k = a[pi]
                vs = [a[ai], a[bi]]
                if any(v not in table for v in vs):
                    stats["missing"] += 1
                    continue
                if name in ("cpmm", "clmm"):
                    vs.sort(key=lambda v: table[v]["preMint"])
                if (
                    name == "orca"
                    and tag == "ba8fd11dfe02c275"
                    and not dec(i["data"])[25 + roleidx : 26 + roleidx].strip(b"\x00")
                ):
                    vs.reverse()
                bb = [table[v] for v in vs]
                before = [int(x["preAmount"]) for x in bb]
                after = [int(x["postAmount"]) for x in bb]
                x, y = after[0] - before[0], after[1] - before[1]
                m = [v["preMint"] for v in bb]
                d = [v["preDecimals"] for v in bb]
                if x * y >= 0 or m[0] == m[1] or min(after) <= 0:
                    stats["nonswap"] += 1
                    continue
                if k in pairs:
                    invalid.add(k)
                    stats["multi"] += 1
                    continue
                ee = ev[roleidx : roleidx + 1] if tag == M else ev
                pairs[k] = dict(
                    name=name,
                    program=i["programId"],
                    pool=k,
                    vaults=vs,
                    mints=m,
                    before=before,
                    after=after,
                    decimals=d,
                    xy=x > 0,
                    price=abs(y / x) * 10.0 ** (d[0] - d[1]),
                    data=i["data"],
                    events=ee,
                    ix=path,
                )
        done = [p for k, p in pairs.items() if k not in invalid]
        if done:
            out.append(
                dict(
                    sig=t["signatures"][0],
                    slot=b["header"]["number"],
                    index=j,
                    payer=t["feePayer"],
                    fee=int(t["fee"]),
                    swaps=done,
                )
            )
    return dict(header=b["header"], txs=out, stats=dict(stats))
