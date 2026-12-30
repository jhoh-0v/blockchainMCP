"""Optional public RPC smoke test. Uses an isolated cache and a small fixed number of requests."""

import asyncio
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def test_live(td):
    from arb import MRIYA, SLOT, TARGET

    cfg = StdioServerParameters(
        command=sys.executable,
        args=["-X", "utf8", str(ROOT / "server.py")],
        env={**os.environ, "ARB_DATA": td},
    )
    async with stdio_client(cfg) as (r, w):
        async with ClientSession(r, w) as client:
            await client.initialize()

            async def run(name, **kwargs):
                q = await client.call_tool(name, kwargs)
                if q.isError:
                    raise RuntimeError(q.content[0].text)
                print(name, "ok", flush=True)
                return q.structuredContent

            assert (await run("rpc_health"))["finalized_slot"] >= SLOT
            tx = await run("sync_transaction", signature=TARGET)
            assert tx["payer_liquid_delta_lamports"] == 476903791474
            result = await run("sync_blocks", start_slot=SLOT)
            assert result["added"] == [SLOT], result
            assert (await run("analyze_slot", slot=SLOT))["transactions"] == 350
            assert (await run("decode_transaction", signature=TARGET))["index"] == 11
            nxt = await run("sync_wallet", wallet=MRIYA, limit=1)
            assert nxt["indexed"] == 1, nxt
            print("4 public network tools passed in temporary database")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        os.environ["ARB_DATA"] = td
        from arb import store

        store.init()
        asyncio.run(test_live(td))
