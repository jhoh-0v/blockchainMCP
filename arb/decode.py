"""RPC JSON to normalized observations. No transaction construction or signing."""

from collections import Counter, defaultdict
from struct import unpack_from

from base58 import b58encode

from . import WSOL
from .v19 import feed

SYSTEM = "11111111111111111111111111111111"
TOKEN = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}
COMPUTE = "ComputeBudget111111111111111111111111111111"
OWN = {
    "pro": "FSUXyUKbTJ4A5Ccz5M6Uo4J2myc3RsDKTPU9vZwyeXru",
    "damm": "HLnpSz9h2S4hiLQ43rnSD9XkcUThA7B8hQMKmDaiTLcC",
}


def pump_event(raw):
    """Decode the supplied PumpSwap BuyEvent/SellEvent layout only, rejecting unknown variants."""
    if raw[:8].hex() != feed.E or len(raw) < 457:
        return
    tag = raw[8:16].hex()
    if tag not in ("67f4521f2cf57777", "3e2f370aa503dc2a"):
        return
    buy = tag == "67f4521f2cf57777"
    offset = 413 + unpack_from("<I", raw, 409)[0] if buy else 368
    if offset + 89 != len(raw) or any(raw[-8:]):
        return
    x = unpack_from("<14Q", raw, 16)
    virtual = int.from_bytes(raw[offset + 32 : offset + 48], "little", signed=True)
    return dict(
        pool=b58encode(raw[128:160]).decode(),
        buy=buy,
        base=x[5],
        quote=x[6],
        effective=x[6] + virtual,
        base_flow=x[1],
        gross=x[7],
        quote_lp=x[12],
        user_flow=x[13],
        fees_bps=[x[8], x[10], unpack_from("<Q", raw, 352)[0]],
    )


def instructions(msg, meta):
    children = {r["index"]: r["instructions"] for r in meta.get("innerInstructions") or []}
    for n, inst in enumerate(msg["instructions"]):
        path = [n]
        yield path, inst
        for sub in children.get(n, []):
            depth = sub.get("stackHeight") or 2
            path = path[: depth - 1] + [0 if len(path) < depth else path[depth - 1] + 1]
            yield path, sub


def is_cycle(swaps):
    # Require a connected, directed, closed route. For split/reused markets stay conservative.
    if len(swaps) < 2:
        return False
    legs = [s["mints"] if s["xy"] else s["mints"][::-1] for s in swaps]
    return all(x[1] == y[0] for x, y in zip(legs, legs[1:] + legs[:1]))


