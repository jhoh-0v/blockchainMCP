"""Wallet accounting. Separate complete monthly signature coverage from partial decoded transactions."""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from math import floor
from statistics import median

from . import FORJ, MRIYA, SOL, WSOL, address
from .chain import window
from .decode import brief
from .store import audit, connect, select

KST = timezone(timedelta(hours=9))


def bounds(start, end):
    a = (
        int(datetime.combine(date.fromisoformat(start), datetime.min.time(), KST).timestamp())
        if start
        else None
    )
    b = (
        int(datetime.combine(date.fromisoformat(end), datetime.min.time(), KST).timestamp())
        if end
        else None
    )
    if a is not None and b is not None and a >= b:
        raise ValueError("end is exclusive and must follow start")
    return a, b


def monthly(start, end):
    bounds(start, end)
    with connect() as c:
        days = audit(c, "daily")
        first, last = days[0]["day"], audit(c, "boundaries")[-1]["day"]
        if (start and start < first) or (end and end > last):
            raise ValueError(
                f"Monthly archive covers [{first},{last}) KST. Use decoded mode for other periods."
            )
        rows = [d for d in days if (not start or d["day"] >= start) and (not end or d["day"] < end)]
    if not rows:
        raise ValueError("No archived days in range")
    return rows


def ledger(start, end):
    days = {d["day"] for d in monthly(start, end)}
    with connect() as c:
        return [x for x in audit(c, "ledger") if x["in_window"] == "1" and x["day"] in days]


def movement(r, wallet):
    return r["native"].get(wallet, 0) + r["tokens"].get(wallet, {}).get(WSOL, 0)


def inventory_values(boundaries, prices):
    """Reprice raw positions. Only boundary observations exist for secondary token accounts."""
    out = {}
    for a, b in zip(boundaries, boundaries[1:]):
        time_kst = bounds(a["day"], "")[0] + 23 * 3600
        close = prices[time_kst]
        value = D(0)
        for asset, main, aux, scale in [
            ("sol", "sol1", "sol0", SOL),
            ("usdc", "usdc2", "usdc3", 10**6),
            ("usdt", "usdt4", "usdt5", 10**6),
            ("usdg", "usdg7", "usdg6", 10**6),
        ]:
            delta = int(b[main]) - int(a[main])
            if asset == "sol":
                delta += int(b["native"]) - int(a["native"])
            if b["day"] == boundaries[-1]["day"]:
                delta += int(b[aux]) - int(boundaries[0][aux])
            value += D(delta) / scale * D(close[asset])
        out[a["day"]] = value
    return out


def wallet_rows(w, start, end):
    a, b = bounds(start, end)
    return [
        r
        for r in select(first_ts=a, last_ts=b)
        if w == r["payer"] or w in r["native"] or w in r["tokens"]
    ]


