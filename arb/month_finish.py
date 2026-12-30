"""Retrospective, offline-only scoring of the frozen local subset."""

import csv
import gzip
import json
import math
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import MRIYA, ROOT, SOL, TARGET, WSOL
from .decode import decode
from .month_cases import DIR, candidates, profit
from .month_local import D, load_slot
from .month_rpc import cache
from .replay import evaluate
from .store import audit, connect
from .v19.engine import USD

coins = {
    USD: "usdc",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "usdt",
    "2u1tszSeqZ3qBWF3uNGPFc8TzMk2tdiwknnRMWGWjGWH": "usdg",
}
KST = timezone(timedelta(hours=9))
out = ROOT / "reports"


def net(r, p):
    d = r["tokens"].get(MRIYA, {})
    if set(d) - set(coins) - {WSOL}:
        return None
    return r["liquid"] / SOL + sum(v / 1e6 * p[coins[k]] / p["sol"] for k, v in d.items() if k in coins)


def inputs(r, p):
    if r["kind"] != "cycle":
        return {}
    s = r["swaps"][0]
    j = 0 if s["xy"] else 1
    a = s["mints"][j]
    if a != WSOL and a not in coins:
        return {}
    unit = p["sol"] / SOL if a == WSOL else p[coins[a]] / 1e6
    tx = r["transfers"]
    amount = (
        sum(x["amount"] for x in tx if x["asset"] == a and x["dest"] == s["vaults"][j])
        or s["after"][j] - s["before"][j]
    )
    paired = any(
        x["asset"] == y["asset"] == a
        and x["source"] == y["dest"]
        and x["dest"] == y["source"]
        and y["amount"] >= x["amount"] > 0
        for i, x in enumerate(tx)
        for y in tx[i + 1 :]
    )
    cost = math.ceil(amount * unit + max(r["fee"], -r["native"].get(MRIYA, 0)) * p["sol"] / SOL)
    return dict(
        anchor="wsol" if a == WSOL else coins[a],
        principal_krw=math.ceil(amount * unit),
        required_krw=cost,
        paired_transfer=paired,
        budget=cost <= 500000 and not paired,
    )


def trace(r, rs, full, p):
    swaps = r["swaps"]
    sides = {s["pool"]: s["xy"] for s in swaps}
    hits = []
    for x in rs:
        if x["slot"] != r["slot"] or x["index"] >= r["index"]:
            continue
        for s in x["swaps"]:
            if s["pool"] in sides and sides[s["pool"]] != s["xy"]:
                hits.append(
                    (
                        max((abs(v / u - 1) for u, v in zip(s["before"], s["after"]) if u), default=0),
                        x,
                        s,
                    )
                )
    if not hits:
        return {}
    _, t, s = max(hits, key=lambda h: h[0])
    answer = dict(
        trigger=t["sig"],
        trigger_index=t["index"],
        entry_gap=r["entry"] - t["entry"],
        trigger_pool=s["pool"],
        opposite_count=len(hits),
    )
    if (
        not full
        or len(swaps) != 2
        or r["kind"] != "cycle"
        or WSOL not in swaps[0]["mints"]
        or swaps[1]["pool"] != s["pool"]
    ):
        return answer
    primary = max(t["swaps"], key=lambda x: abs(x.get("price_multiple", 1) - 1))
    if primary["pool"] != s["pool"]:
        return answer
    rep = evaluate(t, rs, 10, int(500000 * SOL / p["sol"]), 2, 1)
    z = next((x for x in rep["routes"] if x["signature"] == r["sig"]), None)
    if z:
        answer.update(
            v19=z["v19_pass"],
            extended=z["extended_candidate"],
            vault=z["prior_vault"],
            exit_verified=z["exit_quote_verified"],
        )
    return answer


