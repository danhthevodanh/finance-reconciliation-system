import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "output"
RAW = ROOT / "data" / "raw"


@pytest.fixture(scope="module", autouse=True)
def run_pipeline():
    subprocess.run([sys.executable, str(ROOT / "run_all.py")], check=True, cwd=ROOT,
                   stdout=subprocess.DEVNULL)


def test_every_injected_bank_exception_is_found():
    results = pd.read_csv(OUT / "reconciliation_results.csv")
    assert results["reconciliation_status"].value_counts().to_dict() == {
        "MATCHED": 19_300,
        "UNDER_SETTLED": 250,
        "OVER_SETTLED": 250,
        "MISSING_SETTLEMENT": 200,
    }


def test_journal_balances_and_cash_equals_what_the_bank_paid():
    journal = pd.read_csv(OUT / "journal_entries.csv")
    bank = pd.read_csv(RAW / "bank_settlements.csv")
    assert round(journal["debit"].sum() - journal["credit"].sum(), 2) == 0
    cash = journal.loc[journal["account"] == "Cash", "debit"].sum()
    assert round(cash, 2) == round(bank["bank_amount"].sum(), 2)
    # every shortfall is a claim on the processor, every overpayment sits in suspense
    recon = pd.read_csv(OUT / "reconciliation_results.csv")
    short = -recon.loc[recon["difference"] < -0.01, "difference"].sum()
    claims = journal.loc[journal["account"] == "Processor Claims Receivable", "debit"].sum()
    assert round(claims, 2) == round(short, 2)


def test_sql_gives_the_same_answer_as_pandas():
    py = pd.read_csv(OUT / "reconciliation_results.csv").set_index("transaction_id")["reconciliation_status"]
    sql = pd.read_csv(OUT / "reconciliation_results_sql.csv").set_index("transaction_id")["reconciliation_status"]
    assert py.sort_index().equals(sql.sort_index())


def test_every_injected_agent_payment_error_gets_the_right_reason():
    check = pd.read_csv(OUT / "agent_payment_check.csv").set_index("agent_id")
    key = pd.read_csv(RAW / "injected_errors.csv")
    for row in key.itertuples():
        assert check.loc[row.agent_id, "reason_code"] == row.error, row.agent_id
    assert (check["reason_code"] != "MATCHED").sum() == len(key)


def test_reminders_only_for_terminated_agents_and_nothing_is_sent():
    rem = pd.read_csv(OUT / "debt_reminder_drafts.csv")
    agents = pd.read_csv(RAW / "agents.csv").set_index("agent_id")
    assert len(rem) > 0
    assert set(agents.loc[rem["agent_id"], "status"]) == {"TERMINATED"}
    assert set(rem["status"]) == {"DRAFT_NOT_SENT"}


def test_excel_report_has_all_sheets_and_no_personal_data():
    xl = pd.ExcelFile(OUT / "payment_ops_report.xlsx")
    assert xl.sheet_names == ["Summary", "Bank exceptions", "Agent payments", "Debt aging",
                              "Debt detail", "Reminder drafts"]
    for name in xl.sheet_names:
        cols = set(xl.parse(name).columns)
        assert not cols & {"agent_name", "bank_account", "tax_code", "message"}, name
