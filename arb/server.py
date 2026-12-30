"""One explicit registry shared by FastMCP, CLI and protocol smoke tests."""

import logging

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from . import chain as c
from . import replay as r
from . import rpc, store
from . import wallet as w

logging.getLogger("httpx").setLevel(logging.WARNING)


def dataset_status() -> dict[str, object]:
    """로컬 블록, 거래 상세, 엔트리, 별도 월간 서명의 범위 확인. 분석 전에 호출 권장."""
    return store.status()


NETWORK = [rpc.rpc_health, rpc.sync_transaction, rpc.sync_blocks, rpc.sync_wallet, rpc.hourly_price]
FUNCTIONS = [
    dataset_status,
    w.analyze_wallet_pnl,
    w.trace_fund_flow,
    w.classify_transactions,
    w.get_wallet_statistics,
    w.detect_withdrawal_pattern,
    w.list_signatures,
    c.decode_transaction,
    c.find_trigger_transaction,
    c.analyze_slot,
    c.analyze_entry_order,
    c.reconstruct_pool_state,
    c.find_competing_bots,
    c.analyze_execution_cost,
    c.detect_bot_strategy,
    c.analyze_retry_pattern,
    c.analyze_program_usage,
    c.analyze_fee_strategy,
    c.compare_bots,
    c.detect_capital_source,
    c.rank_bots,
    r.replay_slot,
    r.discover_pools,
    r.simulate_arbitrage,
    r.simulate_cpmm,
    r.backtest_strategy,
    r.compare_strategy_versions,
    r.diagnose_missed_opportunity,
    r.find_price_shocks,
    r.find_arbitrage_events,
    r.find_remaining_opportunities,
    r.rank_candidate_pools,
    r.measure_opportunity_frequency,
    r.calculate_break_even,
    r.estimate_infrastructure,
    r.screen_replay_candidates,
    *NETWORK,
]
TOOLS = {fn.__name__: fn for fn in FUNCTIONS}
mcp = FastMCP(
    "Solana Research",
    instructions=(
        "Call dataset_status first. Defaults are the supplied HAMX and Mriya archive. Dates are [start,end) KST. "
        "All raw SOL amounts are integer lamports. Public RPC sync only, no trading. "
        "Distinguish observed changes, estimates, sampled data, and executable fills. Never extrapolate the selected sample."
    ),
)
for fn in FUNCTIONS:
    mcp.add_tool(
        fn,
        annotations=ToolAnnotations(
            readOnlyHint=not fn.__name__.startswith("sync_"),
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=fn in NETWORK,
        ),
    )


@mcp.resource("solana://research/coverage")
def coverage() -> str:
    """Cached data coverage."""
    return store.encode(dataset_status())


@mcp.prompt()
def investigate(signature: str) -> str:
    """거래 서명에서 시작해 비용과 경쟁 경로, B형 누락 원인을 조사."""
    from .rpc import check_id

    check_id(signature, 64)
    return f"dataset_status부터 확인하고 {signature} 거래의 손익, 원인 후보와 실행 순서를 확인해 줘. 원인 거래를 찾으면 find_competing_bots와 replay_slot으로 경쟁 경로와 후보 누락을 조사해 줘. 확인된 사실과 가설을 나눠 줘."


def serve():
    mcp.run(transport="stdio")
