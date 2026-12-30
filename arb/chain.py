"""Forensics over observed, finalized records."""

from collections import Counter, defaultdict
from statistics import median

from . import PRISM, SLOT, TARGET, TRIGGER, address, mint_id
from .decode import brief
from .store import audit, block_info, connect, select, transaction


def window(r, offset, limit):
    if offset < 0 or not 1 <= limit <= 250:
        raise ValueError("offset >= 0 and 1 <= limit <= 250")
    return r[offset : offset + limit]


def decode_transaction(signature: str = TARGET) -> dict[str, object]:
    """서명별 실제 잔액 변화, 스왑, 전송, 프로그램, 수수료를 원자 단위로 반환."""
    r = transaction(signature)
    return {k: v for k, v in r.items() if k not in ("keys", "vaults")} | {
        "url": "https://solscan.io/tx/" + signature,
        "units": "SOL/WSOL in lamports, other tokens in atoms. liquid is payer SOL+WSOL change including fees, not full P&L.",
    }


def analyze_slot(
    slot: int = SLOT, offset: int = 0, limit: int = 25, mint: str = ""
) -> dict[str, object]:
    """전체 슬롯 통계와 거래 순서를 페이지로 조회. index는 0부터 시작."""
    info = block_info(slot)
    all_rows = select(slot, slot)
    matches = [
        r for r in all_rows if not mint or mint_id(mint) in r["mentions"] or mint_id(mint) in r["keys"]
    ]
    return info | dict(
        matches=len(matches),
        counts=dict(Counter(x["kind"] for x in matches)),
        max_network_fee=brief(max(matches, key=lambda r: r["fee"])) if matches else None,
        rows=[brief(r) for r in window(matches, offset, limit)],
    )


def analyze_entry_order(slot: int = SLOT, entry: int = 9) -> dict[str, object]:
    """원장 엔트리별 순서와 증거를 반환. 엔트리 자료가 없으면 순서를 추정하지 않음."""
    info = block_info(slot)
    if not info["entries"]:
        return {
            "available": False,
            "reason": "No entry map for this block. Standard RPC transaction positions alone are insufficient.",
        }
    with connect() as c:
        rows = audit(c, "entries" if info["source"] == "HAMX_replay.zip" else f"entries_{slot}")
    item = next((x for x in rows if int(x["entry"]) == entry), None)
    if not item:
        raise ValueError("Unknown entry")
    return dict(
        available=True,
        entry=entry,
        entry_count=len(rows),
        cid=item.get("entry_cid_hex"),
        transactions=[brief(x) for x in select(slot, slot) if x["entry"] == entry],
        caveat="Ordering does not demonstrate a private auction, bundle or execution time.",
    )


def reconstruct_pool_state(signature: str = TRIGGER, pool: str = "") -> dict[str, object]:
    """스왑 전후 금고 잔액 및 지원되는 PumpSwap의 유효 가격 배수 조회."""
    r = transaction(signature)
    return dict(
        transaction=brief(r),
        pools=[s for s in r["swaps"] if not pool or s["pool"] == pool],
        caveat="Raw liquidity vaults alone are not executable quotes. price is a trade ratio, price_multiple uses a supported Pump event.",
    )


def analyze_execution_cost(signature: str = TARGET) -> dict[str, object]:
    """네트워크 수수료를 분해하고 별도 SOL 지급을 표시. 잔액에서 중복 차감하지 않음."""
    r = transaction(signature)
    p = r["priority"]
    return dict(
        signature=signature,
        total_network_lamports=r["fee"],
        priority_lamports=p,
        non_priority_lamports=None if p is None else r["fee"] - p,
        compute_used=r["cu_used"],
        compute_limit=r["cu_limit"],
        payer_sol_outflows=[
            x for x in r["transfers"] if x["asset"] == "SOL" and x["source"] == r["payer"]
        ],
        payer_net_lamports=r["liquid"],
        includes_network_fee=True,
        fee_rank_in_slot=1 + sum(x["fee"] > r["fee"] for x in select(r["slot"], r["slot"]))
        if r["index"] is not None
        else None,
        note="SOL transfers can be capital movements, rent or other payments. Their purpose is unknown.",
    )


