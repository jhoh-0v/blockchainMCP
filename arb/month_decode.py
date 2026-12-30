"""Decode public Old Faithful transactions to the same input as the MCP's RPC decoder."""

import struct
from functools import lru_cache

import zstandard
from based58 import b58encode
from google.protobuf import descriptor_pb2 as spec
from google.protobuf import descriptor_pool, message_factory

from .decode import decode
from .month_car import get


def descriptor():
    fd = spec.FileDescriptorProto(name="solana_research.proto", syntax="proto3")

    def msg(name, defs):
        m = fd.message_type.add(name=name)
        for no, n, t, repeat in defs:
            f = m.field.add(
                number=no, name=n, label=3 if repeat else 1, type=11 if isinstance(t, str) else t
            )
            if isinstance(t, str):
                f.type_name = "." + t

    msg("Amount", [(2, "decimals", 13, 0), (3, "amount", 9, 0)])
    msg("Token", [(1, "idx", 13, 0), (2, "mint", 9, 0), (3, "amt", "Amount", 0), (4, "owner", 9, 0)])
    msg(
        "Instruction", [(1, "prog", 13, 0), (2, "accts", 12, 0), (3, "data", 12, 0), (4, "depth", 13, 0)]
    )
    msg("Inner", [(1, "idx", 13, 0), (2, "ix", "Instruction", 1)])
    msg(
        "Meta",
        [
            (1, "error", 12, 0),
            (2, "fee", 4, 0),
            (3, "pre", 4, 1),
            (4, "post", 4, 1),
            (5, "inner", "Inner", 1),
            (7, "before", "Token", 1),
            (8, "after", "Token", 1),
            (12, "writable", 12, 1),
            (13, "readonly", 12, 1),
            (16, "cu", 4, 0),
        ],
    )
    return message_factory.GetMessageClass(
        descriptor_pool.DescriptorPool().Add(fd).message_types_by_name["Meta"]
    )


Meta = descriptor()


@lru_cache(maxsize=80000)
def key(b):
    return b58encode(b).decode()


def ix(prog, accts, data, depth=1):
    return dict(programIdIndex=prog, accounts=list(accts), data=data, stackHeight=depth)


def amt(v):
    return dict(
        accountIndex=v.idx,
        mint=v.mint,
        owner=v.owner,
        uiTokenAmount=dict(amount=v.amt.amount, decimals=v.amt.decimals),
    )


def wire_decode(w):
    pos = 0

    def take(size):
        nonlocal pos
        a = pos
        pos += size
        if pos > len(w):
            raise ValueError("truncated")
        return w[a:pos]

    def short():
        out = 0
        for j in range(3):
            k = take(1)[0]
            out |= (k & 127) << (j * 7)
            if k < 128:
                return out
        raise ValueError("bad short")

    cfg = {}
    if w[0] == 129:
        _, ns, _, _, mask, _, ni, nkeys = struct.unpack("<BBBBI32sBB", take(42))
        keys = [key(take(32)) for _ in range(nkeys)]
        for bit, k, size in [
            (1, "priorityFee", 8),
            (4, "computeUnitLimit", 4),
            (8, "loadedAccountsDataSizeLimit", 4),
            (16, "heapSize", 4),
        ]:
            if mask & bit:
                cfg[k] = int.from_bytes(take(size), "little")
        headers = [struct.unpack("<BBH", take(4)) for _ in range(ni)]
        ixs = [ix(prog, take(n), take(m)) for prog, n, m in headers]
        sig = key(take(64 * ns)[:64])
    else:
        sig = key(take(64 * short())[:64])
        is_v0 = w[pos] == 128
        if is_v0:
            take(1)
        take(3)
        keys = [key(take(32)) for _ in range(short())]
        take(32)
        ixs = [ix(take(1)[0], take(short()), take(short())) for _ in range(short())]
        if is_v0:
            for _ in range(short()):
                take(32)
                take(short())
                take(short())
    if pos != len(w):
        raise ValueError("extra bytes")
    return dict(
        signatures=[sig], message=dict(accountKeys=keys, instructions=ixs, transactionConfig=cfg)
    )


def record(b, row, zd, filter_mints=None, force=None):
    i, j, w, pack = row
    raw = zd.decompress(pack, max_output_size=20000000)
    m = Meta.FromString(raw)
    if m.error:
        return
    if (
        filter_mints
        and not any(x.mint in filter_mints for x in m.before)
        and not any(x.mint in filter_mints for x in m.after)
        and (force is None or i != force)
    ):
        return
    tx = wire_decode(w)
    meta = dict(
        err=None,
        preBalances=list(m.pre),
        postBalances=list(m.post),
        fee=m.fee,
        loadedAddresses={
            "writable": [key(k) for k in m.writable],
            "readonly": [key(k) for k in m.readonly],
        },
        innerInstructions=[
            dict(index=t.idx, instructions=[ix(x.prog, x.accts, x.data, x.depth) for x in t.ix])
            for t in m.inner
        ],
        preTokenBalances=[amt(x) for x in m.before],
        postTokenBalances=[amt(x) for x in m.after],
        computeUnitsConsumed=m.cu,
    )
    return decode(dict(transaction=tx, meta=meta), b["slot"], i, b["ts"], j)


def records(sl, mode="at", mints=None):
    group = get(sl, mode)
    zd = zstandard.ZstdDecompressor()
    for b in group["blocks"]:
        for row in b["txs"]:
            x = record(b, row, zd, mints)
            if x:
                yield x
