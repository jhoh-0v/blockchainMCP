import json

import httpx
import pytest

from arb import TARGET, rpc, store


def test_reject_secret_leaks_and_unexpected_methods(monkeypatch):
    url = "https://example.invalid/?api-key=private_dummy"
    monkeypatch.setenv("SOLANA_RPC_URL", url)

    def post(url, **kw):
        return httpx.Response(401, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(ValueError) as error:
        rpc.rpc_health()
    assert "401" in str(error.value) and "private_dummy" not in str(error.value)


def test_retry_gateway_encoding(monkeypatch):
    history = []

    def post(url, **kw):
        history.append(kw["headers"])
        if len(history) == 1:
            raise httpx.DecodingError("invalid encoding")
        return httpx.Response(200, json={"result": 123}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(rpc.time, "sleep", lambda _: None)
    assert rpc.rpc_health()["finalized_slot"] == 123
    assert history == [{}, {"Accept-Encoding": "identity"}]


def test_import_entries(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", tmp_path / "local.duckdb")
    monkeypatch.setattr(store, "DATA", tmp_path)
    store.init()
    rec = {
        "transaction": {"message": {"accountKeys": ["a"], "instructions": []}, "signatures": [TARGET]},
        "meta": {"preBalances": [10000], "postBalances": [5000], "err": None, "fee": 5000},
    }
    p = tmp_path / "block.json"
    p.write_text(json.dumps({"blockhash": "abc", "parentSlot": 16, "transactions": [rec]}))
    csv = tmp_path / "entry.csv"
    csv.write_text("entry,indices\n0,0\n1,\n")
    rpc.import_block(p, 17, csv)
    from arb.chain import analyze_entry_order

    assert analyze_entry_order(17, 0)["transactions"][0]["signature"] == TARGET
    assert not analyze_entry_order(17, 1)["transactions"]
    with pytest.raises(ValueError):
        rpc.import_block(p, 17, csv)
    csv.write_text("entry,indices\n0,1\n")
    with pytest.raises(ValueError):
        rpc.import_block(p, 18, csv)


def test_cross_check_does_not_write_mismatch(monkeypatch):
    monkeypatch.setattr(rpc, "transaction", lambda _: None)

    def mock_call(_, params, secondary):
        return {
            "slot": 21,
            "transaction": {
                "message": {"accountKeys": ["a"], "instructions": []},
                "signatures": [TARGET],
            },
            "meta": {
                "preBalances": [10000],
                "postBalances": [5000 + int(secondary)],
                "err": None,
                "fee": 5000,
            },
        }

    monkeypatch.setattr(rpc, "call", mock_call)
    monkeypatch.setattr(rpc, "put_rows", lambda *args: pytest.fail("cache modified on disagreement"))
    with pytest.raises(ValueError, match="mismatch"):
        rpc.sync_transaction(TARGET, True)
