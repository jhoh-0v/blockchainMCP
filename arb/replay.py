"""Causal candidate discovery, retrospective route labels, and integer scenario math."""

from collections import Counter, defaultdict
from math import ceil, isfinite

from . import SLOT, TARGET, TRIGGER, WSOL, mint_id
from .chain import following, window
from .decode import brief
from .store import block_info, select, transaction
from .v19.engine import Graph, ident


def pair(s):
    return tuple(sorted(s["vaults"]))


def discover(prior, mint, min_payers):
    """Freeze the watchlist before attaching any future pool labels."""
    observed = {}
    candidate = {}
    payers = defaultdict(set)
    for x in prior:
        for s in x["swaps"]:
            if mint and mint not in s["mints"]:
                continue
            observed[pair(s)] = dict(
                pool=s["pool"],
                venue=s["name"],
                vaults=s["vaults"],
                last_slot=x["slot"],
                last_index=x["index"],
            )
        for v in x["vaults"]:
            if mint and mint != v["mint"]:
                continue
            key = tuple(sorted(v["vaults"]))
            payers[key].add(x["payer"])
            candidate[key] = v | dict(last_slot=x["slot"], last_index=x["index"])
    return observed, {
        k: v | dict(distinct_payers=len(payers[k]))
        for k, v in candidate.items()
        if len(payers[k]) >= min_payers
    }


def discover_pools(
    mint: str = "HAMX",
    before_slot: int = SLOT,
    lookback_slots: int = 10,
    min_payers: int = 2,
    limit: int = 40,
) -> dict[str, object]:
    """기준 슬롯 직전까지의 스왑 풀과 복수 지불자가 참조한 비활성 금고 후보를 구분."""
    if not 1 <= lookback_slots <= 100 or min_payers < 1:
        raise ValueError("Invalid window or min_payers")
    prior = select(before_slot - lookback_slots, before_slot - 1, complete=True)
    obs, vaults = discover(prior, mint_id(mint), min_payers)
    return dict(
        prior_transactions=len(prior),
        available_slots=len({r["slot"] for r in prior}),
        requested_slots=lookback_slots,
        traded_count=len(obs),
        vault_pair_count=len(vaults),
        traded=window(list(obs.values()), 0, limit),
        vault_candidates=window(list(vaults.values()), 0, limit),
        note="Candidate pairs need account and price validation. No post-cutoff transactions used.",
    )