def decode(record, slot, index, ts, entry=None):
    meta = record.get("meta")
    if meta is None:
        raise ValueError("missing transaction metadata")
    tx = record["transaction"]
    msg = tx["message"]
    alt = meta.get("loadedAddresses") or {}
    keys = msg["accountKeys"] + alt.get("writable", []) + alt.get("readonly", [])
    payer = keys[0]
    sig = tx["signatures"][0]
    success = meta.get("err") is None
    fee = int(meta["fee"])
    native = {
        k: post - pre
        for k, pre, post in zip(keys, meta["preBalances"], meta["postBalances"])
        if post != pre
    }
    tokens = defaultdict(Counter)
    balances = {}
    owners = defaultdict(list)
    for side, sign in [("pre", -1), ("post", 1)]:
        for b in meta.get(side + "TokenBalances") or []:
            k = keys[b["accountIndex"]]
            mint = b["mint"]
            owner = b.get("owner")
            u = b["uiTokenAmount"]
            row = balances.setdefault(k, dict(account=k, transactionIndex=index))
            row.update(
                {side + "Amount": u["amount"], side + "Decimals": u["decimals"], side + "Mint": mint}
            )
            if owner:
                row[side + "Owner"] = owner
                tokens[owner][mint] += sign * int(u["amount"])
                if side == "post":
                    owners[owner].append((mint, k, int(u["amount"])))
    transfers = []
    events = {}
    programs = []
    outer = []
    dex = []
    limit = price = None
    for path, ix in instructions(msg, meta):
        program = keys[ix["programIdIndex"]]
        programs.append(program)
        if len(path) == 1:
            outer.append(program)
        if program not in feed.byname and program not in TOKEN and program not in (SYSTEM, COMPUTE):
            continue
        accounts = [keys[j] for j in ix["accounts"]]
        raw = feed.dec(ix["data"])
        if program == COMPUTE and len(path) == 1:
            if len(raw) == 5 and raw[0] == 2:
                limit = int.from_bytes(raw[1:], "little")
            if len(raw) == 9 and raw[0] == 3:
                price = int.from_bytes(raw[1:], "little")
        if not success:
            continue
        if (
            program == SYSTEM
            and raw[:4] == bytes([2, 0, 0, 0])
            and len(raw) == 12
            and len(accounts) >= 2
        ):
            transfers.append(
                dict(
                    asset="SOL",
                    source=accounts[0],
                    dest=accounts[1],
                    amount=int.from_bytes(raw[4:], "little"),
                )
            )
        if (
            program in TOKEN
            and ((len(raw) == 9 and raw[0] == 3) or (len(raw) == 10 and raw[0] == 12))
            and len(accounts) >= 3
        ):
            src, dst = accounts[0], accounts[2 if raw[0] == 12 else 1]
            left, right = balances.get(src, {}), balances.get(dst, {})
            mint = accounts[1] if raw[0] == 12 else left.get("preMint") or right.get("postMint")
            transfers.append(
                dict(
                    asset=mint,
                    source=src,
                    dest=dst,
                    source_owner=left.get("preOwner") or left.get("postOwner"),
                    dest_owner=right.get("postOwner") or right.get("preOwner"),
                    amount=int.from_bytes(raw[1:9], "little"),
                )
            )
        if program in feed.byname:
            dex.append(
                dict(
                    transactionIndex=index,
                    instructionAddress=path,
                    programId=program,
                    data=ix["data"],
                    accounts=accounts,
                )
            )
            if program == feed.p:
                ev = pump_event(raw)
                if ev:
                    events[ev["pool"]] = ev
    swaps = []
    if dex:
        compact = feed.compact(
            dict(
                header=dict(number=slot),
                transactions=[dict(transactionIndex=index, fee=fee, feePayer=payer, signatures=[sig])],
                tokenBalances=list(balances.values()),
                instructions=dex,
            )
        )
        if compact["txs"]:
            swaps = compact["txs"][0]["swaps"]
    for s in swaps:
        for k in ("data", "events", "ix"):
            s.pop(k, None)
        ev = events.get(s["pool"])
        if (
            ev
            and s["before"] == [ev["base"], ev["quote"]]
            and abs(s["after"][0] - ev["base"]) == ev["base_flow"]
            and ev["effective"] > 0
        ):
            s["event"] = ev
            a, b = ev["base"], ev["effective"]
            updated = b + (1 if ev["buy"] else -1) * ev["quote_lp"]
            s["effective_after"] = updated
            if a and s["after"][0] and updated > 0:
                s["price_multiple"] = updated * a / (b * s["after"][0])
        elif s["name"] == "cpmm" and min(s["before"]) > 0:
            s["reserve_ratio_multiple"] = (
                s["after"][1] * s["before"][0] / (s["before"][1] * s["after"][0])
            )
    vaults = []
    if success:
        for owner, vals in owners.items():
            if len(vals) != 2 or owner not in keys or owner == payer or min(x[2] for x in vals) <= 0:
                continue
            if len({v[0] for v in vals}) != 2 or WSOL not in {v[0] for v in vals}:
                continue
            tag = next((k for k, v in OWN.items() if owner == v), "dlmm")
            if feed.PROGRAMS[tag] not in keys:
                continue
            (coin, a, x), (_, b, y) = sorted(vals, key=lambda v: v[0] == WSOL)
            vaults.append(dict(mint=coin, authority=owner, vaults=[a, b], balances=[x, y], hint=tag))
    cfg = msg.get("transactionConfig") or {}
    limit = cfg.get("computeUnitLimit") or limit
    priority = 0 if not price else (limit * price + 999999) // 1000000 if limit is not None else None
    if cfg.get("priorityFee") is not None:
        priority = int(cfg["priorityFee"])
    if priority is not None and priority > fee:
        priority = None
    deltas = {
        owner: {m: v for m, v in changes.items() if v}
        for owner, changes in tokens.items()
        if any(changes.values())
    }
    wsol = deltas.get(payer, {}).get(WSOL, 0)
    kind = (
        "failed"
        if not success
        else "cycle"
        if is_cycle(swaps)
        else "swap"
        if swaps
        else "transfer"
        if transfers
        else "other"
    )
    return dict(
        slot=slot,
        index=index,
        entry=entry,
        ts=ts,
        sig=sig,
        payer=payer,
        success=success,
        kind=kind,
        err=meta.get("err"),
        fee=fee,
        priority=priority,
        cu_used=meta.get("computeUnitsConsumed"),
        cu_limit=limit,
        micro_lamports_per_cu=price,
        native=native,
        tokens=deltas,
        liquid=native.get(payer, 0) + wsol,
        programs=list(dict.fromkeys(programs)),
        outer=outer,
        transfers=transfers,
        swaps=swaps,
        vaults=vaults,
        keys=keys,
        mentions=sorted(
            {x["preMint"] for x in balances.values() if "preMint" in x}
            | {x["postMint"] for x in balances.values() if "postMint" in x}
        ),
    )


def brief(r):
    return dict(
        slot=r["slot"],
        index=r["index"],
        entry=r["entry"],
        signature=r["sig"],
        payer=r["payer"],
        kind=r["kind"],
        fee_lamports=r["fee"],
        payer_liquid_delta_lamports=r["liquid"],
        venues=[s["name"] for s in r["swaps"]],
    )
