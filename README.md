# Financial Reconciliation & Finance Systems Platform

A finance-systems project that matches payment processor records with bank settlements, gives each difference a reason code, and creates balanced accounting entries.

## Business problem

A finance team currently reconciles transactions in spreadsheets. The target system should automatically match records, calculate expected settlement amounts, produce exception reason codes, and generate balanced accounting entries.

## Skills demonstrated

- Finance/accounting process understanding
- Python reconciliation logic
- Exception reason codes
- Double-entry accounting

## V1

```bash
pip install "pandas>=2.2" "numpy>=1.26" "pytest>=8.0"
python src/generator/generate_data.py
python src/reconcile.py
python src/journal.py
pytest -q
```

The V1 uses CSV files so you can understand the business logic before moving the same logic into PostgreSQL. GitHub Actions runs the same scripts through the tests on every push.

## Result

20,000 synthetic payments with 700 differences added on purpose. All 700 are found, each with the correct reason code:

| Status | Payments |
|---|---|
| `MATCHED` | 19,300 |
| `UNDER_SETTLED` | 250 |
| `OVER_SETTLED` | 250 |
| `MISSING_SETTLEMENT` | 200 |

## Known limits

- **The journal does not use the reconciliation result.** It records the expected cash for every payment, also when the bank paid a different amount or nothing. In this data it shows 1,499,974 in cash, but the bank paid 1,486,000. The entries balance, but the cash is wrong for the 700 differences.
- **Refunds and chargebacks are not included.** Orders are generated, but they are not matched.
- **The matching is simple.** Each settlement has one row with the same transaction ID as the payment. Real bank data has batches, duplicates and missing IDs.

`docs/ROADMAP.md` lists the planned next versions.
