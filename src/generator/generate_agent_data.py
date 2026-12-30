"""Generate synthetic agent commission data with known payment errors.

Every name, account number and tax code here is made up. Bank accounts and
tax codes start with SYN- so nobody can mistake them for real records.

Files written to data/raw/:
- agents.csv          agent master data (channel, status, bank account, tax code)
- commissions.csv     what the commission system calculated for the period
- agent_debts.csv     advances and clawbacks the agents owe
- agent_payments.csv  what was actually paid, with errors injected on purpose
- injected_errors.csv the answer key the tests check against
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from rules import load_rules, pit_withheld  # noqa: E402

RAW = ROOT / "data" / "raw"
N_AGENTS = 600
FIRST = ["An", "Binh", "Chi", "Dung", "Giang", "Hoa", "Khanh", "Lan", "Minh", "Nam", "Phuong", "Quang", "Thao", "Trung", "Vy"]
LAST = ["Nguyen", "Tran", "Le", "Pham", "Hoang", "Vo", "Dang", "Bui", "Do", "Ngo"]
ERRORS = {
    "TAX_NOT_WITHHELD": 15,
    "DEBT_NOT_OFFSET": 6,
    "AMOUNT_MISMATCH": 12,
    "DUPLICATE_PAYMENT": 8,
    "MISSING_PAYMENT": 10,
}


def build(seed: int = 7, rules: dict | None = None) -> dict[str, pd.DataFrame]:
    rules = rules or load_rules()
    rng = np.random.default_rng(seed)
    ids = [f"AG{i:04d}" for i in range(1, N_AGENTS + 1)]
    status = np.where(rng.random(N_AGENTS) < 0.08, "TERMINATED", "ACTIVE")
    agents = pd.DataFrame({
        "agent_id": ids,
        "agent_name": [f"{rng.choice(LAST)} {rng.choice(FIRST)}" for _ in ids],
        "channel": rng.choice(["Agency", "Bancassurance", "Telesales"], N_AGENTS, p=[0.6, 0.3, 0.1]),
        "status": status,
        "bank_account": [f"SYN-{rng.integers(10**7, 10**8)}" for _ in ids],
        "tax_code": [f"SYN-TAX-{rng.integers(10**5, 10**6)}" for _ in ids],
    })

    gross = (np.round(rng.lognormal(15.6, 0.9, N_AGENTS), -3)).astype(int)
    commissions = pd.DataFrame({
        "agent_id": ids,
        "period": rules["period"],
        "policies_sold": rng.integers(1, 25, N_AGENTS),
        "gross_commission": gross,
    })

    # Debts: most terminated agents and a few active ones owe advances or clawbacks.
    owes = (status == "TERMINATED") & (rng.random(N_AGENTS) < 0.85) | (rng.random(N_AGENTS) < 0.05)
    as_of = pd.Timestamp(rules["as_of_date"])
    debt_rows = []
    for i in np.flatnonzero(owes):
        for k in range(int(rng.integers(1, 3))):
            debt_rows.append({
                "debt_id": f"D{len(debt_rows) + 1:05d}",
                "agent_id": ids[i],
                "debt_type": rng.choice(["ADVANCE", "CLAWBACK"]),
                "amount": int(np.round(rng.lognormal(15.2, 0.8), -3)),
                "due_date": (as_of - pd.Timedelta(days=int(rng.integers(-10, 200)))).date().isoformat(),
            })
    debts = pd.DataFrame(debt_rows)

    # Correct payments first, then break some of them.
    due_debt = debts[pd.to_datetime(debts["due_date"]) <= as_of].groupby("agent_id")["amount"].sum()
    pay = commissions[["agent_id", "gross_commission"]].copy()
    pay["pit_withheld"] = [pit_withheld(g, rules) for g in pay["gross_commission"]]
    available = pay["gross_commission"] - pay["pit_withheld"]
    owed = pay["agent_id"].map(due_debt).fillna(0).astype(int)
    pay["debt_offset"] = np.minimum(available, owed) if rules["debt"]["offset_against_commission"] else 0
    pay["amount_paid"] = available - pay["debt_offset"]

    taken: set[int] = set()

    def pick(mask, n):
        pool = [i for i in np.flatnonzero(mask) if i not in taken]
        # e.g. no DEBT_NOT_OFFSET rows when the rules turn debt offset off
        chosen = rng.choice(pool, size=min(n, len(pool)), replace=False) if pool else np.array([], dtype=int)
        taken.update(int(c) for c in chosen)
        return chosen

    key = []
    i_tax = pick((pay["pit_withheld"] > 0) & (pay["debt_offset"] == 0), ERRORS["TAX_NOT_WITHHELD"])
    pay.loc[i_tax, "amount_paid"] += pay.loc[i_tax, "pit_withheld"]
    pay.loc[i_tax, "pit_withheld"] = 0
    i_debt = pick(pay["debt_offset"] > 0, ERRORS["DEBT_NOT_OFFSET"])
    pay.loc[i_debt, "amount_paid"] += pay.loc[i_debt, "debt_offset"]
    pay.loc[i_debt, "debt_offset"] = 0
    i_amt = pick(pay["amount_paid"] > 1_000_000, ERRORS["AMOUNT_MISMATCH"])  # stays positive after the change below
    pay.loc[i_amt, "amount_paid"] += rng.choice([-1, 1], len(i_amt)) * rng.integers(5, 500, len(i_amt)) * 1_000
    i_dup = pick(pay["amount_paid"] > 0, ERRORS["DUPLICATE_PAYMENT"])
    i_miss = pick(pay["amount_paid"] > 0, ERRORS["MISSING_PAYMENT"])
    for code, idx in [("TAX_NOT_WITHHELD", i_tax), ("DEBT_NOT_OFFSET", i_debt), ("AMOUNT_MISMATCH", i_amt),
                      ("DUPLICATE_PAYMENT", i_dup), ("MISSING_PAYMENT", i_miss)]:
        key += [{"agent_id": ids[i], "error": code} for i in idx]

    paid = pd.concat([pay.drop(index=i_miss), pay.loc[i_dup]], ignore_index=True)
    paid = paid[paid["amount_paid"] > 0].sort_values("agent_id", kind="stable").reset_index(drop=True)
    paid.insert(0, "payment_id", [f"PAY{i:06d}" for i in range(1, len(paid) + 1)])
    paid["paid_on"] = "2026-12-28"
    paid = paid.drop(columns=["gross_commission"])

    return {
        "agents": agents,
        "commissions": commissions,
        "agent_debts": debts,
        "agent_payments": paid,
        "injected_errors": pd.DataFrame(key),
    }


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    frames = build()
    for name, df in frames.items():
        df.to_csv(RAW / f"{name}.csv", index=False)
    print(f"generated {N_AGENTS} agents, {len(frames['agent_payments'])} payments, "
          f"{len(frames['agent_debts'])} debts, {len(frames['injected_errors'])} injected errors")


if __name__ == "__main__":
    main()
