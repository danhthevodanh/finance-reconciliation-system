from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(42)
N = 20_000

orders = pd.DataFrame({
    "order_id": [f"O{i:07d}" for i in range(1, N+1)],
    "gross_amount": np.round(rng.lognormal(4.1, 0.7, N), 2),
})

payments = orders.copy()
payments["transaction_id"] = [f"TX{i:07d}" for i in range(1, N+1)]
payments["fee"] = np.round(payments["gross_amount"] * 0.029 + 0.30, 2)
payments["expected_settlement"] = payments["gross_amount"] - payments["fee"]
payments = payments[["transaction_id", "order_id", "gross_amount", "fee", "expected_settlement"]]

settlements = payments[["transaction_id", "expected_settlement"]].rename(columns={"expected_settlement": "bank_amount"}).copy()
# Inject realistic exceptions.
idx = rng.choice(settlements.index, size=700, replace=False)
settlements.loc[idx[:250], "bank_amount"] -= 3.00
settlements.loc[idx[250:450], "bank_amount"] = 0.00
settlements.loc[idx[450:], "bank_amount"] += rng.uniform(1, 15, len(idx[450:]))
settlements["bank_amount"] = settlements["bank_amount"].round(2)

orders.to_csv(RAW / "orders.csv", index=False)
payments.to_csv(RAW / "payments.csv", index=False)
settlements.to_csv(RAW / "bank_settlements.csv", index=False)
print(f"generated {N:,} orders with {len(idx):,} injected exceptions")
