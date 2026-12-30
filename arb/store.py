"""Small embedded cache. A block replaces partial records only after its entire decode succeeds."""

import csv
import gzip
import hashlib
import io
import json
import tempfile
import threading
import zipfile
from contextlib import contextmanager
from pathlib import Path

import duckdb

from . import DATA, SLOT
from .decode import decode

DB = DATA / "research.duckdb"
LOCK = threading.RLock()
SCHEMA = """
CREATE TABLE IF NOT EXISTS blocks(slot BIGINT PRIMARY KEY, ts BIGINT, hash VARCHAR, parent BIGINT, tx_count INTEGER, entries INTEGER, source VARCHAR);
CREATE TABLE IF NOT EXISTS tx(sig VARCHAR PRIMARY KEY, slot BIGINT, idx INTEGER, payer VARCHAR, kind VARCHAR, ts BIGINT, doc VARCHAR);
CREATE TABLE IF NOT EXISTS audit(name VARCHAR PRIMARY KEY, doc VARCHAR);
CREATE TABLE IF NOT EXISTS signatures(slot BIGINT, idx INTEGER, sig VARCHAR, ts BIGINT, ok BOOLEAN);
"""


@contextmanager
def connect(write=False, db=None):
    path = db or DB
    with LOCK:
        if not path.exists() and not write:
            raise ValueError("Initialize the local database with python -m arb init")
        path.parent.mkdir(parents=True, exist_ok=True)
        with duckdb.connect(str(path), read_only=not write, config={"threads": 2}) as c:
            if write:
                c.execute(SCHEMA)
            yield c


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def rows(z, name):
    return list(csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig"), newline=None)))


def verify(z):
    manifest = z.read("SHA256SUMS").decode().splitlines()
    for line in manifest:
        sha, name = line.split("  ", 1)
        if hashlib.sha256(z.read(name)).hexdigest() != sha:
            raise ValueError(f"Checksum mismatch {name}")
    return len(manifest)


def put_rows(c, records, slot=None):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "records.csv"
        with p.open("w", encoding="utf8", newline="") as f:
            w = csv.writer(f)
            for r in records:
                w.writerow((r["sig"], r["slot"], r["index"], r["payer"], r["kind"], r["ts"], encode(r)))
        if slot is not None:
            c.execute("delete from tx where slot=?", [slot])
        if not p.stat().st_size:
            return
        c.execute(
            """insert into tx select * from read_csv(?,header=false,columns={'sig':'VARCHAR','slot':'BIGINT','idx':'INTEGER','payer':'VARCHAR','kind':'VARCHAR','ts':'BIGINT','doc':'VARCHAR'},auto_detect=false,delim=',',quote='"',escape='"') on conflict do nothing""",
            [str(p)],
        )


def add_block(c, slot, b, source, entries=None, order=None):
    txs = b["transactions"]
    if order is not None and [x["transaction"]["signatures"][0] for x in txs] != [
        x["signature"] for x in order
    ]:
        raise ValueError("Block order disagrees with archive")
    if entries is not None and sorted(int(n) for row in entries for n in row["indices"].split()) != list(
        range(len(txs))
    ):
        raise ValueError("Invalid entry coverage")
    positions = {int(n): int(row["entry"]) for row in entries or [] for n in row["indices"].split()}
    if order and [positions[i] for i in range(len(txs))] != [int(x["entry"]) for x in order]:
        raise ValueError("Entry mismatch")
    c.execute("begin")
    try:
        records = (decode(t, slot, i, b.get("blockTime"), positions.get(i)) for i, t in enumerate(txs))
        put_rows(c, records, slot)
        if c.execute("select count(*) from tx where slot=?", [slot]).fetchone()[0] != len(txs):
            raise ValueError("Duplicate signatures")
        c.execute(
            "insert or replace into blocks values (?,?,?,?,?,?,?)",
            [
                slot,
                b.get("blockTime"),
                b["blockhash"],
                b["parentSlot"],
                len(txs),
                len(entries) if entries else None,
                source,
            ],
        )
        c.execute("commit")
    except BaseException:
        c.execute("rollback")
        raise


def audit(c, name):
    row = c.execute("select doc from audit where name=?", [name]).fetchone()
    if not row:
        raise ValueError(f"Archive data missing: {name}")
    return json.loads(row[0])


def ingest_audit(c, z):
    for name in ("ledger", "links", "daily", "hourly", "boundaries", "labels", "coverage"):
        c.execute("insert or replace into audit values (?,?)", [name, encode(rows(z, name + ".csv"))])
    start = int(audit(c, "hourly")[0]["ts"])
    end = start + len(audit(c, "daily")) * 86400
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "signatures.csv"
        with p.open("w", encoding="ascii", newline="") as f:
            w = csv.writer(f)
            for path in sorted(z.namelist()):
                if not (path.startswith("all/") and path.endswith(".gz")):
                    continue
                for r in json.loads(gzip.decompress(z.read(path))):
                    if start <= r["blockTime"] < end:
                        if r["confirmationStatus"] != "finalized":
                            raise ValueError("Unfinalized record in archive")
                        w.writerow(
                            (
                                r["slot"],
                                r["transactionIndex"],
                                r["signature"],
                                r["blockTime"],
                                r["err"] is None,
                            )
                        )
        c.execute("delete from signatures")
        c.execute(
            """insert into signatures select distinct * from read_csv(?,header=false,columns={'slot':'BIGINT','idx':'INTEGER','sig':'VARCHAR','ts':'BIGINT','ok':'BOOLEAN'}) order by slot,idx""",
            [str(p)],
        )
        n, distinct, ok = c.execute(
            "select count(*),count(distinct sig),countif(ok) from signatures"
        ).fetchone()
        if n != distinct or (n, ok) != tuple(
            sum(int(r[k]) for r in audit(c, "daily")) for k in ("signatures", "ok")
        ):
            raise ValueError("Signature totals disagree with daily ledger")
        return {"unique": n, "ok": ok, "failed": n - ok}


def init(rebuild=False):
    DATA.mkdir(exist_ok=True, parents=True)
    if DB.exists() and not rebuild:
        return status()
    from uuid import uuid4

    tmp = DB.with_name(f"build-{uuid4().hex}.duckdb")
    report = {}
    try:
        with connect(True, tmp) as c:
            if DB.exists():
                # retain any locally indexed RPC blocks and standalone records on archive refresh
                c.execute("ATTACH '" + str(DB).replace("'", "''") + "' AS old_cache (READ_ONLY)")
                c.execute("insert into blocks select * from old_cache.blocks")
                c.execute("insert into tx select * from old_cache.tx")
                c.execute(
                    "insert into audit select * from old_cache.audit where starts_with(name,'entries_')"
                )
                c.execute("detach old_cache")
            h = DATA / "HAMX_replay.zip"
            if h.exists():
                with zipfile.ZipFile(h) as z:
                    report["hamx_hashes"] = verify(z)
                    last = None
                    for slot in range(SLOT - 10, SLOT + 2):
                        b = json.loads(gzip.decompress(z.read(f"block/{slot}.gz")))
                        if last and (b["previousBlockhash"] != last or b["parentSlot"] != slot - 1):
                            raise ValueError("Broken block chain")
                        last = b["blockhash"]
                        opts = (
                            (rows(z, "order/entries.csv"), rows(z, "order/slot_order.csv"))
                            if slot == SLOT
                            else ()
                        )
                        add_block(c, slot, b, "HAMX_replay.zip", *opts)
                    c.execute(
                        "insert into audit values (?,?)",
                        ["entries", encode(rows(z, "order/entries.csv"))],
                    )
            m = DATA / "Mriya_audit.zip"
            if m.exists():
                with zipfile.ZipFile(m) as z:
                    report["mriya_hashes"] = verify(z)
                    report["monthly"] = ingest_audit(c, z)
            c.execute("insert into audit values (?,?)", ["manifest", encode(report)])
        tmp.replace(DB)
    finally:
        tmp.unlink(missing_ok=True)
    return status()


def status():
    with connect() as c:
        b = c.execute(
            "select count(*),min(slot),max(slot),sum(tx_count),count(entries) from blocks"
        ).fetchone()
        return dict(
            complete_blocks=b[0],
            earliest_slot=b[1],
            latest_slot=b[2],
            block_transactions=b[3] or 0,
            slots_with_entries=b[4],
            indexed_transactions=c.execute("select count(*) from tx").fetchone()[0],
            evidence=audit(c, "manifest"),
            notice="Monthly signatures are not fully decoded transactions. Block samples can have gaps.",
        )


def transaction(sig):
    with connect() as c:
        row = c.execute("select doc from tx where sig=?", [sig]).fetchone()
    if not row:
        raise ValueError("No decoded transaction. Run sync_transaction with this signature first.")
    return json.loads(row[0])


def select(
    start=None, end=None, payer=None, kind=None, first_ts=None, last_ts=None, limit=50000, complete=False
):
    if start is not None and end is not None and start > end:
        raise ValueError("Reversed slot range")
    args = []
    terms = []
    for field, x in [
        ("slot>=", start),
        ("slot<=", end),
        ("payer=", payer),
        ("kind=", kind),
        ("ts>=", first_ts),
        ("ts<", last_ts),
    ]:
        if x is not None:
            args.append(x)
            terms.append(field + "?")
    if complete:
        terms.append("slot in (select slot from blocks)")
    sql = (
        "select doc from tx"
        + (" where " + " and ".join(terms) if terms else "")
        + " order by slot,idx nulls last,sig limit ?"
    )
    with connect() as c:
        records = c.execute(sql, [*args, limit + 1]).fetchall()
    if len(records) > limit:
        raise ValueError(f"Over {limit} rows. Narrow the requested range.")
    return [json.loads(r[0]) for r in records]


def block_info(slot):
    with connect() as c:
        row = c.execute("select * from blocks where slot=?", [slot]).fetchone()
    if not row:
        raise ValueError("Complete block not available. Use sync_blocks first.")
    return dict(zip(["slot", "ts", "blockhash", "parent", "transactions", "entries", "source"], row))
