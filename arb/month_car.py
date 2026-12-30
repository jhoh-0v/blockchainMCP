"""Indexed block retrieval. Keep only records mentioning the case's mints or pools.
All on-chain amounts and chronology are recalculated from public finalized records.
"""

import hashlib
import json
import struct
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import cbor2
import httpx
import zstandard
from base58 import b58decode

from . import DATA, MRIYA, SLOT, WSOL
from .month_cases import DIR, P, candidates, profit
from .store import connect

W = DIR / "windows"
W.mkdir(exist_ok=True)
E = DIR / "epochs"
E.mkdir(exist_ok=True)
STABLE = {
    WSOL,
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    "USD1ttGY1N17NEEHLmELoaybftRBUSErhqYiQzvEmuB",
    "USDG",
}
locks = defaultdict(threading.Lock)


def chunks(buf):
    i = 0
    while i < len(buf):
        n = shift = 0
        while True:
            b = buf[i]
            i += 1
            n |= (b & 127) << shift
            if b < 128:
                break
            shift += 7
            if shift > 56:
                raise ValueError("bad CAR length")
        cid = buf[i : i + 36]
        data = buf[i + 36 : i + n]
        i += n
        if cid[:4] != b"\x01\x71\x12\x20" or cid[4:] != hashlib.sha256(data).digest():
            raise ValueError("CAR content mismatch")
        yield cid, cbor2.loads(data)


def frames(row, nodes):
    data = row[4]
    if len(row) > 5 and row[5]:
        for part in row[5]:
            data += frames(nodes[part.value[1:]], nodes)
    return data


def narrow(buf, slot, terms):
    ns = dict(chunks(buf))
    v = next(o for o in ns.values() if o[0] == 2 and o[1] == slot)
    txs = []
    zd = zstandard.ZstdDecompressor()
    n = 0
    for j, e in enumerate(v[3]):
        entry = ns[e.value[1:]]
        for ref in entry[3]:
            tx = ns[ref.value[1:]]
            if tx[3] != slot or tx[4] != n:
                raise ValueError("entry ordering error")
            wire = frames(tx[1], ns)
            n += 1
            packed = frames(tx[2], ns)
            if not packed:
                continue
            raw = zd.decompress(packed, max_output_size=20000000)
            if any(b in wire or b in raw or a in raw for a, b in terms):
                txs.append((n - 1, j, wire, packed))
    return dict(slot=slot, ts=v[4][1], parent=v[4][0], count=n, entries=len(v[3]), txs=txs)


def url(e):
    return f"https://files.old-faithful.net/{e}/epoch-{e}"


def ranges(c, e):
    path = E / f"{e}.idx"
    with locks[e]:
        if not path.exists():
            r = c.get(url(e) + "-slot-ranges.raw")
            r.raise_for_status()
            if len(r.content) != 5184000:
                raise ValueError("index length " + str(len(r.content)))
            path.write_bytes(r.content)
    return path


class Delay(Exception):
    pass


hold_until = 0


