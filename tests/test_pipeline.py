import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pipeline  # noqa: E402


def test_reconciliation_finds_every_injected_break():
    s = pipeline.run(write=False)
    assert s["breaks_found"] == s["breaks_injected"]


def test_match_rate_matches_injected_breaks():
    s = pipeline.run(write=False)
    expected = 100 * (s["transactions"] - 120 - 80) / s["transactions"]
    assert s["match_rate_pct"] == round(expected, 2)


def test_clean_data_has_no_breaks():
    accounts, txns, _, _ = pipeline.generate(n_accounts=50, n_txns=500)
    ledger = pd.DataFrame({"posting_id": "P" + txns["txn_id"], "txn_id": txns["txn_id"],
                           "posted_date": txns["txn_date"], "amount": txns["amount"]})
    con = pipeline.build_db(accounts, txns, ledger)
    breaks = pd.read_sql(pipeline.load_queries()["reconciliation_breaks"], con)
    assert breaks.empty


def test_high_risk_rule_flags_large_wire():
    accounts, txns, ledger, _ = pipeline.generate(n_accounts=50, n_txns=500)
    txns.loc[0, ["channel", "amount"]] = ["Wire", 900_000.0]
    con = pipeline.build_db(accounts, txns, ledger)
    risky = pd.read_sql(pipeline.load_queries()["high_risk_transactions"], con)
    assert txns.loc[0, "txn_id"] in set(risky["txn_id"])


def test_all_kpi_queries_return_rows():
    accounts, txns, ledger, _ = pipeline.generate(n_accounts=50, n_txns=500)
    con = pipeline.build_db(accounts, txns, ledger)
    breaks = pd.read_sql(pipeline.load_queries()["reconciliation_breaks"], con)
    risky = pd.read_sql(pipeline.load_queries()["high_risk_transactions"], con)
    pipeline.raise_exceptions(con, breaks, risky)
    for name, sql in pipeline.load_queries().items():
        assert not pd.read_sql(sql, con).empty, name
