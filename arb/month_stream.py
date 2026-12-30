"""Resumable public finalized wallet deltas. Save only completed NDJSON chunks."""

import gzip
import json
import time
from datetime import datetime

import httpx

from . import DATA, MRIYA
from .store import connect

base = DATA / "month"
base.mkdir(exist_ok=True, parents=True)
U = "https://portal.sqd.dev/datasets/solana-mainnet/finalized-stream"


def fields(x):
    return {k: True for k in x.split()}


def query():
    return dict(
        type="solana",
        fields=dict(
            block=fields("number timestamp"),
            transaction=fields("signatures transactionIndex feePayer err fee"),
            balance=fields("account transactionIndex pre post"),
            tokenBalance=fields(
                "transactionIndex account preMint postMint preOwner postOwner preAmount postAmount"
            ),
        ),
        balances=[{"account": [MRIYA], "transaction": True}],
        tokenBalances=[
            {"postOwner": [MRIYA], "transaction": True},
            {"preOwner": [MRIYA], "transaction": True},
        ],
    )


def fetch(c, q):
    with c.stream("POST", U, json=q) as r:
        raw = b"".join(r.iter_raw())
        body = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        return r.status_code, r.headers, body


def collect():
    with connect() as c:
        lo, hi = c.execute("select min(slot),max(slot) from signatures").fetchone()
    with httpx.Client(timeout=55, headers={"Accept-Encoding": "gzip"}) as c:
        q = query()
        failures = 0
        while lo <= hi:
            if (base / "pause").exists():
                return
            f = base / f"{lo}.gz"
            if f.exists():
                lo = json.loads(gzip.decompress(f.read_bytes()).splitlines()[-1])["header"]["number"] + 1
                continue
            q.update(fromBlock=lo, toBlock=min(hi, lo + 399999))
            start = time.time()
            try:
                status, h, body = fetch(c, q)
                if status != 200 or not body:
                    print(datetime.now(), lo, status, body[:170], h.get("retry-after"), flush=True)
                    if status in (400, 403, 401, 402, 422):
                        break
                    time.sleep(max(1, float(h.get("retry-after", 6))))
                    failures += 1
                    if failures >= 25:
                        break
                    continue
                end = json.loads(body.splitlines()[-1])["header"]["number"]
                if not lo <= end <= hi:
                    raise ValueError("invalid end")
                print(
                    datetime.now(),
                    lo,
                    end,
                    end - lo + 1,
                    round(time.time() - start, 2),
                    len(body),
                    {k: v for k, v in h.items() if "usage" in k},
                    flush=True,
                )
                tmp = f.with_suffix(".tmp")
                tmp.write_bytes(gzip.compress(body, compresslevel=1))
                tmp.replace(f)
                lo = end + 1
                failures = 0
            except Exception as exc:
                print(datetime.now(), lo, type(exc).__name__, str(exc)[:120], flush=True)
                failures += 1
                if failures >= 15:
                    break
                time.sleep(min(10, failures * 2))


if __name__ == "__main__":
    collect()
