"""Age agent debts and draft reminders for terminated agents.

Debt left after this month's commission offset is aged by days past due.
Terminated agents with debt left get a reminder draft. Nothing is sent:
the drafts are written to a file for a person to review and send through
the company's own system.
"""
from pathlib import Path

import pandas as pd

from rules import load_rules

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "output"

REMINDER = (
    "Dear {name},\n"
    "Our records show {amount:,} VND outstanding on your agent account ({count} item(s), "
    "oldest due {oldest}). Please contact the payments team to arrange repayment, or tell us "
    "if you believe this amount is wrong.\n"
)


def bucket(days: int, edges: list[int]) -> str:
    if days <= 0:
        return "Not yet due"
    lo = 1
    for edge in edges:
        if days <= edge:
            return f"{lo}-{edge}"
        lo = edge + 1
    return f"{edges[-1]}+"


def remaining_debt(debts: pd.DataFrame, check: pd.DataFrame) -> pd.DataFrame:
    """Apply each agent's offset to their oldest due debts first."""
    offset = check.set_index("agent_id")["exp_offset"].to_dict()
    d = debts.sort_values(["agent_id", "due_date", "debt_id"]).copy()
    left = []
    for agent, rows in d.groupby("agent_id", sort=False):
        budget = int(offset.get(agent, 0))
        for amount in rows["amount"]:
            used = min(budget, int(amount))
            budget -= used
            left.append(int(amount) - used)
    d["remaining"] = left
    return d[d["remaining"] > 0]


def age(debts: pd.DataFrame, agents: pd.DataFrame, rules: dict) -> pd.DataFrame:
    if agents["agent_id"].duplicated().any():
        raise ValueError("agents.csv has duplicate agent_id rows; fix the master file first")
    as_of = pd.Timestamp(rules["as_of_date"])
    d = debts.merge(agents[["agent_id", "channel", "status"]], on="agent_id", how="left")
    d["channel"] = d["channel"].fillna("Unknown")
    d["status"] = d["status"].fillna("UNKNOWN")
    d["days_past_due"] = (as_of - pd.to_datetime(d["due_date"])).dt.days
    d["aging_bucket"] = [bucket(x, rules["debt"]["aging_buckets"]) for x in d["days_past_due"]]
    return d


def reminders(aged: pd.DataFrame, agents: pd.DataFrame) -> pd.DataFrame:
    t = aged[(aged["status"] == "TERMINATED") & (aged["days_past_due"] > 0)]
    g = t.groupby("agent_id").agg(amount=("remaining", "sum"), count=("debt_id", "count"),
                                  oldest=("due_date", "min"), max_days=("days_past_due", "max")).reset_index()
    g = g.merge(agents[["agent_id", "agent_name"]], on="agent_id")
    g["message"] = [REMINDER.format(name=r.agent_name, amount=int(r.amount), count=r.count, oldest=r.oldest)
                    for r in g.itertuples()]
    g["status"] = "DRAFT_NOT_SENT"
    return g.sort_values("max_days", ascending=False).reset_index(drop=True)


def main() -> tuple[pd.DataFrame, pd.DataFrame]:
    rules = load_rules()
    agents = pd.read_csv(RAW / "agents.csv")
    check = pd.read_csv(OUT / "agent_payment_check.csv")
    aged = age(remaining_debt(pd.read_csv(RAW / "agent_debts.csv"), check), agents, rules)
    aged.to_csv(OUT / "debt_aging.csv", index=False)
    rem = reminders(aged, agents)
    rem.to_csv(OUT / "debt_reminder_drafts.csv", index=False)
    print(aged.pivot_table(index="aging_bucket", values="remaining", aggfunc="sum").to_string())
    print(f"{len(rem)} reminder drafts for terminated agents (not sent)")
    return aged, rem


if __name__ == "__main__":
    main()
