"""Check agent commission payments against what the system calculated.

For each agent the expected payment is:

    gross commission
  - personal income tax withheld (config/payment_rules.toml)
  - outstanding debt that is due, recovered from the commission
  = net amount to pay

The payment file is then compared with that, and every agent gets a reason code:

MATCHED, MISSING_PAYMENT, DUPLICATE_PAYMENT, TAX_NOT_WITHHELD,
DEBT_NOT_OFFSET, AMOUNT_MISMATCH or UNEXPECTED_PAYMENT.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from rules import load_rules, pit_withheld

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "output"


def expected_payments(commissions: pd.DataFrame, debts: pd.DataFrame, rules: dict) -> pd.DataFrame:
    as_of = pd.Timestamp(rules["as_of_date"])
    due = debts[pd.to_datetime(debts["due_date"]) <= as_of].groupby("agent_id")["amount"].sum()
    # one payment per agent: several commission rows are added up first, so debt is offset once
    commissions = commissions.assign(agent_id=commissions["agent_id"].fillna("UNKNOWN"))
    e = commissions.groupby("agent_id", as_index=False)["gross_commission"].sum()
    e["exp_pit"] = [pit_withheld(g, rules) for g in e["gross_commission"]]
    available = e["gross_commission"] - e["exp_pit"]
    owed = e["agent_id"].map(due).fillna(0).astype(int)
    e["exp_offset"] = np.minimum(available, owed) if rules["debt"]["offset_against_commission"] else 0
    e["exp_net"] = available - e["exp_offset"]
    return e


def check_payments(expected: pd.DataFrame, paid: pd.DataFrame, rules: dict) -> pd.DataFrame:
    tol = rules["tolerance"]["amount_vnd"]
    paid = paid.assign(agent_id=paid["agent_id"].fillna("UNKNOWN"))  # a payment with no agent still gets a reason
    p = paid.groupby("agent_id").agg(
        payments=("payment_id", "count"),
        paid_net=("amount_paid", "sum"),
        paid_pit=("pit_withheld", "sum"),
        paid_offset=("debt_offset", "sum"),
    ).reset_index()
    r = expected.merge(p, on="agent_id", how="outer")
    r["payments"] = r["payments"].fillna(0).astype(int)
    for c in ["paid_net", "paid_pit", "paid_offset", "exp_net", "exp_pit", "exp_offset", "gross_commission"]:
        r[c] = r[c].fillna(0).astype(int)
    r["difference"] = r["paid_net"] - r["exp_net"]

    def reason(x) -> str:
        if x.gross_commission == 0 and x.payments > 0:
            return "UNEXPECTED_PAYMENT"
        if x.payments == 0:
            return "MATCHED" if x.exp_net == 0 else "MISSING_PAYMENT"
        if x.payments > 1:
            return "DUPLICATE_PAYMENT"
        if x.exp_pit > 0 and x.paid_pit == 0:
            return "TAX_NOT_WITHHELD"
        if x.exp_offset > 0 and x.paid_offset == 0:
            return "DEBT_NOT_OFFSET"
        if abs(x.difference) > tol:
            return "AMOUNT_MISMATCH"
        return "MATCHED"

    r["reason_code"] = r.apply(reason, axis=1)
    return r.sort_values("agent_id").reset_index(drop=True)


def main() -> pd.DataFrame:
    OUT.mkdir(parents=True, exist_ok=True)
    rules = load_rules()
    expected = expected_payments(
        pd.read_csv(RAW / "commissions.csv"), pd.read_csv(RAW / "agent_debts.csv"), rules)
    result = check_payments(expected, pd.read_csv(RAW / "agent_payments.csv"), rules)
    result.to_csv(OUT / "agent_payment_check.csv", index=False)
    print(result["reason_code"].value_counts().to_string())
    return result


if __name__ == "__main__":
    main()
