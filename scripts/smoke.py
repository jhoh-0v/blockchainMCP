"""Invoke every analytic tool via stdio, not by importing the functions into a test."""

import asyncio
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
ARGS = {
    "calculate_break_even": dict(
        success_net_lamports=20000, failure_cost_lamports=5000, attempts=100, sol_krw=80000
    ),
    "estimate_infrastructure": dict(usd_krw=1330, vps_usd=42, rpc_usd=49),
    "simulate_cpmm": dict(input_atoms=100, reserves=[[10000, 20000], [10000, 8000]], fees_bps=[30, 30]),
    "hourly_price": dict(timestamp=1797286837),
}


async def smoke():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-X", "utf8", str(ROOT / "server.py")],
        cwd=str(ROOT.parent),
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            print("listed", len(tools), flush=True)
            names = {x.name for x in tools}
            assert len(names) == len(tools) and len(names) >= 40
            assert len((await session.list_resources()).resources) == 1
            assert len((await session.list_prompts()).prompts) == 1
            assert (await session.read_resource("solana://research/coverage")).contents
            checked = 0
            for name in sorted(names - {"sync_wallet", "sync_transaction", "sync_blocks", "rpc_health"}):
                result = await session.call_tool(name, ARGS.get(name, {}))
                if result.isError or result.structuredContent is None:
                    raise AssertionError((name, result.content[:1]))
                checked += 1
                print("ok", name, flush=True)
            bad = await session.call_tool("analyze_wallet_pnl", dict(withdrawal_share=2))
            assert bad.isError
            print("verified", checked, "offline tools, resource, prompt list, invalid input", flush=True)


if __name__ == "__main__":
    asyncio.run(smoke())
