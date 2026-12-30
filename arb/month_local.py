"""Summarize cached block subsets locally. No RPC or downloading."""

from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

import orjson
import zstandard

from . import MRIYA
from .month_car import DIR, all_cases, get, path_for
from .month_decode import record

D = DIR / "local"
D.mkdir(exist_ok=True)


def run_slot(sl):
    dst = D / f"{sl}.zst"
    if dst.exists():
        return
    rows = []
    blocks = []
    zd = zstandard.ZstdDecompressor()
    for mode in ["pre", "at"]:
        if not path_for(sl, mode).exists():
            continue
        for b in get(sl, mode)["blocks"]:
            blocks.append([b["slot"], b["parent"]])
            for item in b["txs"]:
                # During the lookback we only need swaps and candidate vault references.
                x = record(b, item, zd)
                if x is None:
                    continue
                if x["payer"] == MRIYA and mode == "at":
                    rows.append(x)
                elif x["swaps"] or x["vaults"]:
                    rows.append(
                        {
                            k: x[k]
                            for k in [
                                "slot",
                                "index",
                                "entry",
                                "sig",
                                "payer",
                                "swaps",
                                "vaults",
                                "kind",
                                "liquid",
                                "fee",
                                "native",
                                "transfers",
                            ]
                        }
                    )
    dst.write_bytes(zstandard.ZstdCompressor(1).compress(orjson.dumps([blocks, rows])))


def load_slot(sl):
    return orjson.loads(zstandard.ZstdDecompressor().decompress((D / f"{sl}.zst").read_bytes()))


if __name__ == "__main__":
    slots = sorted({t["slot"] for t in all_cases().values() if path_for(t["slot"], "at").exists()})
    print(datetime.now(), len(slots), flush=True)
    with ProcessPoolExecutor(5) as pool:
        for j, _ in enumerate(pool.map(run_slot, slots, chunksize=3)):
            if j % 100 == 0:
                print(datetime.now(), j, flush=True)
    print(datetime.now(), "done")