def proceeds(ev, atoms):
    if atoms <= 0 or ev["effective"] <= 0 or ev["base"] <= 0:
        raise ValueError("Invalid reserves or amount")
    gross = ev["effective"] * atoms // (ev["base"] + atoms)
    return gross - sum((gross * bps + 9999) // 10000 for bps in ev["fees_bps"])


def quote(r, atoms=None, cost=None, fee=None):
    if len(r["swaps"]) != 2 or r["kind"] != "cycle":
        raise ValueError("Expected an observed two-swap cycle")
    buy, sell = r["swaps"]
    ev = sell.get("event")
    if not ev or ev["buy"] or sell["mints"][1] != WSOL or WSOL not in buy["mints"]:
        raise ValueError("No supported PumpSwap WSOL exit event")
    j = buy["mints"].index(WSOL)
    actual_cost = buy["after"][j] - buy["before"][j]
    if actual_cost <= 0:
        raise ValueError("Missing positive WSOL vault input")
    if (atoms is None) != (cost is None):
        raise ValueError("Provide both token_atoms and input_lamports for a custom quote")
    observed_out = proceeds(ev, ev["base_flow"])
    if observed_out != ev["user_flow"]:
        raise ValueError("Unsupported exit fee layout. Quote does not match event")
    other = observed_out - actual_cost - r["fee"] - r["liquid"]
    n = ev["base_flow"] if atoms is None else atoms
    input_cost = actual_cost if cost is None else cost
    fee = r["fee"] if fee is None else fee
    if input_cost <= 0 or fee < 0:
        raise ValueError("Invalid input cost or fee")
    output = proceeds(ev, n)
    return dict(
        token_atoms=n,
        input_lamports=input_cost,
        sale_lamports=output,
        network_lamports=fee,
        other_net_debit_lamports=other,
        scenario_liquid_lamports=output - input_cost - fee - other,
        observed_liquid_lamports=r["liquid"],
        exit_quote_verified=True,
        observed_exit_lamports=observed_out,
        note="Entry is an observed vault delta or user input. Other debit is the observed residual held fixed. No hypothetical DLMM fill, queue position or loan access assumed.",
    )


def simulate_arbitrage(
    signature: str = TARGET,
    token_atoms: int | None = None,
    input_lamports: int | None = None,
    fee_lamports: int | None = None,
) -> dict[str, object]:
    """관측 매수와 PumpSwap 매도 호가를 정수로 재계산. 가정 변경 시 매수 금액과 수량을 함께 입력."""
    return quote(transaction(signature), token_atoms, input_lamports, fee_lamports)


def simulate_cpmm(
    input_atoms: int, reserves: list[list[int]], fees_bps: list[int], network_atoms: int = 0
) -> dict[str, object]:
    """상수곱 풀만 지원하는 별도 가상 경로. 각 쌍은 입력·출력 준비금이고 마지막 토큰은 시작 토큰과 같아야 함."""
    if (
        not 2 <= len(reserves) <= 6
        or len(fees_bps) != len(reserves)
        or input_atoms <= 0
        or network_atoms < 0
    ):
        raise ValueError("Invalid route")
    amount = input_atoms
    outputs = []
    for pair_, fee in zip(reserves, fees_bps):
        if len(pair_) != 2 or min(pair_) <= 0 or not 0 <= fee < 10000:
            raise ValueError("Invalid reserves/fee")
        effective = amount * (10000 - fee)
        amount = effective * pair_[1] // (pair_[0] * 10000 + effective)
        outputs.append(amount)
    return dict(
        outputs=outputs,
        net_atoms=amount - input_atoms - network_atoms,
        model="Independent constant product pools, input fees, integer floor. Not a DLMM model.",
    )


def evaluate(trigger, rs, lookback_slots, capital_lamports, min_payers, delay_entries):
    if trigger["index"] is None:
        raise ValueError("Replay needs full block ordering")
    if not trigger["swaps"]:
        raise ValueError("No decoded trigger swap")
    if (
        not 1 <= lookback_slots <= 100
        or capital_lamports is not None
        and capital_lamports < 0
        or min_payers < 1
        or delay_entries < 0
    ):
        raise ValueError("Invalid replay assumptions")
    slot = trigger["slot"]
    primary = max(trigger["swaps"], key=lambda s: abs(s.get("price_multiple", 1) - 1))
    mint = next(m for m in primary["mints"] if m != WSOL)
    prior = [x for x in rs if slot - lookback_slots <= x["slot"] < slot]
    through = [
        x
        for x in rs
        if slot - lookback_slots <= x["slot"] and (x["slot"], x["index"]) <= (slot, trigger["index"])
    ]
    observed, vaults = discover(prior, mint, min_payers)
    graph = Graph()
    scores = []
    for x in through:
        if any(mint in s["mints"] for s in x["swaps"]):
            scores = graph.transaction(x, 0)[-1]
    accepted = {score[0] for score in scores}
    # The graph and vault list are frozen. Subsequent transactions are only evaluation labels.
    result = []
    for r in following(trigger, rs):
        if len(r["swaps"]) != 2:
            continue
        buy, sell = r["swaps"]
        if sell["pool"] != primary["pool"] or mint not in buy["mints"] or WSOL not in buy["mints"]:
            continue
        k = pair(buy)
        route = graph.id.get(ident(WSOL, [buy["pool"], sell["pool"]]))
        known = route is not None
        screened = route in accepted
        v = k in vaults
        j = buy["mints"].index(WSOL)
        raw_input = sum(
            x["amount"] for x in r["transfers"] if x["asset"] == WSOL and x["dest"] == buy["vaults"][j]
        )
        needed = (raw_input or abs(buy["after"][j] - buy["before"][j])) + max(
            r["fee"], -r["native"].get(r["payer"], 0)
        )
        gap = (
            r["entry"] - trigger["entry"]
            if r["entry"] is not None and trigger["entry"] is not None
            else None
        )
        diagnostics = []
        if not known:
            diagnostics.append("route_unknown")
        elif not screened:
            diagnostics.append("stale_or_below_v19_threshold")
        if v and not screened:
            diagnostics.append("vault_candidate_only")
        if not v and not screened:
            diagnostics.append("no_prior_candidate")
        if gap is None:
            diagnostics.append("unknown_entry_order")
        elif gap < delay_entries:
            diagnostics.append("entry_too_early")
        if capital_lamports is not None and needed > capital_lamports:
            diagnostics.append("over_self_funding_budget")
        if r["liquid"] <= 0:
            diagnostics.append("nonpositive_observed_change")
        try:
            q = quote(r)
        except ValueError:
            q = None
        if not q:
            diagnostics.append("unverified_exit_quote")
        result.append(
            brief(r)
            | dict(
                buy_pool=buy["pool"],
                known_to_graph=known,
                v19_pass=screened,
                prior_vault=v,
                extended_candidate=screened or v,
                entry_gap=gap,
                self_funding_proxy_lamports=needed,
                exit_quote_verified=bool(q),
                diagnostics=diagnostics,
            )
        )
    positive = [x for x in result if x["payer_liquid_delta_lamports"] > 0]

    def pools(key=None):
        return len({x["buy_pool"] for x in positive if not key or x[key]})

    coverage = len({x["slot"] for x in prior})
    return dict(
        trigger=brief(trigger),
        mint=mint,
        prior_transactions=len(prior),
        prior_slots=coverage,
        requested_slots=lookback_slots,
        full_lookback=coverage == lookback_slots,
        positive_source_pools=pools(),
        v19_detected=pools("v19_pass"),
        extended_detected=pools("extended_candidate"),
        observed_prior_pairs=len(observed),
        routes=result,
        caveat="Retrospective detection only. Vault candidates do not prove fillable liquidity. Capital proxy excludes external credit lines. No execution or earnings implied.",
    )


def replay_slot(
    trigger_signature: str = TRIGGER,
    lookback_slots: int = 10,
    capital_lamports: int | None = None,
    min_payers: int = 2,
    delay_entries: int = 1,
    slot: int | None = None,
    trigger_index: int | None = None,
) -> dict[str, object]:
    """원인 거래까지 B형 v19를 실행한 뒤 미래 체결을 별도 정답으로 사용해 사전 후보 포착률 비교."""
    if slot is not None or trigger_index is not None:
        if slot is None or trigger_index is None:
            raise ValueError("Provide both slot and trigger_index")
        block_info(slot)
        block = select(slot, slot)
        if not 0 <= trigger_index < len(block):
            raise ValueError("Index not in this block")
        t = block[trigger_index]
        if trigger_signature != TRIGGER and trigger_signature != t["sig"]:
            raise ValueError("Ambiguous trigger")
    else:
        t = transaction(trigger_signature)
    block_info(t["slot"])
    return evaluate(
        t,
        select(t["slot"] - lookback_slots, t["slot"], complete=True),
        lookback_slots,
        capital_lamports,
        min_payers,
        delay_entries,
    )


def diagnose_missed_opportunity(
    signature: str = TARGET,
    trigger_signature: str = TRIGGER,
    capital_lamports: int | None = None,
    delay_entries: int = 1,
) -> dict[str, object]:
    """거래별 후보 누락·예산·엔트리 간격·관측 손익·매도 검산 상태 분해."""
    replay = replay_slot(
        trigger_signature, capital_lamports=capital_lamports, delay_entries=delay_entries
    )
    row = next((r for r in replay["routes"] if r["signature"] == signature), None)
    if not row:
        raise ValueError("Not a two-leg WSOL cycle exiting this trigger pool")
    return row | {"history_complete": replay["full_lookback"], "interpretation": replay["caveat"]}


def shocks(rs, mint, min_multiple):
    if not isfinite(min_multiple) or min_multiple <= 1:
        raise ValueError("min_multiple must exceed 1")
    for r in rs:
        for s in r["swaps"]:
            v = s.get("price_multiple")
            if v and (not mint or mint_id(mint) in s["mints"]) and max(v, 1 / v) >= min_multiple:
                yield r, s


def find_price_shocks(
    mint: str = "",
    min_multiple: float = 5,
    start_slot: int | None = None,
    end_slot: int | None = None,
    limit: int = 25,
) -> dict[str, object]:
    """지원되는 PumpSwap 이벤트의 유효 가격 상승·하락 배수를 검색."""
    rows = [
        brief(r) | dict(pool=s["pool"], mints=s["mints"], multiple=s["price_multiple"])
        for r, s in shocks(select(start_slot, end_slot, complete=True), mint, min_multiple)
    ]
    return dict(
        total=len(rows),
        matches=window(rows, 0, limit),
        scope="Validated Pump event layout, cached full blocks only.",
    )


def find_arbitrage_events(
    mint: str = "",
    min_net_lamports: int = 1,
    start_slot: int | None = None,
    end_slot: int | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, object]:
    """경로가 시작 민트로 돌아오는 거래를 SOL·WSOL 순변화 순으로 정렬."""
    rs = [
        r
        for r in select(start_slot, end_slot, kind="cycle")
        if r["liquid"] >= min_net_lamports and (not mint or mint_id(mint) in r["mentions"])
    ]
    return dict(
        total=len(rs),
        matches=[brief(r) for r in window(sorted(rs, key=lambda r: -r["liquid"]), offset, limit)],
        note="Ordered cycle candidates. Liquid balance change may include unrelated movements.",
    )


def find_remaining_opportunities(
    trigger_signature: str = TRIGGER, min_net_lamports: int = 1
) -> dict[str, object]:
    """최초 순환 거래 후 실제 발생한 후속 거래만 집계. 미체결 가능 수익은 추정하지 않음."""
    t = transaction(trigger_signature)
    block_info(t["slot"])
    hits = following(t, select(t["slot"], t["slot"]))
    tail = [q for q in hits[1:] if q["liquid"] >= min_net_lamports]
    return dict(
        first=brief(hits[0]) if hits else None,
        subsequent=[brief(q) for q in tail],
        observed_subsequent_lamports=sum(r["liquid"] for r in tail),
        unfilled_opportunity=None,
    )


def measure_opportunity_frequency(
    mint: str = "", min_multiple: float = 5, start_slot: int | None = None, end_slot: int | None = None
) -> dict[str, object]:
    """측정 가능한 블록 기준 충격 빈도와 후속 양수 순환 거래 동반 비율. 일평균 외삽 금지."""
    rs = select(start_slot, end_slot, complete=True)
    slots = {r["slot"] for r in rs}
    events = list(shocks(rs, mint, min_multiple))
    groups = defaultdict(list)
    for r in rs:
        groups[r["slot"]].append(r)
    hits = sum(any(r["liquid"] > 0 for r in following(t, groups[t["slot"]])[1:]) for t, s in events)
    return dict(
        blocks_with_records=len(slots),
        numeric_span=max(slots) - min(slots) + 1 if slots else None,
        shock_events=len(events),
        shocks_per_observed_block=len(events) / len(slots) if slots else None,
        shocks_with_later_positive_cycle=hits,
        note="Selected sample of complete blocks and supported PumpSwap events only. No extrapolation.",
    )


def rank_candidate_pools(
    mint: str = "", start_slot: int | None = None, end_slot: int | None = None, limit: int = 20
) -> dict[str, object]:
    """과거 양수 순환 거래 동반 횟수와 독립 슬롯 수로 감시 후보 풀 순위 지정."""
    groups = defaultdict(list)
    for r in select(start_slot, end_slot, kind="cycle"):
        for s in r["swaps"]:
            if not mint or mint_id(mint) in s["mints"]:
                groups[s["pool"]].append((r, s))
    rows = [
        dict(
            pool=k,
            venue=items[0][1]["name"],
            cycles=len(items),
            positive_cycles=sum(r["liquid"] > 0 for r, s in items),
            positive_slots=len({r["slot"] for r, s in items if r["liquid"] > 0}),
        )
        for k, items in groups.items()
    ]
    return dict(
        pools=window(
            sorted(rows, key=lambda x: (-x["positive_slots"], -x["positive_cycles"])), 0, limit
        ),
        note="Repeated pools share cycles. This is a monitoring list, not a return estimate.",
    )


def backtest_strategy(
    trigger_signatures: list[str] | None = None,
    capital_lamports: int | None = None,
    lookback_slots: int = 10,
    min_payers: int = 2,
    delay_entries: int = 1,
    version: str = "extended",
    failure_budget_lamports: int = 0,
) -> dict[str, object]:
    """여러 사건을 같은 조건으로 재생. 사전 후보 포착과 사후 조건을 통과한 관측 거래를 별도 집계."""
    sigs = list(dict.fromkeys(trigger_signatures if trigger_signatures is not None else [TRIGGER]))
    if not 1 <= len(sigs) <= 50 or version not in ("v19", "extended") or failure_budget_lamports < 0:
        raise ValueError(
            "1..50 triggers, version v19 or extended and nonnegative failure budget required"
        )
    reports = [replay_slot(s, lookback_slots, capital_lamports, min_payers, delay_entries) for s in sigs]
    key = "v19_pass" if version == "v19" else "extended_candidate"
    rows = {
        x["signature"]: x
        for report in reports
        if report["full_lookback"]
        for x in report["routes"]
        if x[key]
    }
    keep = [
        r
        for r in rows.values()
        if not set(r["diagnostics"]).intersection(
            {
                "entry_too_early",
                "unknown_entry_order",
                "over_self_funding_budget",
                "unverified_exit_quote",
            }
        )
    ]
    total = sum(r["payer_liquid_delta_lamports"] for r in keep)
    return dict(
        version=version,
        events=len(reports),
        insufficient_history=sum(not r["full_lookback"] for r in reports),
        detected_unique_cycles=len(rows),
        observed_budget_order_quote_matches=len(keep),
        positive_matches=sum(r["payer_liquid_delta_lamports"] > 0 for r in keep),
        observed_total_lamports=total,
        hypothetical_after_failure_budget_lamports=total - failure_budget_lamports if keep else None,
        diagnoses=dict(
            Counter(code for report in reports for r in report["routes"] for code in r["diagnostics"])
        ),
        results=[
            {
                k: r[k]
                for k in (
                    "trigger",
                    "positive_source_pools",
                    "v19_detected",
                    "extended_detected",
                    "full_lookback",
                )
            }
            for r in reports
        ],
        caveat="Sums observed third-party changes, including losses, only after retrospective filters. Not simulated fills or attributable earnings.",
    )


def compare_strategy_versions(
    trigger_signatures: list[str] | None = None,
    capital_lamports: int | None = None,
    delay_entries: int = 1,
) -> dict[str, object]:
    """동일 사건에서 기존 v19와 금고 후보 확장 버전의 포착 및 필터 결과 비교."""
    return {
        v: backtest_strategy(
            trigger_signatures, capital_lamports, delay_entries=delay_entries, version=v
        )
        for v in ("v19", "extended")
    }


def calculate_break_even(
    success_net_lamports: int,
    failure_cost_lamports: int,
    attempts: int,
    sol_krw: float,
    fixed_krw: float = 0,
    success_probability: float | None = None,
) -> dict[str, object]:
    """성공 시 순액·실패비·고정비를 반영한 최소 성공 횟수 및 선택적 기대값 시나리오."""
    if (
        success_net_lamports <= 0
        or failure_cost_lamports < 0
        or attempts <= 0
        or sol_krw <= 0
        or fixed_krw < 0
        or success_probability is not None
        and not 0 <= success_probability <= 1
    ):
        raise ValueError("Invalid economics inputs")
    from decimal import Decimal as D

    fixed = D(str(fixed_krw)) * 10**9 / D(str(sol_krw))
    k = (fixed + failure_cost_lamports * attempts) / (success_net_lamports + failure_cost_lamports)
    p = success_probability
    return dict(
        required_successes=ceil(k),
        possible=ceil(k) <= attempts,
        minimum_probability=float(k / attempts),
        scenario_krw=None
        if p is None
        else (p * success_net_lamports - (1 - p) * failure_cost_lamports) * attempts * sol_krw / 10**9
        - fixed_krw,
        assumption="Constant conditional net per success and fee per failure. Probability is user-supplied.",
    )


def estimate_infrastructure(
    usd_krw: float,
    vps_usd: float,
    rpc_usd: float,
    stream_usd: float = 0,
    other_krw: float = 0,
    monthly_units: float = 0,
    included_units: float = 0,
    overage_usd_per_unit: float = 0,
    tax_rate: float = 0,
    setup_krw: float = 0,
    capital_krw: float = 0,
    monthly_budget_krw: float | None = None,
) -> dict[str, object]:
    """입력한 VPS·RPC·스트림 요금, 초과량, 세금 및 운용자금으로 월 비용과 첫 달 필요액 계산."""
    if usd_krw <= 0 or any(x is not None and (x < 0 or not isfinite(x)) for x in locals().values()):
        raise ValueError("Use nonnegative prices and positive FX")
    over = max(0, monthly_units - included_units) * overage_usd_per_unit
    monthly = ((vps_usd + rpc_usd + stream_usd + over) * usd_krw + other_krw) * (1 + tax_rate)
    return dict(
        overage_usd=over,
        monthly_krw=round(monthly),
        first_month_including_capital_krw=round(monthly + setup_krw + capital_krw),
        monthly_budget_remaining_krw=None
        if monthly_budget_krw is None
        else round(monthly_budget_krw - monthly),
        source="User inputs. Zero for an omitted cost is an assumption, not a provider quote.",
    )


def screen_replay_candidates(
    start_slot: int | None = None,
    end_slot: int | None = None,
    top_n: int = 20,
    capital_krw: int = 500000,
    monthly_budget_krw: int = 200000,
    sol_krw: float | None = None,
    monthly_cost_krw: int | None = None,
    min_multiple: float = 5,
    delay_entries: int = 1,
    lookback_slots: int = 10,
) -> dict[str, object]:
    """예산 예시 50만원·월 20만원으로 캐시 상위 지불자와 가격 급변 사건을 교차 분석. 가격 미입력 시 사건 시점 보관 시세 사용."""
    from .chain import detect_capital_source
    from .rpc import hourly_price

    if (
        not 1 <= top_n <= 100
        or min(capital_krw, monthly_budget_krw, monthly_cost_krw or 0) < 0
        or (sol_krw is not None and (not isfinite(sol_krw) or sol_krw <= 0))
    ):
        raise ValueError("Check prices, budget and top_n")
    if not 1 <= lookback_slots <= 100 or delay_entries < 0:
        raise ValueError("Invalid replay parameters")
    rs = select(start_slot, end_slot, complete=True)
    scores = Counter()
    for x in rs:
        if x["kind"] == "cycle":
            scores[x["payer"]] += x["liquid"]
    for x in rs:
        if x["kind"] == "failed" and x["payer"] in scores:
            scores[x["payer"]] -= x["fee"]
    top = dict(scores.most_common(top_n))
    results = []
    diagnostics = Counter()
    missing_prices = []
    processed = set()
    events = list(shocks(rs, "", min_multiple))
    if len(events) > 50:
        raise ValueError("More than 50 events, narrow slot window")
    for x, s in events:
        if x["sig"] in processed:
            continue
        processed.add(x["sig"])
        try:
            price = sol_krw or hourly_price(x["ts"])["krw"]
        except (ValueError, TypeError):
            price = None
            missing_prices.append(x["sig"])
        report = replay_slot(
            x["sig"],
            lookback_slots,
            int(capital_krw * 10**9 / price) if price else None,
            2,
            delay_entries,
        )
        for r in report["routes"]:
            if r["payer"] not in top:
                continue
            reasons = list(r["diagnostics"])
            if not report["full_lookback"]:
                reasons.append("incomplete_lookback")
            if not price:
                reasons.append("unknown_price")
            if monthly_cost_krw is None:
                reasons.append("monthly_cost_unknown")
            elif monthly_cost_krw > monthly_budget_krw:
                reasons.append("monthly_budget_exceeded")
            if any(t["asset"] == WSOL for t in detect_capital_source(r["signature"])["round_trips"]):
                reasons.append("external_funding_unverified")
            diagnostics.update(reasons)
            results.append(
                dict(
                    trigger=x["sig"],
                    signature=r["signature"],
                    payer=r["payer"],
                    index=r["index"],
                    sol_krw=price,
                    required_proxy_krw=ceil(r["self_funding_proxy_lamports"] * price / 1e9)
                    if price
                    else None,
                    v19_pass=r["v19_pass"],
                    extended_candidate=r["extended_candidate"],
                    unresolved_or_failed_checks=reasons,
                )
            )
    return dict(
        scope="Local complete blocks. Rank by cycle liquidity change less failure fees. No market-wide or future profit claim.",
        observed_blocks=len({r["slot"] for r in rs}),
        ranked_payers=top,
        shock_transactions=len(processed),
        capital_krw=capital_krw,
        monthly_budget_krw=monthly_budget_krw,
        monthly_cost_krw=monthly_cost_krw,
        unpriced=missing_prices,
        reviewed=len(results),
        diagnoses=dict(diagnostics),
        sample=results[:50],
    )
