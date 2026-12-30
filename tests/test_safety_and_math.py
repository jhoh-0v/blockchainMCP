import pytest
from base58 import b58encode

from arb import replay as r
from arb import rpc
from arb.decode import COMPUTE, decode


def test_break_even():
    t = r.calculate_break_even(20000, 5000, 100, 80000, 0, 0.2)
    assert t["required_successes"] == 20 and t["scenario_krw"] == 0
    assert not r.calculate_break_even(10, 10, 5, 100, 2000)["possible"]
    assert r.calculate_break_even(20000, 5000, 100, 80000, 1)["required_successes"] == 21


def test_budget():
    out = r.estimate_infrastructure(
        1000,
        42,
        49,
        monthly_units=12,
        included_units=10,
        overage_usd_per_unit=1,
        tax_rate=0.1,
        capital_krw=500000,
    )
    assert out["monthly_krw"] == 102300
    assert out["first_month_including_capital_krw"] == 602300


def test_constant_product():
    assert r.simulate_cpmm(100, [[1000, 1000], [1000, 1000]], [0, 0], 1)["net_atoms"] == -19
    with pytest.raises(ValueError):
        r.simulate_cpmm(10, [[1, 2]], [5])
    with pytest.raises(ValueError):
        r.simulate_cpmm(0, [[0, 1], [2, 3]], [0, 0])


def test_legacy_fee_and_failed_state():
    ix = [
        dict(
            programIdIndex=1,
            accounts=[],
            data=b58encode(bytes([tag]) + n.to_bytes(width, "little")).decode(),
        )
        for tag, n, width in [(2, 100001, 4), (3, 100000, 8)]
    ]
    rec = {
        "transaction": {
            "message": {"accountKeys": ["payer", COMPUTE], "instructions": ix},
            "signatures": ["test"],
        },
        "meta": {
            "err": {"InstructionError": [3, "InvalidArgument"]},
            "fee": 15001,
            "preBalances": [20000, 0],
            "postBalances": [4999, 0],
        },
    }
    t = decode(rec, 1, 0, 0)
    assert (t["priority"], t["liquid"], t["kind"], t["transfers"]) == (10001, -15001, "failed", [])


def test_rpc_blocked_methods():
    with pytest.raises(ValueError):
        rpc.call("sendTransaction", [])
    with pytest.raises(ValueError):
        rpc.sync_transaction("not-a-signature")
    with pytest.raises(ValueError):
        rpc.sync_wallet("bad key")
    with pytest.raises(ValueError):
        rpc.sync_blocks(1, 33)


def test_registry():
    from arb.server import TOOLS

    assert len(TOOLS) == 41
    assert not {"send_transaction", "sign", "execute", "transfer"} & TOOLS.keys()
    assert all(f.__doc__ for f in TOOLS.values())


def test_invalid_conditions():
    with pytest.raises(ValueError):
        r.estimate_infrastructure(1000, -1, 2)
    with pytest.raises(ValueError):
        r.calculate_break_even(100, -5, 1, 10)
    with pytest.raises(ValueError):
        r.backtest_strategy([])
    with pytest.raises(ValueError):
        r.backtest_strategy(version="other")