def report(r, src, prices, rs=(), blocks=()):
    p = prices[r["ts"] // 3600 * 3600]
    changed = net(r, p)
    gains = changed is not None and changed >= 1
    strict = gains and r["liquid"] >= SOL and not (set(r["tokens"].get(MRIYA, {})) - {WSOL})
    full = len(blocks) == 11 and all(x[0] == y[1] == y[0] - 1 for x, y in zip(blocks, blocks[1:]))
    row = dict(
        signature=r["sig"],
        slot=r["slot"],
        idx=r["index"],
        time_kst=datetime.fromtimestamp(r["ts"], KST).isoformat(),
        source=src,
        net_sol=round(r["liquid"] / SOL, 9),
        sol_equiv=None if changed is None else round(changed, 9),
        fee_sol=r["fee"] / SOL,
        krw_per_sol=p["sol"],
        net_krw=None if changed is None else round(changed * p["sol"]),
        route=">".join(s["name"] for s in r["swaps"]),
        pools="|".join(s["pool"] for s in r["swaps"]),
        kind=r["kind"],
        entry=r["entry"],
        has10=full,
        sol_only=strict,
        over1_equiv=gains,
    )
    if gains:
        row.update(inputs(r, p))
        row.update(trace(r, rs, full, p))
    return row


def main():
    with connect() as c:
        prices = {
            int(r["ts"]): {k: float(r[k]) for k in ("sol", "usdc", "usdt", "usdg")}
            for r in audit(c, "hourly")
        }
        ok = {
            sig: (s, i, ts)
            for sig, s, i, ts in c.execute("select sig,slot,idx,ts from signatures where ok").fetchall()
        }
    indexed = candidates()
    cases = {}
    seen = set()
    missing = set(indexed)
    for path in sorted(D.glob("*.zst")):
        sl = int(path.stem)
        blocks, rs = load_slot(sl)
        for r in rs:
            sig = r["sig"]
            if r["slot"] != sl or r["payer"] != MRIYA or sig not in ok:
                continue
            assert ok[sig][:2] == (sl, r["index"])
            seen.add(sig)
            if sig not in indexed and (net(r, prices[r["ts"] // 3600 * 3600]) or 0) < 1:
                continue
            missing.discard(sig)
            row = report(r, "index+block" if sig in indexed else "other_block", prices, rs, blocks)
            cases[sig] = row
    print("block", len(cases), len(seen), len(missing), flush=True)

    def add(r, src):
        sig = r["sig"]
        if sig not in ok:
            return
        seen.add(sig)
        if sig in cases or r.get("payer") != MRIYA:
            return
        row = report(r, src, prices)
        if row["over1_equiv"] and (r["swaps"] or sig in indexed):
            cases[sig] = row

    for path in (DIR / "gaps").glob("*.gz"):
        for r in json.loads(gzip.decompress(path.read_bytes())):
            add(r, "hour_check")
    with cache() as db:
        for sig, sl, i, ts, raw in db.execute("select sig,slot,idx,ts,raw from detail"):
            seen.add(sig)
            if raw:
                add(decode(json.loads(gzip.decompress(raw)), sl, i, ts), "rpc_or_zip")
    for sig in missing - set(cases):
        t = indexed[sig]
        cases[sig] = dict(signature=sig, slot=t["slot"], idx=t["index"], source="index_only")
    for sig, row in cases.items():
        if sig in indexed:
            row["index_est_sol"] = profit(indexed[sig]) / SOL
    rows = sorted(cases.values(), key=lambda r: -(r.get("sol_equiv") or 0))
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (out / "mriya_partial.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    (DIR / "result.json").write_text(json.dumps(rows), encoding="utf-8")
    print(
        "indexed",
        len(indexed),
        "seen",
        len(seen),
        "all",
        len(rows),
        "sources",
        Counter(r["source"] for r in rows),
        "unpriced",
        sum("net_sol" in r and r["sol_equiv"] is None for r in rows),
    )
    print("hamx", cases.get(TARGET))
    for key in ["sol_only", "over1_equiv"]:
        yes = [r for r in rows if r.get(key)]
        print(key, Counter(r["source"] for r in yes), "types", Counter(r["kind"] for r in yes))
        print("routes", Counter(r["route"] for r in yes).most_common(6))
        for step in [
            "all",
            "has10",
            "trigger",
            "v19test",
            "extended",
            "time",
            "budget",
            "verified",
            "grid",
        ]:
            if step == "has10":
                yes = [r for r in yes if r["has10"]]
            if step == "trigger":
                yes = [r for r in yes if r.get("trigger")]
            if step == "v19test":
                yes = [r for r in yes if "v19" in r]
            if step == "extended":
                yes = [r for r in yes if r.get("extended")]
            if step == "time":
                yes = [r for r in yes if r["entry_gap"] >= 1]
            if step == "budget":
                yes = [r for r in yes if r.get("budget")]
            if step == "verified":
                yes = [r for r in yes if r["exit_verified"]]
            if step == "grid":
                yes = [r for r in yes if r["principal_krw"] <= 100000]
            print(
                step,
                len(yes),
                "known",
                sum("budget" in r for r in yes),
                "budget",
                sum(bool(r.get("budget")) for r in yes),
                "v19",
                sum(bool(r.get("v19")) for r in yes),
                "total",
                sum(r["net_krw"] for r in yes),
            )


if __name__ == "__main__":
    main()
