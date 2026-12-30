"""Check every successful signature in censored hours via the public slot archive."""

import gzip
import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import httpx
import zstandard
from base58 import b58decode

from . import MRIYA, SOL, WSOL
from .month_car import read
from .month_cases import DIR, pieces, profit
from .month_decode import record
from .month_rpc import index

G = DIR / "gaps"
G.mkdir(exist_ok=True)


def groups():
    windows = [(a, b) for a, b, x in pieces() if profit(x["top"][-1]) >= 850000000]
    txs, _ = index()
    buckets = defaultdict(list)
    for sig, sl, i, t in txs:
        if any(a <= t < b for a, b in windows):
            buckets[sl].append((sig, i))
    ret = []
    for sl in sorted(buckets):
        if not ret or sl - ret[-1][1] > 2 or sl - ret[-1][0] >= 8:
            ret.append([sl, sl, {}])
        ret[-1][1] = sl
        ret[-1][2][sl] = dict((i, s) for s, i in buckets[sl])
    return ret


def one(c, arg):
    a, b, sigs = arg
    path = G / f"{a}-{b}.gz"
    if path.exists():
        return
    for attempt in range(4):
        try:
            blocks = read(c, a, b, [(MRIYA.encode(), b58decode(MRIYA))])
            items = []
            zd = zstandard.ZstdDecompressor()
            for block in blocks:
                sl = block["slot"]
                if sl not in sigs:
                    continue
                for row in block["txs"]:
                    if row[0] not in sigs[sl]:
                        continue
                    t = record(block, row, zd)
                    if not t or t["sig"] != sigs[sl][row[0]]:
                        raise ValueError("Signature mismatch")
                    v = t["native"].get(MRIYA, 0) + t["tokens"].get(MRIYA, {}).get(WSOL, 0)
                    if v >= SOL or any(
                        k != WSOL and v >= 20000000 for k, v in t["tokens"].get(MRIYA, {}).items()
                    ):
                        items.append(t)
                    else:
                        items.append(dict(sig=t["sig"], slot=sl, index=row[0], liquid=v))
            if len(items) != sum(map(len, sigs.values())):
                raise ValueError("incomplete")
            savepath = path.with_suffix(".tmp")
            savepath.write_bytes(gzip.compress(json.dumps(items).encode(), 2))
            savepath.replace(path)
            return
        except Exception as exc:
            if attempt == 3:
                print("error", a, repr(exc)[:100], flush=True)
                return
            time.sleep(1 + 2 * attempt)


def main():
    jobs = groups()
    print("jobs", len(jobs), sum(b - a + 1 for a, b, sigs in jobs), flush=True)
    with (
        httpx.Client(timeout=42, headers={"Accept-Encoding": "identity"}, follow_redirects=True) as c,
        ThreadPoolExecutor(5) as pool,
    ):
        for n, _ in enumerate(pool.map(lambda x: one(c, x), jobs)):
            if n % 60 == 0:
                print(datetime.now(), n, len(jobs), flush=True)


if __name__ == "__main__":
    main()