def find_trigger_transaction(signature: str = TARGET, lookback_slots: int = 1) -> dict[str, object]:
    """같은 풀에 앞서 반대 방향으로 영향을 준 거래 중 충격이 가장 큰 후보 탐색."""
    r = transaction(signature)
    if r["index"] is None:
        raise ValueError("Sync the complete block to establish order")
    if not 0 <= lookback_slots <= 100:
        raise ValueError("lookback_slots must be 0..100")
    sides = {s["pool"]: s["xy"] for s in r["swaps"]}
    hits = []
    for q in select(r["slot"] - lookback_slots, r["slot"], complete=True):
        if (q["slot"], q["index"]) >= (r["slot"], r["index"]):
            continue
        for s in q["swaps"]:
            if s["pool"] not in sides or sides[s["pool"]] == s["xy"]:
                continue
            x = s.get("price_multiple")
            size = (
                max(abs(v / u - 1) for u, v in zip(s["before"], s["after"]) if u)
                if any(s["before"])
                else 0
            )
            hits.append(
                brief(q)
                | dict(
                    pool=s["pool"],
                    effective_multiple=x,
                    relative_vault_move=size,
                    same_entry=None
                    if q["entry"] is None or r["entry"] is None
                    else (q["slot"], q["entry"]) == (r["slot"], r["entry"]),
                )
            )
    hits.sort(key=lambda x: x["relative_vault_move"], reverse=True)
    return dict(
        target=brief(r),
        candidate=hits[0] if hits else None,
        alternatives=hits[1:5],
        basis="Largest fractional reserve change among earlier opposite swaps in cached complete blocks. Causality unproven.",
    )


def following(r, records):
    pools = {s["pool"]: s["xy"] for s in r["swaps"]}
    return [
        q
        for q in records
        if q["index"] is not None
        and q["slot"] == r["slot"]
        and q["index"] > r["index"]
        and q["kind"] == "cycle"
        and any(s["pool"] in pools and s["xy"] != pools[s["pool"]] for s in q["swaps"])
    ]


def find_competing_bots(trigger_signature: str = TRIGGER) -> dict[str, object]:
    """원인 거래 이후 같은 슬롯·같은 풀에서 반대 방향으로 체결한 순환 거래 조사."""
    t = transaction(trigger_signature)
    block_info(t["slot"])
    if t["index"] is None:
        raise ValueError("Sync the complete block first")
    hits = following(t, select(t["slot"], t["slot"]))
    return dict(
        trigger=brief(t),
        distinct_payers=len(set(x["payer"] for x in hits)),
        cycles=[brief(x) for x in hits],
        caveat="Fee payers need not be independent operators.",
    )


def detect_capital_source(signature: str = TARGET) -> dict[str, object]:
    """동일 거래에서 같은 두 계정 사이 왕복한 자금과 상환 차액을 탐색."""
    r = transaction(signature)
    pairs = []
    used = set()
    for i, x in enumerate(r["transfers"]):
        if i in used or not x["asset"] or not x["amount"]:
            continue
        for j, y in enumerate(r["transfers"][i + 1 :], i + 1):
            if j in used or (x["source"], x["dest"], x["asset"]) != (y["dest"], y["source"], y["asset"]):
                continue
            if y["amount"] < x["amount"]:
                continue
            pairs.append(
                dict(
                    asset=x["asset"],
                    from_account=x["source"],
                    to_account=x["dest"],
                    advanced=x["amount"],
                    returned=y["amount"],
                    difference=y["amount"] - x["amount"],
                    from_owner=x.get("source_owner"),
                    to_owner=x.get("dest_owner"),
                )
            )
            used.update((i, j))
            break
    return dict(
        signature=signature,
        round_trips=pairs,
        interpretation="Paired transfer evidence only. Loan terms, ownership and access are unknown.",
    )


def analyze_retry_pattern(
    wallet: str = "prism",
    mint: str = "HAMX",
    slot: int = SLOT,
    before_index: int = 18,
    lookback_slots: int = 10,
) -> dict[str, object]:
    """해당 민트를 참조한 동일 지불자의 선행 시도와 실패 수수료 집계."""
    if not 0 <= lookback_slots <= 100:
        raise ValueError("lookback 0..100")
    records = [
        x
        for x in select(slot - lookback_slots, slot, address(wallet), complete=True)
        if (x["slot"], x["index"]) < (slot, before_index) and (not mint or mint_id(mint) in x["keys"])
    ]
    failed = [x["fee"] for x in records if not x["success"]]
    return dict(
        attempts=len(records),
        failed=len(failed),
        failure_cost_lamports=sum(failed),
        median_failed_fee=median(failed) if failed else None,
        first=brief(records[0]) if records else None,
        last=brief(records[-1]) if records else None,
        evidence="Same payer and mint reference, not guaranteed identical intention.",
    )


