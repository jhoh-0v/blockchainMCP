"""Build a reproducible Korean report and structured companion directly from indexed evidence."""

import json

from . import ROOT, SLOT, TARGET, TRIGGER
from .chain import analyze_execution_cost, analyze_retry_pattern, find_trigger_transaction
from .replay import replay_slot, simulate_arbitrage
from .wallet import analyze_wallet_pnl, detect_withdrawal_pattern, trace_fund_flow


def export():
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    case = replay_slot()
    pnl = analyze_wallet_pnl()
    trigger = find_trigger_transaction()["candidate"]
    attempts = analyze_retry_pattern()
    flow = trace_fund_flow(limit=2)
    costs = analyze_execution_cost()
    swap = simulate_arbitrage()
    pattern = detect_withdrawal_pattern()
    scenarios = [analyze_wallet_pnl(withdrawal_share=x) for x in (0, 0.5, 1)]
    (out / "evidence.json").write_text(
        json.dumps(
            dict(
                replay=case,
                monthly=pnl,
                trigger=trigger,
                retries=attempts,
                transfers=flow,
                costs=costs,
                exit_quote=swap,
                withdrawals=pattern,
            ),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf8",
    )
    lines = [
        "# HAMX 거래 재생과 Mriya 월간 대조",
        "",
        f"사건 직전 {case['prior_transactions']:,}건에서 B형은 잔액이 증가했던 매수 풀 {case['positive_source_pools']}개 중 {case['v19_detected']}개를 찾았다. 금고 후보를 포함하면 {case['extended_detected']}개가 관찰됐다. 사전 포착만으로 체결을 보장할 수 없으며 단일 사건이다.",
        "",
        f"## 슬롯 {SLOT}의 거래 순서",
        "",
        f"[원인 후보](https://solscan.io/tx/{TRIGGER})와 [Mriya 거래](https://solscan.io/tx/{TARGET})는 같은 엔트리에 기록됐다. PumpSwap 유효 가격은 약 {trigger['effective_multiple']:.2f}배로 움직였다. 경매 참여나 입찰 기록은 공개 자료로 확정되지 않았다.",
        "",
        "| 순번 | 엔트리 | 매수 경로 | 기존 B형 | 금고 포함 | SOL·WSOL 변화량 |",
        "|---:|---:|---|:---:|:---:|---:|",
    ]
    for x in case["routes"]:
        tag = {"dlmm": "DLMM", "pro": "DLMM Pro", "damm": "DAMM v2"}.get(x["venues"][0], x["venues"][0])
        lines.append(
            f"| [{x['index']}](https://solscan.io/tx/{x['signature']}) | {x['entry']} | {tag} | {'포착' if x['v19_pass'] else '누락'} | {'포착' if x['extended_candidate'] else '누락'} | {x['payer_liquid_delta_lamports'] / 1e9:+.9f} |"
        )
    lines += [
        "",
        f"11번은 관측된 매수액 {swap['input_lamports'] / 1e9:.9f} SOL과 매도 재계산액 {swap['sale_lamports'] / 1e9:.9f} SOL의 차이에서 수수료 {costs['total_network_lamports'] / 1e9:.9f} SOL을 한 번 차감했다. 매도액은 원장과 일치한다. DLMM의 매수량을 바꿀 때의 호가는 별도 검증이 필요하다.",
        "",
        f"18번 지불자가 앞서 같은 민트를 참조했다가 실패한 거래는 {attempts['failed']}건이다. 총 수수료는 {attempts['failure_cost_lamports']:,} lamports다.",
        "",
        "## 월간 송금 귀속 가정별 결과",
        "",
        f"한국 시간 {pnl['series'][0]['day']}부터 {pnl['series'][-1]['day']}까지 고유 서명 {pnl['signatures']:,}건을 집계했다. 실패 {pnl['failed_signatures']:,}건을 포함한다. 전체 서명에 대한 개별 손익 분류 자료는 없다.",
        "",
        f"중간 주소로의 송금 {flow['deposits']}건이 후속 송금 {flow['forwarded_groups']}건으로 묶였다. 전송 간격 중앙값은 {flow['median_lag_seconds']}초다. SOL과 WSOL 잔액이 함께 보인 {pattern['observable_post_balances']}건 중 {pattern['within_tolerance']}건은 송금 후 {pattern['median_rounded_sol']:,} SOL에서 ±0.01 SOL 이내였다.",
        "",
        "| 인출 귀속률 | 기간 추정 운용손익 | 일평균 |",
        "|---:|---:|---:|",
    ]
    for s in scenarios:
        lines.append(
            f"| {s['withdrawal_share']:.0%} | {s['estimate_krw']:,}원 | {s['average_day_krw']:,}원 |"
        )
    lines += [
        "",
        "송금액에 해당 시간의 보관 시세와 귀속률을 적용하고 일별 수량 변화 평가액을 합산했다. 다른 원금 유입, 비공개 배분, 인프라 비용, 세금은 확인되지 않는다. 개인의 확정 수익이나 미래 수익으로 해석할 수 없다.",
        "",
        "원본은 공유 대화의 HAMX_replay.zip과 Mriya_audit.zip이다. [계산 결과 JSON](evidence.json)에 거래별 근거와 일별 집계를 담았다.",
    ]
    (out / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    return dict(report=str(out / "analysis.md"), data=str(out / "evidence.json"))