def analyze_wallet_pnl(
    wallet: str = "mriya",
    start: str = "",
    end: str = "",
    withdrawal_share: float = 1.0,
    capital_in_krw: float = 0,
    costs_krw: float = 0,
    exclude_top_pct: float = 0,
    mode: str = "auto",
    sol_krw: float | None = None,
) -> dict[str, object]:
    """KST [start,end) 손익. Mriya 월간은 송금 귀속률에 따른 추정치. decoded는 캐시 내 SOL+WSOL 변화만 집계. 상위 제외 단위는 결과에 표시."""
    w = address(wallet)
    if mode not in ("auto", "monthly", "decoded") or mode == "monthly" and w != MRIYA:
        raise ValueError("Use auto, decoded or monthly (Mriya only)")
    if (
        not 0 <= withdrawal_share <= 1
        or not 0 <= exclude_top_pct < 100
        or min(costs_krw, capital_in_krw) < 0
        or sol_krw is not None
        and sol_krw <= 0
    ):
        raise ValueError("Invalid assumption")
    if w == MRIYA and mode != "decoded":
        days = monthly(start, end)
        deposits = [r for r in ledger(start, end) if r["kind"] == "payer_deposit"]
        with connect() as c:
            prices = {int(x["ts"]): x for x in audit(c, "hourly")}
            inventory = inventory_values(audit(c, "boundaries"), prices)
        swept = defaultdict(D)
        for r in deposits:
            hour = int(r["ts"]) // 3600 * 3600
            swept[r["day"]] += D(r["lamports"]) / SOL * D(prices[hour]["sol"])
        series = []
        for d in days:
            s = swept[d["day"]]
            inv = inventory[d["day"]]
            if abs(inv - D(d["inventory_krw"])) > 1:
                raise ValueError("Inventory reconciliation failed")
            if abs(s - D(d["swept_krw"])) > 1:
                raise ValueError("Sweep price reconciliation failed")
            series.append(
                dict(
                    day=d["day"],
                    signatures=int(d["signatures"]),
                    failed=int(d["failed"]),
                    swept_krw=float(s),
                    inventory_krw=float(inv),
                    estimated_krw=float(inv + s * D(str(withdrawal_share))),
                )
            )
        n = floor(len(series) * exclude_top_pct / 100)
        excluded = sorted(series, key=lambda x: -x["estimated_krw"])[:n]
        kept = [x for x in series if x not in excluded]
        pnl = sum(x["estimated_krw"] for x in kept) - capital_in_krw - costs_krw
        return dict(
            wallet=w,
            mode="monthly_scenario",
            days=len(series),
            included_days=len(kept),
            signatures=sum(x["signatures"] for x in series),
            failed_signatures=sum(x["failed"] for x in series),
            withdrawal_share=withdrawal_share,
            period_swept_krw=round(sum(swept.values())),
            period_inventory_change_krw=round(sum(x["inventory_krw"] for x in series)),
            external_capital_krw=capital_in_krw,
            costs_krw=costs_krw,
            estimate_krw=round(pnl),
            average_day_krw=round(pnl / len(kept)),
            median_day_before_external_costs_krw=round(median(x["estimated_krw"] for x in kept)),
            excluded_top_days=[x["day"] for x in excluded],
            series=series,
            caveat="KST. Sweeps and inventory repriced from hourly archive and account boundaries. Secondary account corrections applied on final day. Excludes market revaluation. Not verified personal profit. Exclusion unit is days, not trades.",
        )
    if (costs_krw or capital_in_krw) and not sol_krw:
        raise ValueError("sol_krw required for KRW adjustments")
    rs = wallet_rows(w, start, end)
    cycles = [r for r in rs if r["kind"] == "cycle" and r["payer"] == w]
    n = floor(len(cycles) * exclude_top_pct / 100)
    excluded = {r["sig"] for r in sorted(cycles, key=lambda x: -x["liquid"])[:n]}
    net = sum(movement(r, w) for r in rs if r["sig"] not in excluded)
    return dict(
        wallet=w,
        mode="decoded",
        sample=len(rs),
        cycle_count=len(cycles),
        excluded_top_cycles=n,
        liquid_change_lamports=net if rs else None,
        cycle_liquid_lamports=sum(x["liquid"] for x in cycles if x["sig"] not in excluded),
        failure_fees_already_included=sum(r["fee"] for r in rs if r["payer"] == w and not r["success"]),
        adjusted_krw=round(net / SOL * sol_krw - costs_krw - capital_in_krw) if sol_krw and rs else None,
        caveat="Partial decoded sample, not total profit. Includes transfers and rent, excludes other token valuations. Top exclusion uses payer cycles only.",
    )


def classify_transactions(
    wallet: str = "mriya", start: str = "", end: str = "", offset: int = 0, limit: int = 25
) -> dict[str, object]:
    """캐시에 상세 내역이 있는 거래만 순환·스왑·송금·실패로 분류."""
    w = address(wallet)
    rs = wallet_rows(w, start, end)
    return dict(
        counts=dict(Counter(r["kind"] for r in rs)),
        sample=len(rs),
        rows=[brief(r) | {"wallet_liquid_lamports": movement(r, w)} for r in window(rs, offset, limit)],
        caveat="Cycle means ordered swaps return to starting mint, not guaranteed arbitrage profit.",
    )


def get_wallet_statistics(wallet: str = "mriya", start: str = "", end: str = "") -> dict[str, object]:
    """서명 전수의 실행 성공률과 상세 표본의 순환 거래 양수 비율, 실패 비용을 별도 집계."""
    w = address(wallet)
    rs = [r for r in wallet_rows(w, start, end) if r["payer"] == w]
    cycles = [x["liquid"] for x in rs if x["kind"] == "cycle"]
    bad = [r["fee"] for r in rs if not r["success"]]
    out = dict(
        detailed_payer_sample=len(rs),
        cycle_count=len(cycles),
        positive_cycle_fraction=sum(x > 0 for x in cycles) / len(cycles) if cycles else None,
        mean_cycle_lamports=sum(cycles) / len(cycles) if cycles else None,
        worst_cycle_lamports=min(cycles, default=None),
        median_failure_cost_lamports=median(bad) if bad else None,
        failed_in_sample=len(bad),
    )
    if w == MRIYA:
        a, b = bounds(start, end)
        with connect() as c:
            n, ok = c.execute(
                "select count(*),countif(ok) from signatures where ts>=? and ts<?",
                [a if a is not None else 0, b if b is not None else 2**62],
            ).fetchone()
        out["archived_signatures_in_range"] = dict(
            total=n, ok=ok or 0, failed=n - (ok or 0), execution_success_rate=ok / n if n else None
        )
    return out


