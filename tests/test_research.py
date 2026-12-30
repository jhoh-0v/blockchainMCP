import gzip
import json
import zipfile

import pytest

from arb import DATA, MRIYA, SLOT, TARGET, TRIGGER, WSOL, rpc
from arb import chain as c
from arb import replay as r
from arb import store as db
from arb import wallet as w
from arb.decode import decode

pytestmark = pytest.mark.skipif(
    not (DATA / "HAMX_replay.zip").exists() or not (DATA / "Mriya_audit.zip").exists(),
    reason="requires supplied archives",
)


@pytest.fixture(scope="module", autouse=True)
def init_cache():
    db.init()


def test_inventory():
    t = db.status()
    assert t["complete_blocks"] >= 12 and t["block_transactions"] >= 5425
    assert t["evidence"]["monthly"] == {"unique": 694809, "ok": 265527, "failed": 429282}
    assert t["evidence"]["mriya_hashes"] == 2894
    assert t["evidence"]["hamx_hashes"] == 60
    assert db.block_info(SLOT)["transactions"] == 350


def test_signature_ledger():
    x = w.list_signatures("2026-12-15", "2026-12-16", success=True, limit=5)["rows"]
    assert len(x) == 5 and all(item["ok"] for item in x)
    assert (
        w.list_signatures("2026-12-15", "2026-12-16", success=True, offset=1, limit=1)["rows"][0] == x[1]
    )


def test_pnl_does_not_double_count():
    p = w.analyze_wallet_pnl()
    assert p["estimate_krw"] == 735825247
    assert p["average_day_krw"] == 24527508
    assert p["period_swept_krw"] == 735727683
    assert w.analyze_wallet_pnl(withdrawal_share=0)["estimate_krw"] == 97564
    assert (
        w.analyze_wallet_pnl(costs_krw=90000, capital_in_krw=10000)["estimate_krw"]
        == p["estimate_krw"] - 100000
    )
    assert w.analyze_wallet_pnl(exclude_top_pct=10)["included_days"] == 27


def test_date_range():
    q = w.analyze_wallet_pnl(start="2026-11-30", end="2026-12-01")
    assert q["signatures"] == 18232 and q["days"] == 1
    with pytest.raises(ValueError):
        w.analyze_wallet_pnl(start="2026-11-01")
    with pytest.raises(ValueError):
        w.analyze_wallet_pnl(start="2026-12-01", end="2026-12-01")


def test_flow():
    f = w.trace_fund_flow()
    assert f["deposits"] == 668 and f["forwarded_groups"] == 650
    assert len(f["recipients"]) == 12 and f["median_lag_seconds"] == 135.5
    assert f["deposited_lamports"] == 9114422462851
    assert f["forwarded_lamports"] == 9114417736196
    d = w.detect_withdrawal_pattern()
    assert [d[k] for k in ("observable_post_balances", "median_rounded_sol", "within_tolerance")] == [
        152,
        1400,
        146,
    ]


def test_redecode_v1():
    with zipfile.ZipFile(DATA / "HAMX_replay.zip") as z:
        b = json.loads(gzip.decompress(z.read(f"block/{SLOT}.gz")))
    t = decode(b["transactions"][11], SLOT, 11, b["blockTime"], 9)
    assert (
        t == db.transaction(TARGET)
        or set(t["mentions"]) == set(db.transaction(TARGET)["mentions"])
        and {**t, "mentions": []} == {**db.transaction(TARGET), "mentions": []}
    )
    assert t["priority"] == 25000000000
    assert t["liquid"] == 476903791474
    assert t["native"][MRIYA] + t["tokens"][MRIYA][WSOL] == t["liquid"]
    assert c.analyze_execution_cost()["non_priority_lamports"] == 5000
    assert c.analyze_execution_cost()["fee_rank_in_slot"] == 1


def test_entries():
    assert [x["index"] for x in c.analyze_entry_order()["transactions"]] == [10, 11]
    assert c.analyze_entry_order(entry=318)["transactions"] == []
    assert not c.analyze_entry_order(slot=SLOT - 1)["available"]
    a = c.find_trigger_transaction()["candidate"]
    assert (
        a["signature"] == TRIGGER
        and a["same_entry"]
        and a["effective_multiple"] == pytest.approx(172.19673184989128)
    )


