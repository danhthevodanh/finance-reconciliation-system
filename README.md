# Financial Reconciliation & Finance Systems Platform

A finance-systems project that automates matching between orders, payment processor records, bank settlements, refunds, and chargebacks.

## Business problem

A finance team currently reconciles transactions in spreadsheets. The system should automatically match records, calculate expected settlement amounts, produce exception reason codes, and generate balanced accounting entries.

## Skills demonstrated

- Finance/accounting process understanding
- SQL/Python reconciliation logic
- Controls and exception management
- Double-entry accounting
- Data quality and auditability
- Finance systems / ERP thinking

## V1

```bash
python src/generator/generate_data.py
python src/reconcile.py
python src/journal.py
pytest -q
```

The V1 uses CSV files so you can understand the business logic before moving the same logic into PostgreSQL.
