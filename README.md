# Banking Operations & Risk Analytics Dashboard

End-to-end operations reporting pipeline on a **seeded synthetic** banking dataset
(2,000 accounts, 50,000 transactions, Jan–Mar 2026). No real customer data.

## What it does
1. **Relational model** – accounts, transactions, ledger postings and exceptions in SQLite (`sql/schema.sql`).
2. **Reconciliation** – SQL joins match every transaction to its ledger posting and classify breaks:
   missing posting, amount mismatch, orphan posting (`sql/kpis.sql`).
3. **Risk flags** – rule-based high-risk detection (amount > 5x account average, or wire > 500,000).
4. **Exception management** – every break and risk flag becomes an exception; SLA metrics track resolution within 2 days.
5. **Metrics reporting** – daily volume, channel mix, segment summary.
6. **Outputs** (in `output/`):
   - `banking_ops_mis_report.xlsx` – Excel MIS report, one sheet per metric
   - `dashboard.html` – interactive dashboard (Plotly)
   - `powerbi/*.csv` + `powerbi/measures.dax` – Power BI-ready tables and DAX measures

## Results (seed 42)
| Metric | Value |
|---|---|
| Transactions reconciled | 50,000 |
| Match rate | 99.6% |
| Breaks detected / injected | 240 / 240 (120 missing, 80 mismatch, 40 orphan) |
| High-risk flags | 540 |
| Open exceptions | 66 |

Known breaks are injected on purpose, so tests prove the reconciliation catches all of them.

## Run
```bash
pip install -r requirements.txt
python src/pipeline.py
pytest -q
```

## Power BI
Power BI Desktop is Windows-only. Open it, import `output/powerbi/*.csv`, then paste the measures from `powerbi/measures.dax`.
