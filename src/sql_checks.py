"""Run the SQL versions of the checks on a local SQLite database.

Writes data/output/finance.db so the tables can be opened in any SQLite
viewer, or linked from Microsoft Access through an ODBC driver.
"""
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "output"
TABLES = ["payments", "bank_settlements", "commissions", "agent_payments", "agent_debts", "agents"]


def load_db(path: Path) -> sqlite3.Connection:
    path.unlink(missing_ok=True)
    con = sqlite3.connect(path)
    for t in TABLES:
        f = RAW / f"{t}.csv"
        if f.exists():
            pd.read_csv(f).to_sql(t, con, index=False)
    return con


def run(con: sqlite3.Connection, name: str) -> pd.DataFrame:
    return pd.read_sql_query((ROOT / "sql" / name).read_text(), con)


def main() -> dict[str, pd.DataFrame]:
    OUT.mkdir(parents=True, exist_ok=True)
    db = OUT / "finance.db"
    outputs = [OUT / "reconciliation_results_sql.csv", OUT / "agent_payment_summary_sql.csv"]
    for f in outputs:  # never leave last run's results next to a failed run
        f.unlink(missing_ok=True)
    try:
        con = load_db(db)
        try:
            recon = run(con, "reconcile.sql")
            agents = run(con, "agent_payment_summary.sql")
        finally:
            con.close()
    except Exception:
        db.unlink(missing_ok=True)
        raise
    recon.to_csv(OUT / "reconciliation_results_sql.csv", index=False)
    agents.to_csv(OUT / "agent_payment_summary_sql.csv", index=False)
    print("SQL reconciliation:", recon["reconciliation_status"].value_counts().to_dict())
    print(f"SQL: {len(agents)} agents with no payment or more than one payment")
    return {"recon": recon, "agents": agents}


if __name__ == "__main__":
    main()
