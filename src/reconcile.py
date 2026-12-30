from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "output"
OUT.mkdir(parents=True, exist_ok=True)

payments = pd.read_csv(RAW / "payments.csv")
settlements = pd.read_csv(RAW / "bank_settlements.csv")

r = payments.merge(settlements, on="transaction_id", how="left")
r["difference"] = (r["bank_amount"].fillna(0) - r["expected_settlement"]).round(2)


def status(row):
    if pd.isna(row["bank_amount"]) or row["bank_amount"] == 0:
        return "MISSING_SETTLEMENT"
    if abs(row["difference"]) <= 0.01:
        return "MATCHED"
    if row["difference"] < 0:
        return "UNDER_SETTLED"
    return "OVER_SETTLED"

r["reconciliation_status"] = r.apply(status, axis=1)
r.to_csv(OUT / "reconciliation_results.csv", index=False)
print(r["reconciliation_status"].value_counts())