def analyze_program_usage(
    wallet: str = "prism", start_slot: int | None = None, end_slot: int | None = None
) -> dict[str, object]:
    """프로그램별 호출 거래 수와 최상위 호출을 구분."""
    rs = select(start_slot, end_slot, address(wallet))
    return dict(
        sample=len(rs),
        program_tx_counts=dict(Counter(p for x in rs for p in x["programs"]).most_common(40)),
        outer_tx_counts=dict(Counter(p for x in rs for p in set(x["outer"])).most_common(40)),
    )


def fees(rs):
    charges = [x["fee"] for x in rs]
    wins = [x for x in rs if x["kind"] == "cycle" and x["liquid"] > 0]
    return dict(
        count=len(rs),
        network_lamports=sum(charges),
        median_lamports=median(charges) if rs else None,
        failed_lamports=sum(x["fee"] for x in rs if not x["success"]),
        explicit_priority_lamports=sum(x["priority"] or 0 for x in rs),
        unknown_priority_count=sum(x["priority"] is None for x in rs),
        median_fee_share_of_positive_cycle_pre_network=median(
            x["fee"] / (x["liquid"] + x["fee"]) for x in wins
        )
        if wins
        else None,
    )


def analyze_fee_strategy(
    wallet: str = "mriya", start_slot: int | None = None, end_slot: int | None = None
) -> dict[str, object]:
    """비용 분포와 양수 순환 거래의 수수료 부담률을 계산."""
    return fees(select(start_slot, end_slot, address(wallet)))


def profile(rs):
    cycles = [r for r in rs if r["kind"] == "cycle"]
    shapes = Counter(">".join(s["name"] for s in r["swaps"]) for r in cycles)
    fails = Counter(p for r in rs if not r["success"] for p in set(r["outer"]))
    shared = {
        p: n
        for p, n in fails.items()
        if n >= 3
        and any(p in r["outer"] for r in cycles)
        and p
        not in (
            "11111111111111111111111111111111",
            "ComputeBudget111111111111111111111111111111",
            "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
        )
    }
    return dict(
        observed_cycles=len(cycles),
        routes=dict(shapes.most_common(10)),
        prism_invocations=sum(PRISM in r["programs"] for r in rs),
        repeated_failed_programs=shared,
        hypotheses=(["Possible repeated conditional execution"] if shared else [])
        + (["Multi-venue cycle candidate"] if shapes else []),
        fees=fees(rs),
        observed_cycle_liquid_lamports=sum(x["liquid"] for x in cycles),
        unconfirmed=["auction membership", "winner or bid", "private order access", "beneficial owner"],
    )


def detect_bot_strategy(
    wallet: str = "prism", start_slot: int | None = None, end_slot: int | None = None
) -> dict[str, object]:
    """관측된 프로그램·경로·실패를 근거로 전략 가설 제시. 비공개 거래 경로는 미확정."""
    return profile(select(start_slot, end_slot, address(wallet)))


def compare_bots(
    wallets: list[str] | None = None, start_slot: int | None = None, end_slot: int | None = None
) -> dict[str, object]:
    """동일 기간 지불자별 경로, 수수료 및 순환 거래 변화액 비교."""
    wallets = wallets or ["mriya", "prism"]
    if len(wallets) > 30:
        raise ValueError("At most 30 wallets")
    return {address(w): profile(select(start_slot, end_slot, address(w))) for w in wallets}


def rank_bots(
    start_slot: int | None = None, end_slot: int | None = None, limit: int = 20, min_cycles: int = 1
) -> dict[str, object]:
    """캐시 표본에서 순환 거래의 SOL·WSOL 변화액에서 실패 비용을 뺀 값으로 지불자 정렬."""
    totals = defaultdict(Counter)
    for r in select(start_slot, end_slot):
        if r["kind"] == "cycle":
            totals[r["payer"]]["cycles"] += 1
            totals[r["payer"]]["cycle_lamports"] += r["liquid"]
        if r["kind"] == "failed":
            totals[r["payer"]]["failure_cost"] += r["fee"]
    rows = [
        dict(wallet=k, **v, score_lamports=v["cycle_lamports"] - v["failure_cost"])
        for k, v in totals.items()
        if v["cycles"] >= min_cycles
    ]
    return dict(
        scope="Cached decoded sample only, not market-wide profit. Other token inventory and unrelated failures may distort this ranking.",
        rows=window(sorted(rows, key=lambda r: -r["score_lamports"]), 0, limit),
    )