def test_followers_and_financing():
    rows = c.find_competing_bots()["cycles"]
    assert [q["index"] for q in rows] == [11, 18, 48, 51, 58, 61, 65, 70]
    assert all(x["payer_liquid_delta_lamports"] < 0 for x in rows[-4:])
    funds = c.detect_capital_source(rows[1]["signature"])["round_trips"]
    assert any(t["advanced"] == 429267997407 and t["returned"] == 452404051576 for t in funds)


def test_retry():
    p = c.analyze_retry_pattern()
    assert (p["failed"], p["attempts"], p["failure_cost_lamports"]) == (31, 31, 179698)


def test_quote():
    q = r.simulate_arbitrage()
    assert q["input_lamports"] == 6281838844
    assert q["sale_lamports"] == 508185635318
    assert q["scenario_liquid_lamports"] == 476903791474
    assert r.simulate_arbitrage(fee_lamports=5000)["scenario_liquid_lamports"] == 501903791474
    with pytest.raises(ValueError):
        r.simulate_arbitrage(token_atoms=123)


def test_original_b_vs_extended():
    p = r.replay_slot(slot=SLOT, trigger_index=10, capital_lamports=6250000000)
    assert p["prior_transactions"] == 4719
    assert (p["v19_detected"], p["extended_detected"], p["positive_source_pools"]) == (1, 3, 3)
    assert "entry_too_early" in p["routes"][0]["diagnostics"]
    assert "over_self_funding_budget" in p["routes"][0]["diagnostics"]
    assert p["routes"][1]["v19_pass"]
    assert all(q["exit_quote_verified"] for q in p["routes"])


def test_no_lookahead():
    watch = r.discover_pools()
    assert watch["traded_count"] == 2
    assert all(q["last_slot"] < SLOT for q in watch["vault_candidates"])
    p = r.replay_slot(min_payers=10**5)
    assert p["extended_detected"] == p["v19_detected"] == 1


def test_strategy_comparison_and_duplicates():
    b = r.compare_strategy_versions([TRIGGER, TRIGGER])
    assert b["v19"]["events"] == 1
    assert b["extended"]["detected_unique_cycles"] > b["v19"]["detected_unique_cycles"]
    assert b["extended"]["observed_budget_order_quote_matches"] == 7
    assert b["extended"]["positive_matches"] == 3


def test_joint_study():
    out = r.screen_replay_candidates(start_slot=SLOT, end_slot=SLOT, monthly_cost_krw=300000)
    assert out["reviewed"] == 8
    assert out["diagnoses"]["monthly_budget_exceeded"] == 8
    assert "external_funding_unverified" in out["sample"][1]["unresolved_or_failed_checks"]


def test_frequency_and_followups():
    assert (
        r.measure_opportunity_frequency(mint="HAMX", start_slot=SLOT - 10, end_slot=SLOT + 1)[
            "shock_events"
        ]
        == 1
    )
    assert len(r.find_remaining_opportunities()["subsequent"]) == 3


def test_prices():
    assert rpc.hourly_price(1797286837)["krw"] == pytest.approx(74882.900598)
    with pytest.raises(ValueError):
        rpc.hourly_price(0)


def test_rollback_and_duplicate_protection(tmp_path):
    with zipfile.ZipFile(DATA / "HAMX_replay.zip") as z:
        b = json.loads(gzip.decompress(z.read(f"block/{SLOT}.gz")))
    b["transactions"] = b["transactions"][11:12]
    with db.connect(True, tmp_path / "temp.duckdb") as conn:
        db.add_block(conn, SLOT, b, "test")
        b["transactions"] *= 2
        with pytest.raises(ValueError):
            db.add_block(conn, SLOT, b, "test")
        assert conn.execute("select sig from tx").fetchall() == [(TARGET,)]
        assert conn.execute("select tx_count from blocks").fetchone() == (1,)
