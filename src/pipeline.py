"""Banking operations & risk analytics pipeline.

Generates a seeded synthetic banking dataset, loads it into SQLite, reconciles
transactions against ledger postings, flags high-risk activity, tracks exception
SLAs, and publishes an Excel MIS report, an HTML dashboard and Power BI-ready CSVs.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
SQL_DIR = ROOT / "sql"


def generate(seed: int = 42, n_accounts: int = 2_000, n_txns: int = 50_000):
    rng = np.random.default_rng(seed)
    start = date(2026, 1, 1)
    accounts = pd.DataFrame({
        "account_id": [f"AC{i:05d}" for i in range(n_accounts)],
        "segment": rng.choice(["Retail", "SME", "Corporate"], n_accounts, p=[0.7, 0.2, 0.1]),
        "branch": rng.choice(["Mumbai", "Bengaluru", "Chennai", "Delhi", "Pune"], n_accounts),
        "opened_on": [str(start - timedelta(days=int(d))) for d in rng.integers(30, 3000, n_accounts)],
    })
    scale = accounts.set_index("account_id")["segment"].map({"Retail": 2_000, "SME": 25_000, "Corporate": 150_000})
    acct = rng.choice(accounts["account_id"], n_txns)
    channel = rng.choice(["ATM", "Online", "Branch", "Wire"], n_txns, p=[0.3, 0.45, 0.15, 0.1])
    amount = np.round(rng.lognormal(0, 0.9, n_txns) * scale.loc[acct].to_numpy(), 2)
    txns = pd.DataFrame({
        "txn_id": [f"TX{i:06d}" for i in range(n_txns)],
        "account_id": acct,
        "txn_date": [str(start + timedelta(days=int(d))) for d in rng.integers(0, 90, n_txns)],
        "channel": channel,
        "txn_type": rng.choice(["Credit", "Debit"], n_txns),
        "amount": amount,
    })
    ledger = pd.DataFrame({
        "posting_id": [f"PS{i:06d}" for i in range(n_txns)],
        "txn_id": txns["txn_id"],
        "posted_date": txns["txn_date"],
        "amount": txns["amount"].copy(),
    })
    # Inject known breaks so reconciliation can be verified end to end.
    missing = rng.choice(n_txns, 120, replace=False)
    rest = np.setdiff1d(np.arange(n_txns), missing)
    mismatch = rng.choice(rest, 80, replace=False)
    ledger.loc[mismatch, "amount"] = ledger.loc[mismatch, "amount"] + rng.choice([-1, 1], 80) * rng.uniform(1, 500, 80).round(2)
    ledger = ledger.drop(index=missing)
    orphans = pd.DataFrame({
        "posting_id": [f"PSX{i:04d}" for i in range(40)],
        "txn_id": [f"TXX{i:04d}" for i in range(40)],
        "posted_date": str(start + timedelta(days=45)),
        "amount": rng.uniform(100, 10_000, 40).round(2),
    })
    ledger = pd.concat([ledger, orphans], ignore_index=True)
    injected = {"MISSING_POSTING": 120, "AMOUNT_MISMATCH": 80, "ORPHAN_POSTING": 40}
    return accounts, txns, ledger, injected


def load_queries() -> dict[str, str]:
    text = (SQL_DIR / "kpis.sql").read_text()
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def build_db(accounts, txns, ledger, path: Path | str = ":memory:") -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.executescript((SQL_DIR / "schema.sql").read_text())
    for name, df in [("accounts", accounts), ("transactions", txns), ("ledger", ledger)]:
        df.to_sql(name, con, if_exists="append", index=False)
    return con


def raise_exceptions(con, breaks: pd.DataFrame, risky: pd.DataFrame, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = pd.concat([
        breaks[["txn_id", "break_type"]].rename(columns={"break_type": "category"}),
        risky[["txn_id"]].assign(category="HIGH_RISK"),
    ], ignore_index=True)
    raised = pd.Timestamp("2026-04-01")
    # Simulated analyst workload: resolution days per item; ~8% still open.
    days = rng.integers(0, 6, len(rows))
    open_mask = rng.random(len(rows)) < 0.08
    exc = pd.DataFrame({
        "exception_id": [f"EX{i:05d}" for i in range(len(rows))],
        "txn_id": rows["txn_id"],
        "category": rows["category"],
        "raised_on": raised.strftime("%Y-%m-%d"),
        "resolved_on": [None if o else (raised + pd.Timedelta(days=int(d))).strftime("%Y-%m-%d") for d, o in zip(days, open_mask)],
    })
    exc.to_sql("exceptions", con, if_exists="append", index=False)
    return exc


def run(seed: int = 42, write: bool = True) -> dict:
    accounts, txns, ledger, injected = generate(seed)
    OUT.mkdir(exist_ok=True)
    db_path = OUT / "banking_ops.db"
    if write and db_path.exists():
        db_path.unlink()
    con = build_db(accounts, txns, ledger, db_path if write else ":memory:")
    q = load_queries()
    breaks = pd.read_sql(q["reconciliation_breaks"], con)
    risky = pd.read_sql(q["high_risk_transactions"], con)
    raise_exceptions(con, breaks, risky)
    results = {name: pd.read_sql(sql, con) for name, sql in q.items()}

    matched = len(txns) - int((breaks["break_type"] != "ORPHAN_POSTING").sum())
    summary = {
        "transactions": len(txns),
        "accounts": len(accounts),
        "total_value": round(float(txns["amount"].sum()), 2),
        "match_rate_pct": round(100 * matched / len(txns), 2),
        "breaks_found": breaks["break_type"].value_counts().to_dict(),
        "breaks_injected": injected,
        "high_risk_flags": len(risky),
        "exceptions_open": int(pd.read_sql("SELECT COUNT(*) n FROM exceptions WHERE resolved_on IS NULL", con)["n"][0]),
    }
    if write:
        publish(results, summary)
    con.close()
    return summary


def publish(results: dict[str, pd.DataFrame], summary: dict) -> None:
    # Excel MIS report: one sheet per metric plus a KPI summary.
    with pd.ExcelWriter(OUT / "banking_ops_mis_report.xlsx") as xw:
        pd.DataFrame([{k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in summary.items()}]).T \
            .rename(columns={0: "value"}).to_excel(xw, sheet_name="KPI Summary")
        for name, df in results.items():
            df.to_excel(xw, sheet_name=name[:31], index=False)
    # Power BI-ready extracts (import as tables; measures in powerbi/measures.dax).
    pbi = OUT / "powerbi"
    pbi.mkdir(exist_ok=True)
    for name, df in results.items():
        df.to_csv(pbi / f"{name}.csv", index=False)
    # HTML dashboard.
    figs = [
        px.line(results["daily_volume"], x="txn_date", y="txn_value", title="Daily transaction value"),
        px.bar(results["channel_mix"], x="channel", y="txn_value", title="Value by channel"),
        px.bar(results["reconciliation_breaks"].groupby("break_type").size().reset_index(name="count"),
               x="break_type", y="count", title="Reconciliation breaks by type"),
        px.bar(results["exception_sla"], x="category", y="pct_within_sla", title="Exceptions resolved within 2-day SLA (%)"),
        px.bar(results["segment_summary"], x="segment", y="value", title="Value by customer segment"),
    ]
    cards = "".join(f"<div class=c><b>{k.replace('_', ' ')}</b><br>{v}</div>" for k, v in summary.items() if not isinstance(v, dict))
    body = "".join(f.to_html(full_html=False, include_plotlyjs="cdn" if i == 0 else False) for i, f in enumerate(figs))
    (OUT / "dashboard.html").write_text(
        "<html><head><meta charset=utf-8><title>Banking Operations & Risk Dashboard</title>"
        "<style>body{font-family:sans-serif;margin:24px}.c{display:inline-block;border:1px solid #ccc;"
        "border-radius:8px;padding:10px 14px;margin:4px}</style></head><body>"
        f"<h1>Banking Operations & Risk Dashboard</h1>{cards}{body}</body></html>")


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
