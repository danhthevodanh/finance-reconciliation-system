"""Write one Excel workbook a payments team can filter and pivot.

Sheets: Summary, Bank exceptions, Agent payments, Debt aging, Reminder drafts.
Agent names and bank accounts are left out; the workbook uses agent IDs only.
"""
from pathlib import Path

import pandas as pd
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "output"


def _format(ws, money_cols: set[str]) -> None:
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for i, cell in enumerate(ws[1], start=1):
        letter = get_column_letter(i)
        ws.column_dimensions[letter].width = max(12, len(str(cell.value)) + 2)
        if cell.value in money_cols:
            for c in ws[letter][1:]:
                c.number_format = "#,##0.00" if "amount" in str(cell.value) or "settlement" in str(cell.value) else "#,##0"


def build_summary(recon, check, aged) -> pd.DataFrame:
    rows = [("Bank reconciliation", k, v) for k, v in recon["reconciliation_status"].value_counts().items()]
    rows += [("Agent payments", k, v) for k, v in check["reason_code"].value_counts().items()]
    rows += [("Debt aging (VND)", k, v) for k, v in aged.groupby("aging_bucket")["remaining"].sum().items()]
    return pd.DataFrame(rows, columns=["check", "result", "count_or_amount"])


def main() -> Path:
    recon = pd.read_csv(OUT / "reconciliation_results.csv")
    check = pd.read_csv(OUT / "agent_payment_check.csv")
    aged = pd.read_csv(OUT / "debt_aging.csv")
    rem = pd.read_csv(OUT / "debt_reminder_drafts.csv")
    pivot = aged.pivot_table(index="channel", columns="aging_bucket", values="remaining",
                             aggfunc="sum", fill_value=0).reset_index()
    sheets = {
        "Summary": build_summary(recon, check, aged),
        "Bank exceptions": recon[recon["reconciliation_status"] != "MATCHED"],
        "Agent payments": check[check["reason_code"] != "MATCHED"],
        "Debt aging": pivot,
        "Debt detail": aged[["debt_id", "agent_id", "channel", "status", "debt_type", "due_date",
                             "days_past_due", "aging_bucket", "remaining"]],
        "Reminder drafts": rem[["agent_id", "amount", "count", "oldest", "max_days", "status"]],
    }
    path = OUT / "payment_ops_report.xlsx"
    money = {"gross_amount", "fee", "expected_settlement", "bank_amount", "difference", "gross_commission",
             "exp_pit", "exp_offset", "exp_net", "paid_net", "paid_pit", "paid_offset", "remaining", "amount"}
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            _format(xw.sheets[name], money)
    print(f"wrote {path.relative_to(ROOT)}")
    return path


if __name__ == "__main__":
    main()
