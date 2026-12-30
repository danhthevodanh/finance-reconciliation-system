from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "output"
OUT.mkdir(parents=True, exist_ok=True)

payments = pd.read_csv(RAW / "payments.csv")
rows = []
for p in payments.itertuples(index=False):
    rows.extend([
        (p.transaction_id, "Cash", p.expected_settlement, 0.0),
        (p.transaction_id, "Payment Processing Expense", p.fee, 0.0),
        (p.transaction_id, "Accounts Receivable", 0.0, p.gross_amount),
    ])

j = pd.DataFrame(rows, columns=["source_transaction", "account", "debit", "credit"])
balance = j.groupby("source_transaction").agg(debit=("debit", "sum"), credit=("credit", "sum"))
balance["difference"] = (balance["debit"] - balance["credit"]).round(2)
if not (balance["difference"].abs() <= 0.01).all():
    raise ValueError("Journal batch is not balanced")
j.to_csv(OUT / "journal_entries.csv", index=False)
print(f"journal entries: {len(j):,}; all transactions balanced")