def read(c, start, end, terms):
    global hold_until
    ans = []
    for e in range(start // 432000, end // 432000 + 1):
        a = max(e * 432000, start)
        b = min((e + 1) * 432000 - 1, end)
        with ranges(c, e).open("rb") as f:
            f.seek((a % 432000) * 12)
            items = list(struct.iter_unpack("<QI", f.read((b - a + 1) * 12)))
        valid = [(a + i, x, y) for i, (x, y) in enumerate(items) if y]
        if not valid:
            continue
        off = valid[0][1]
        stop = valid[-1][1] + valid[-1][2]
        if stop - off > 60000000 or stop - off != sum(t[2] for t in valid):
            raise ValueError("non-contiguous range")
        if start == SLOT and end == SLOT and (DATA / "month" / "test11.car").exists():
            body = (DATA / "month" / "test11.car").read_bytes()[-(stop - off) :]
        elif start == SLOT - 10 and end == SLOT - 1 and (DATA / "month" / "test11.car").exists():
            body = (DATA / "month" / "test11.car").read_bytes()[: stop - off]
        else:
            time.sleep(max(0, hold_until - time.monotonic()))
            with c.stream("GET", url(e) + ".car", headers={"Range": f"bytes={off}-{stop - 1}"}) as res:
                if res.status_code == 429:
                    hold_until = max(
                        hold_until, time.monotonic() + float(res.headers.get("retry-after", "10"))
                    )
                    raise Delay()
                if res.status_code != 206 or not res.headers.get("content-range", "").startswith(
                    f"bytes {off}-{stop - 1}/"
                ):
                    raise ValueError("range error " + str(res.status_code))
                body = res.read()
        if len(body) != stop - off:
            raise ValueError("incomplete archive")
        for sl, x, y in valid:
            ans.append(narrow(body[x - off : x - off + y], sl, terms))
    return ans


def terms_for(events):
    mint = {h[k] for t in events for h in t["hops"] for k in ["mintA", "mintB"] if h.get(k)} - STABLE
    pools = {h["pool"] for t in events for h in t["hops"] if h.get("pool")}
    return sorted(mint | pools | {MRIYA})


def path_for(sl, mode):
    return W / f"{sl}-{mode}.cb"


def get(sl, mode):
    return cbor2.loads(path_for(sl, mode).read_bytes())


def fetch(c, sl, events, mode):
    terms = terms_for(events)
    p = path_for(sl, mode)
    if p.exists() and set(terms) <= set(get(sl, mode)["terms"]):
        return "cache"
    start, end = (sl, sl) if mode == "at" else (sl - 10, sl - 1)
    bs = [(v.encode(), b58decode(v)) for v in terms]
    for i in range(3):
        try:
            blocks = read(c, start, end, bs)
            if mode == "at" and not blocks:
                raise ValueError("empty")
            b = cbor2.dumps({"terms": terms, "blocks": blocks})
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(b)
            tmp.replace(p)
            return len(b)
        except Exception as e:
            if i == 2:
                return "failed " + repr(e)[:100]
            time.sleep(1.5 + 2 * i)


def all_cases():
    cand = candidates()
    with connect() as c:
        c.execute("create temp table ids as select unnest(?) as sig", [list(cand) or ["-"]])
        ids = {
            x[0] for x in c.execute("select sig from signatures join ids using(sig) where ok").fetchall()
        }
    return {k: t for k, t in cand.items() if k in ids}


def run(mode, workers):
    done = set()
    start = time.time()
    count = 0
    with (
        httpx.Client(timeout=40, headers={"Accept-Encoding": "identity"}, follow_redirects=True) as c,
        ThreadPoolExecutor(workers) as pool,
    ):
        while not (DIR / f"stop_{mode}").exists():
            by = defaultdict(list)
            cases = all_cases()
            for t in cases.values():
                if t["slot"] not in done:
                    by[t["slot"]].append(t)
            priority = []
            if mode == "pre":
                if (DIR / "preferred.json").exists():
                    priority = json.loads((DIR / "preferred.json").read_text())
                by = {
                    k: v
                    for k, v in by.items()
                    if path_for(k, "at").exists() and (not priority or k in priority)
                }
            jobs = sorted(
                by, key=lambda k: (priority.index(k) if priority else 0, -max(profit(t) for t in by[k]))
            )[:60]
            if not jobs:
                if len(list(P.glob("*.gz"))) >= 720 and (
                    mode == "at"
                    or (DIR / "finish_pre").exists()
                    or len({t["slot"] for t in cases.values()}) <= len(done)
                ):
                    break
                time.sleep(5)
                continue
            futures = {pool.submit(fetch, c, k, by[k], mode): k for k in jobs}
            for f in as_completed(futures):
                key = futures[f]
                done.add(key)
                count += 1
                v = f.result()
                if count % 15 == 0 or (isinstance(v, str) and v != "cache") or count < 4:
                    print(
                        datetime.now(),
                        key,
                        count,
                        mode,
                        v,
                        "N",
                        len(cases),
                        "rate",
                        round(count / (time.time() - start), 2),
                        flush=True,
                    )
                if (DIR / f"stop_{mode}").exists():
                    for x in futures:
                        x.cancel()
                    return


if __name__ == "__main__":
    run(sys.argv[1], int(sys.argv[2]))
