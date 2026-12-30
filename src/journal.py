"""Post balanced journal entries from the reconciliation result.

Cash is booked at what the bank actually paid, not at what was expected.
Any difference goes to an account a finance team would follow up:

- bank paid less, or nothing  -> Processor Claims Receivable (we are owed money)
- bank paid more              -> Unidentified Receipts (Suspense) (we may owe it back)
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "output"


def build_journal(recon: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in recon.itertuples(index=False):
        bank = 0.0 if pd.isna(r.bank_amount) else round(float(r.bank_amount), 2)
        diff = round(bank - r.expected_settlement, 2)
        tx = r.transaction_id
        if bank:
            rows.append((tx, "Cash", bank, 0.0))
        rows.append((tx, "Payment Processing Expense", r.fee, 0.0))
        if diff < -0.01:
            rows.append((tx, "Processor Claims Receivable", -diff, 0.0))
        elif diff > 0.01:
            rows.append((tx, "Unidentified Receipts (Suspense)", 0.0, diff))
        rows.append((tx, "Accounts Receivable", 0.0, r.gross_amount))
    j = pd.DataFrame(rows, columns=["source_transaction", "account", "debit", "credit"])
    j["debit"] = j["debit"].round(2)
    j["credit"] = j["credit"].round(2)
    return j


def check_balanced(j: pd.DataFrame) -> None:
    b = j.groupby("source_transaction")[["debit", "credit"]].sum()
    off = (b["debit"] - b["credit"]).round(2).abs() > 0.01
    if off.any():
        raise ValueError(f"{int(off.sum())} journal batches are not balanced")


def main() -> pd.DataFrame:
    OUT.mkdir(parents=True, exist_ok=True)
    recon = pd.read_csv(OUT / "reconciliation_results.csv")
    j = build_journal(recon)
    check_balanced(j)
    j.to_csv(OUT / "journal_entries.csv", index=False)
    cash = j.loc[j["account"] == "Cash", "debit"].sum()
    print(f"journal entries: {len(j):,}; all balanced; cash booked {cash:,.2f}")
    return j


if __name__ == "__main__":
    main()
