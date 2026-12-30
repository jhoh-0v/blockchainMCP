"""Local batch and diagnostics entry points. Standard output is reserved for JSON or MCP."""

import argparse
import json
import sys
from pathlib import Path


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    cli = argparse.ArgumentParser(prog="python -m arb")
    sub = cli.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init").add_argument("--refresh", action="store_true")
    for name in ("serve", "tools", "status"):
        sub.add_parser(name)
    sub.add_parser("report").add_argument("--xlsx", action="store_true")
    p = sub.add_parser("call")
    p.add_argument("tool")
    p.add_argument("args", nargs="?", default="{}", help="JSON object or @path.json")
    p = sub.add_parser("import-block")
    p.add_argument("slot", type=int)
    p.add_argument("file", type=Path)
    p.add_argument("--entries", type=Path)
    p = sub.add_parser("collect")
    p.add_argument("start_slot", type=int)
    p.add_argument("end_slot", type=int)
    p = sub.add_parser("collect-wallet")
    p.add_argument("wallet")
    p.add_argument("--pages", type=int, default=1)
    p.add_argument("--size", type=int, default=20)
    p.add_argument("--before", default="")
    opts = cli.parse_args()
    from . import store

    if opts.cmd == "init":
        result = store.init(opts.refresh)
    elif opts.cmd == "status":
        result = store.status()
    elif opts.cmd == "serve":
        from .server import serve

        return serve()
    elif opts.cmd == "import-block":
        from .rpc import import_block

        result = import_block(opts.file, opts.slot, opts.entries)
    elif opts.cmd == "collect":
        from .rpc import sync_blocks

        if opts.start_slot > opts.end_slot:
            cli.error("start_slot > end_slot")
        for first in range(opts.start_slot, opts.end_slot + 1, 32):
            result = sync_blocks(first, min(32, opts.end_slot - first + 1))
            print(json.dumps(result), flush=True)
            if result["errors"]:
                raise SystemExit(1)
        return
    elif opts.cmd == "collect-wallet":
        from .rpc import sync_wallet

        cursor = opts.before
        for _ in range(opts.pages):
            res = sync_wallet(opts.wallet, opts.size, cursor)
            print(json.dumps(res), flush=True)
            if res["errors"]:
                raise SystemExit(1)
            cursor = res["next_before"]
            if res["end_of_history"]:
                break
        return
    elif opts.cmd == "report":
        from .report import export

        result = export()
        if opts.xlsx:
            from .workbook import write_workbook

            result["xlsx"] = write_workbook(Path(result["report"]).parent)
    else:
        from .server import TOOLS

        if opts.cmd == "tools":
            result = {name: fn.__doc__ for name, fn in TOOLS.items()}
        else:
            if opts.tool not in TOOLS:
                cli.error("Unknown tool")
            from pydantic import validate_call

            arg = opts.args
            if arg.startswith("@"):
                arg = Path(arg[1:]).read_text(encoding="utf-8-sig")
            result = validate_call(TOOLS[opts.tool])(**json.loads(arg))
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
