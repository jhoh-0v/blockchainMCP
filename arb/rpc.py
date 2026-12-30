"""Read-only network boundary. Endpoints come from process configuration, never from tool input."""

import gzip
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from base58 import b58decode

from . import address
from .decode import brief, decode
from .store import add_block, audit, block_info, connect, put_rows, transaction

logging.getLogger("httpx").setLevel(logging.WARNING)
READ = {"getSlot", "getBlock", "getTransaction", "getSignaturesForAddress"}
DEFAULT = "https://api.mainnet-beta.solana.com"


def check_id(value, size):
    if not value.isascii() or not value.isalnum() or len(value) > 90 or len(b58decode(value)) != size:
        raise ValueError("Expected a valid base58 address or signature")
    return value


def call(method, params, secondary=False):
    if method not in READ:
        raise ValueError("Read-only RPC methods only")
    url = os.getenv("SOLANA_SECONDARY_RPC_URL") if secondary else os.getenv("SOLANA_RPC_URL", DEFAULT)
    if not url:
        raise ValueError("Missing RPC configuration")
    err = "unavailable"
    headers = {}
    for attempt in range(3):
        try:
            resp = httpx.post(
                url,
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                headers=headers,
                timeout=20,
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("error"):
                err = f"RPC code {data['error'].get('code')}"
                if data["error"].get("code") not in (-32005, 429):
                    break
            elif "result" in data:
                return data["result"]
            else:
                err = "missing response"
        except httpx.HTTPStatusError as e:
            err = "HTTP " + str(e.response.status_code)
            if e.response.status_code not in (429, 500, 502, 503, 504):
                break
        except httpx.DecodingError:
            # Some public gateways mislabel already decompressed responses.
            headers = {"Accept-Encoding": "identity"}
            err = "unsupported response encoding"
        except (httpx.HTTPError, ValueError) as e:
            err = type(e).__name__
        if attempt < 2:
            time.sleep(0.5 * (2**attempt))
    raise ValueError(f"{method} failed ({err}). Check endpoint or rate limit. No credentials logged.")


def config():
    return dict(encoding="json", commitment="finalized", maxSupportedTransactionVersion=1)


def rpc_health() -> dict[str, object]:
    """설정된 RPC에 공개 getSlot 조회. 키와 URL은 반환하지 않음."""
    return dict(
        finalized_slot=call("getSlot", [{"commitment": "finalized"}]),
        secondary_configured=bool(os.getenv("SOLANA_SECONDARY_RPC_URL")),
    )


def sync_transaction(signature: str, cross_check: bool = False) -> dict[str, object]:
    """서명을 공개 RPC에서 읽어 캐시. 선택적으로 별도 RPC로 잔액과 수수료 대조."""
    check_id(signature, 64)
    try:
        local = transaction(signature)
    except ValueError:
        local = None
    if local and not cross_check:
        return {"source": "cache", **brief(local)}

    def fetch(secondary):
        raw = call("getTransaction", [signature, config()], secondary)
        if not raw:
            raise ValueError("RPC has no finalized transaction for this signature")
        row = decode(raw, raw["slot"], raw.get("transactionIndex"), raw.get("blockTime"))
        if row["sig"] != signature:
            raise ValueError("Signature mismatch")
        return row

    row = fetch(False)
    if cross_check:
        other = fetch(True)
        fields = ("slot", "sig", "payer", "fee", "native", "tokens", "success", "swaps")
        if any(row[k] != other[k] or local and row[k] != local[k] for k in fields):
            raise ValueError("RPC cross-check mismatch. Cache unchanged.")
    if not local:
        with connect(True) as c:
            put_rows(c, [row])
    return {"source": "RPC", "cross_checked": cross_check, **brief(local or row)}


def sync_blocks(start_slot: int, count: int = 1) -> dict[str, object]:
    """캐시에 없는 확정 슬롯을 순차적으로 수집. 한 요청에 최대 32개, 저장된 엔트리 보존."""
    if not 1 <= count <= 32 or start_slot < 0:
        raise ValueError("Use 1..32 slots")
    result = dict(cached=[], added=[], skipped_or_missing=[], errors=[])
    for slot in range(start_slot, start_slot + count):
        try:
            block_info(slot)
            result["cached"].append(slot)
            continue
        except ValueError:
            pass
        try:
            b = call("getBlock", [slot, config() | {"transactionDetails": "full", "rewards": False}])
            if b is None:
                result["skipped_or_missing"].append(slot)
                continue
            with connect(True) as c:
                prev = c.execute("select hash from blocks where slot=?", [b["parentSlot"]]).fetchone()
                if prev and prev[0] != b["previousBlockhash"]:
                    raise ValueError("Parent hash mismatch")
                add_block(c, slot, b, "RPC")
            result["added"].append(slot)
        except ValueError as e:
            result["errors"].append({"slot": slot, "message": str(e)})
            if "429" in str(e) or "HTTP" in str(e):
                break
    return result


def sync_wallet(wallet: str, limit: int = 10, before: str = "") -> dict[str, object]:
    """공개 주소의 최근 서명 한 페이지와 거래 상세를 동기화. before로 이어서 조회."""
    w = check_id(address(wallet), 32)
    if not 1 <= limit <= 100:
        raise ValueError("Use 1..100")
    opts = dict(limit=limit, commitment="finalized")
    if before:
        opts["before"] = check_id(before, 64)
    page = call("getSignaturesForAddress", [w, opts])
    failures = []
    processed = []
    for item in page:
        try:
            processed.append(sync_transaction(item["signature"])["signature"])
        except ValueError as e:
            failures.append(dict(signature=item["signature"], reason=str(e)))
            break
    return dict(
        requested_wallet=w,
        indexed=len(processed),
        errors=failures,
        next_before=processed[-1] if processed else before,
        end_of_history=len(page) < limit and not failures,
    )


def hourly_price(timestamp: int, asset: str = "SOL", allow_network: bool = False) -> dict[str, object]:
    """정수 Unix 시간으로 보관 시세 조회. 선택한 경우 누락된 시간은 업비트 원화 60분봉에서 조회."""
    symbol = asset.upper()
    if symbol not in ("SOL", "USDC", "USDT", "USDG") or timestamp < 0:
        raise ValueError("Unsupported asset/time")
    hour = timestamp // 3600 * 3600
    with connect() as c:
        try:
            cached = audit(c, "hourly")
        except ValueError:
            cached = []
    for row in cached:
        if int(row["ts"]) == hour:
            return dict(
                hour_utc=hour,
                symbol=symbol,
                krw=float(row[symbol.lower()]),
                source="Mriya audit hourly.csv",
                gap_hours=int(row[symbol.lower() + "_gap_h"]),
            )
    if not allow_network:
        raise ValueError("Hour not in archive. Use allow_network=true for public candle lookup.")
    to = datetime.fromtimestamp(hour + 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    res = httpx.get(
        "https://api.upbit.com/v1/candles/minutes/60",
        params={"market": "KRW-" + symbol, "to": to, "count": 1},
        timeout=12,
    )
    res.raise_for_status()
    candles = res.json()
    if (
        not candles
        or int(
            datetime.fromisoformat(candles[0]["candle_date_time_utc"])
            .replace(tzinfo=timezone.utc)
            .timestamp()
        )
        != hour
    ):
        raise ValueError("Exact hour unavailable")
    c = candles[0]
    if not c["candle_acc_trade_volume"]:
        raise ValueError("No volume in this hour")
    return dict(
        hour_utc=hour,
        symbol=symbol,
        krw=c["candle_acc_trade_price"] / c["candle_acc_trade_volume"],
        source="Upbit 60m VWAP",
    )


def import_block(path: Path, slot: int, entry_csv: Path | None = None):
    """CLI only. Entry CSV columns entry, indices (space separated), optional tx_count and entry_cid_hex."""
    import csv

    data = path.read_bytes()
    b = json.loads(gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data)
    b = b.get("result", b)
    entries = None
    if entry_csv:
        with entry_csv.open(encoding="utf-8-sig", newline="") as f:
            entries = list(csv.DictReader(f))
        if [int(x["entry"]) for x in entries] != list(range(len(entries))) or [
            int(i) for x in entries for i in x["indices"].split()
        ] != list(range(len(b["transactions"]))):
            raise ValueError("Entry map must exactly cover the block in order")
    with connect(True) as c:
        if c.execute("select count(*) from blocks where slot=?", [slot]).fetchone()[0]:
            raise ValueError("Already indexed. Refusing to replace an existing block.")
        add_block(c, slot, b, "local JSON", entries)
        if entries:
            c.execute("insert into audit values (?,?)", [f"entries_{slot}", json.dumps(entries)])
    return block_info(slot)
