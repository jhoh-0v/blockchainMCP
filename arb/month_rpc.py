"""Resume a complete signature scan. Prioritize transactions just before large outflows."""

import gzip
import json
import os
import sqlite3
import time
import zipfile
from collections import Counter
from datetime import datetime

import httpx

from . import DATA, MRIYA, SOL, WSOL
from .rpc import DEFAULT, config
from .store import audit, connect

DIR = DATA / "monthly_audit"
DIR.mkdir(exist_ok=True)


def cache():
    c = sqlite3.connect(DIR / "index.db", timeout=15)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute(
        "create table if not exists detail(sig text primary key,slot int,idx int,ts int,payer text,native int,wrap int,liquid int,fee int,other text,source text,raw blob)"
    )
    return c


def index():
    with connect() as c:
        txs = c.execute("select sig,slot,idx,ts from signatures where ok order by slot,idx").fetchall()
        outgoing = {
            x["signature"]: int(x["lamports"])
            for x in audit(c, "ledger")
            if x["kind"] == "payer_deposit" and x["in_window"] == "1"
        }
    return txs, outgoing


def sorted_rows(txs, out):
    future = len(txs)
    amount = 0
    priority = {}
    for j in reversed(range(len(txs))):
        sig = txs[j][0]
        priority[sig] = (future - j, -amount)
        if sig in out:
            future = j
            amount = out[sig]
    return sorted(txs, key=lambda r: priority[r[0]])


def put(c, rec, raw, source):
    sig, slot, idx, ts = rec
    if (
        raw["slot"] != slot
        or raw["transaction"]["signatures"][0] != sig
        or raw["meta"]["err"] is not None
    ):
        raise ValueError("metadata mismatch")
    meta = raw["meta"]
    m = raw["transaction"]["message"]
    a = meta.get("loadedAddresses") or {}
    k = m["accountKeys"] + a.get("writable", []) + a.get("readonly", [])
    native = 0
    if MRIYA in k:
        i = k.index(MRIYA)
        native = meta["postBalances"][i] - meta["preBalances"][i]
    deltas = Counter()
    for side, sign in [("pre", -1), ("post", 1)]:
        for b in meta.get(side + "TokenBalances") or []:
            if b.get("owner") == MRIYA:
                deltas[b["mint"]] += sign * int(b["uiTokenAmount"]["amount"])
    wrap = deltas.pop(WSOL, 0)
    others = {m: v for m, v in deltas.items() if v}
    liquid = native + wrap
    packed = (
        gzip.compress(json.dumps(raw, separators=(",", ":")).encode(), 1)
        if liquid >= SOL or any(x >= 20_000_000 for x in others.values())
        else None
    )
    c.execute(
        "insert or replace into detail values (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            sig,
            slot,
            idx,
            ts,
            k[0],
            native,
            wrap,
            liquid,
            meta["fee"],
            json.dumps(others),
            source,
            packed,
        ),
    )


def init(c, txs):
    ids = {r[0]: r for r in txs}
    with zipfile.ZipFile(DATA / "Mriya_audit.zip") as z:
        for name in z.namelist():
            if name.startswith("big/full/") and name.endswith(".gz"):
                v = json.loads(gzip.decompress(z.read(name)))
                sig = v["transaction"]["signatures"][0]
                if sig in ids:
                    put(c, ids[sig], v, "archive")
    with zipfile.ZipFile(DATA / "HAMX_replay.zip") as z:
        for slot in range(481573100, 481573112):
            for v in json.loads(gzip.decompress(z.read("block/%s.gz" % slot)))["transactions"]:
                sig = v["transaction"]["signatures"][0]
                if sig in ids:
                    put(c, ids[sig], v | {"slot": slot}, "archive")
    c.commit()


def scan():
    db = cache()
    txs, out = index()
    init(db, txs)
    seen = {v[0] for v in db.execute("select sig from detail")}
    todo = [v for v in sorted_rows(txs, out) if v[0] not in seen]
    size = 8
    sent = 0
    tstart = time.time()
    with httpx.Client(headers={"Accept-Encoding": "gzip"}, timeout=32) as client:
        while todo and not (DIR / "pause").exists():
            batch = todo[:size]
            q = [
                dict(jsonrpc="2.0", id=i, method="getTransaction", params=[r[0], config()])
                for i, r in enumerate(batch)
            ]
            wait = 1.12
            start = time.time()
            done = set()
            try:
                resp = client.post(os.getenv("SOLANA_RPC_URL", DEFAULT), json=q)
                if resp.status_code >= 400:
                    wait = float(resp.headers.get("retry-after", "10"))
                    print(datetime.now(), "status", resp.status_code, wait, flush=True)
                    if resp.status_code in (401, 402, 403):
                        break
                else:
                    for item in resp.json():
                        if not item.get("result"):
                            continue
                        i = int(item["id"])
                        put(db, batch[i], item["result"], "rpc")
                        done.add(i)
                    db.commit()
                    if not done:
                        print("slowdown", str(resp.json()[0].get("error"))[:130], flush=True)
                        wait = 4
                    todo[: len(batch)] = []
                    todo.extend(b for i, b in enumerate(batch) if i not in done)
                    sent += len(done)
                    if sent % 50 < size or len(done) != len(batch):
                        print(
                            datetime.now(),
                            "done",
                            sent,
                            "batch",
                            len(done),
                            "remaining",
                            len(todo),
                            "rate",
                            round(sent / (time.time() - tstart), 2),
                            "wins",
                            db.execute(
                                "select count(*) from detail where liquid>=1000000000"
                            ).fetchone(),
                            flush=True,
                        )
            except Exception as ex:
                print(type(ex).__name__, str(ex)[:120], flush=True)
                wait = 5
            if resp.status_code == 429 if "resp" in locals() else False:
                time.sleep(wait)
            else:
                time.sleep(max(0, wait - (time.time() - start)))


if __name__ == "__main__":
    scan()