def list_signatures(
    start: str = "", end: str = "", success: bool | None = None, offset: int = 0, limit: int = 25
) -> dict[str, object]:
    """Mriya 월간 서명 검색. 상세 원장이 없는 결과는 sync_transaction으로 별도 조회 가능."""
    a, b = bounds(start, end)
    window([], offset, limit)
    with connect() as c:
        rows = c.execute(
            "select slot,idx,sig,ts,ok from signatures where ts>=? and ts<? and (? is null or ok=?) order by slot,idx limit ? offset ?",
            [a if a is not None else 0, b if b is not None else 2**62, success, success, limit, offset],
        ).fetchall()
    return dict(
        wallet=MRIYA,
        rows=[dict(zip(("slot", "index", "signature", "unix_time", "ok"), r)) for r in rows],
    )


def trace_fund_flow(
    wallet: str = "mriya",
    start: str = "",
    end: str = "",
    depth: int = 2,
    limit: int = 20,
    mode: str = "auto",
) -> dict[str, object]:
    """아카이브 송금과 후속 이체 대조 또는 상세 표본의 시간순 SOL 전송 그래프 추적."""
    w = address(wallet)
    if mode not in ("auto", "decoded") or not 1 <= depth <= 5:
        raise ValueError("mode=auto/decoded, depth 1..5")
    window([], 0, limit)
    if w == MRIYA and mode == "auto":
        deps = [x for x in ledger(start, end) if x["kind"] == "payer_deposit"]
        days = {d["day"] for d in monthly(start, end)}
        with connect() as c:
            links = [
                x
                for x in audit(c, "links")
                if x["in_window"] == "1" and x["deposit_day"] in days and x["linked"] == "1"
            ]
        destinations = Counter()
        for x in links:
            destinations[x["recipient"]] += int(D(x["sent_sol"]) * SOL)
        return dict(
            source=w,
            intermediary=FORJ,
            deposits=len(deps),
            deposited_lamports=sum(int(r["lamports"]) for r in deps),
            forwarded_groups=len(links) if depth > 1 else None,
            forwarded_lamports=sum(destinations.values()) if depth > 1 else None,
            median_lag_seconds=median(int(x["lag"]) for x in links) if depth > 1 and links else None,
            recipients=dict(destinations.most_common(limit)) if depth > 1 else {},
            examples=(links if depth > 1 else deps)[:limit],
            caveat="Archive matching by deposit day. Grouped transfers can cross boundaries. Labels do not establish ownership or purpose.",
        )
    a, b = bounds(start, end)
    hops = {w: 0}
    edges = Counter()
    for r in select(first_ts=a, last_ts=b):
        for t in r["transfers"]:
            src, dst = t["source"], t["dest"]
            if t["asset"] != "SOL" or hops.get(src, depth) >= depth:
                continue
            hops[dst] = min(hops.get(dst, depth), hops[src] + 1)
            edges[src, dst] += t["amount"]
    return dict(
        source=w,
        edges=[dict(source=a, dest=b, lamports=n) for (a, b), n in edges.most_common(limit)],
        caveat="Observed reachable native transfers only. No identity or attribution inferred.",
    )


def detect_withdrawal_pattern(
    wallet: str = "mriya",
    start: str = "",
    end: str = "",
    tolerance_sol: float = 0.01,
    mode: str = "auto",
) -> dict[str, object]:
    """송금 반복 대상과 송금 후 잔액 집중도를 계산. 인출 목적은 확정하지 않음."""
    w = address(wallet)
    if tolerance_sol < 0 or mode not in ("auto", "decoded"):
        raise ValueError("Check tolerance and mode")
    if w == MRIYA and mode == "auto":
        r = [x for x in ledger(start, end) if x["kind"] == "payer_deposit"]
        seen = [D(x["total_after"]) for x in r if x["total_after"]]
        center = round(median(seen)) if seen else None
        return dict(
            transfers=len(r),
            observable_post_balances=len(seen),
            median_rounded_sol=center,
            within_tolerance=sum(abs(x - center) <= D(str(tolerance_sol)) for x in seen),
            minimum_lamports=min((int(x["lamports"]) for x in r), default=None),
            caveat="Concentration around a rounded median is evidence of a pattern only.",
        )
    sends = defaultdict(list)
    for r in wallet_rows(w, start, end):
        for t in r["transfers"]:
            if t["asset"] == "SOL" and t["source"] == w:
                sends[t["dest"]].append(t["amount"])
    return dict(
        repeated_destinations=[
            dict(dest=k, count=len(v), median_lamports=median(v), minimum_lamports=min(v))
            for k, v in sorted(sends.items(), key=lambda x: -len(x[1]))
            if len(v) > 1
        ][:30],
        caveat="Native transfer frequency only. Full balance snapshots unavailable for this mode.",
    )
