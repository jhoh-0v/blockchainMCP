"""Enumerate indexed arbs in short UTC-hour windows, mark windows with possible censoring."""

import gzip
import json
import time
from datetime import datetime

import httpx

from . import MRIYA
from .month_rpc import DIR

U = "https://mev-api.sodae.io/api/v1/mev/summary"
P = DIR / "periods"
P.mkdir(exist_ok=True)
START = 1795964400
END = 1798556400
MIN = 850000000


def profit(t):
    return int(t["revenueSol"] or 0) - int(t["fee"]) - int(t["tips"])


def needs_split(a):
    rows = a["top"]
    return len(rows) >= 50 and min(map(profit, rows)) >= MIN


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))["summary"]


def save(path, raw):
    tmp = path.with_suffix(".part")
    tmp.write_bytes(gzip.compress(raw, 3))
    tmp.replace(path)


def scan(c, start, end):
    path = P / f"{start}_{end}.gz"
    if not path.exists():
        for attempt in range(6):
            try:
                r = c.get(
                    U, params={"kind": "arb", "period": "24h", "from": start * 1000, "to": end * 1000}
                )
                if r.status_code in (429, 502, 503, 529):
                    print("wait", r.status_code, flush=True)
                    time.sleep(float(r.headers.get("retry-after", 5)))
                    continue
                if r.status_code in (400, 401, 403):
                    raise SystemExit(r.text[:200])
                r.raise_for_status()
                a = r.json()["summary"]
                if a["since"] != start * 1000:
                    raise ValueError(str(a["since"]))
                if any(not start * 1000 <= t["time"] <= end * 1000 for t in a["top"]):
                    raise ValueError("out of bounds")
                save(path, r.content)
                time.sleep(0.17)
                break
            except Exception as e:
                print("error", start, end, repr(e)[:200], flush=True)
                time.sleep(3 + attempt * 2)
        else:
            return
    a = load(path)
    if needs_split(a):
        print("saturated", start, end, flush=True)


def pieces():
    for path in sorted(P.glob("*.gz")):
        lo, hi = map(int, path.stem.split("_"))
        a = load(path)
        yield lo, hi, a


def candidates():
    seen = {}
    for lo, hi, a in pieces():
        for t in a["top"]:
            if t["signer"] == MRIYA and profit(t) >= MIN:
                seen[t["id"]] = t
    return seen


def main():
    with httpx.Client(timeout=28, headers={"Accept-Encoding": "gzip"}) as c:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(3) as pool:
            for day in range(30):
                start = START + 86400 * day
                list(pool.map(lambda x: scan(c, x, x + 3600), range(start, start + 86400, 3600)))
                print(
                    datetime.now(),
                    "day",
                    day + 1,
                    "windows",
                    len(list(P.glob("*.gz"))),
                    "candidates",
                    len(candidates()),
                    flush=True,
                )


if __name__ == "__main__":
    main()
