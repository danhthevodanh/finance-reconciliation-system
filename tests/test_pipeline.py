import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def test_every_injected_exception_is_found_and_journal_balances():
    for script in ["src/generator/generate_data.py", "src/reconcile.py", "src/journal.py"]:
        subprocess.run([sys.executable, str(ROOT / script)], check=True)

    results = pd.read_csv(ROOT / "data/output/reconciliation_results.csv")
    assert results["reconciliation_status"].value_counts().to_dict() == {
        "MATCHED": 19_300,
        "UNDER_SETTLED": 250,
        "OVER_SETTLED": 250,
        "MISSING_SETTLEMENT": 200,
    }

    journal = pd.read_csv(ROOT / "data/output/journal_entries.csv")
    assert len(journal) == 60_000
    assert round(journal["debit"].sum() - journal["credit"].sum(), 2) == 0
