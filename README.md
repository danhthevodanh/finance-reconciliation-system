# Payment Reconciliation & Agent Payment Checks

A month-end payment check that a payments or accounts payable team could run on its own laptop:

1. **Bank reconciliation.** Match 20,000 processor payments with bank settlements and give every difference a reason code.
2. **Journal entries.** Post balanced entries that book cash at what the bank actually paid, with shortfalls and overpayments in their own accounts.
3. **Agent commission payments.** Recalculate each agent's net payment (commission, minus tax withheld, minus debt recovered) and compare it with the payment file.
4. **Debt monitoring.** Age what agents still owe and draft reminders for terminated agents. Nothing is sent.
5. **SQL and Excel.** Run the same checks in SQL on a local SQLite database, and write one Excel workbook for review.
6. **Exception notes with a data policy.** Write a short note per exception, with rules only (default), a local AI model, or an outside AI API that is refused unless the policy allows it.

Everything runs locally on synthetic data. No account, server or internet connection is needed.

## Run it

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install "pandas>=2.2" "numpy>=1.26" "openpyxl>=3.1" "pytest>=8.0"
python run_all.py                  # all steps, about 10 seconds
python -m pytest -q                # 23 tests
```

Outputs land in `data/output/`: CSV files for each step, `finance.db` (SQLite) and `payment_ops_report.xlsx`.

## Results on the synthetic data

**Bank reconciliation:** 700 differences were added on purpose, and all 700 are found with the right reason code.

| Status | Payments |
|---|---|
| `MATCHED` | 19,300 |
| `UNDER_SETTLED` | 250 |
| `OVER_SETTLED` | 250 |
| `MISSING_SETTLEMENT` | 200 |

**Journal:** cash is booked at 1,486,000.47, the amount the bank paid, and every shortfall shows up in Processor Claims Receivable. (Version 0.1 booked expected cash, 1,499,974, which hid the differences.)

**Agent payments:** 600 agents, 564 payment rows, 51 errors added on purpose. All 51 are found with the right reason code:

| Reason code | Agents | Paid minus expected (VND) |
|---|---|---|
| `TAX_NOT_WITHHELD` | 15 | +14,832,500 |
| `AMOUNT_MISMATCH` | 12 | +503,000 |
| `MISSING_PAYMENT` | 10 | −81,528,500 |
| `DUPLICATE_PAYMENT` | 8 | +32,089,400 |
| `DEBT_NOT_OFFSET` | 6 | +40,465,200 |

**Debt aging:** 356 million VND still owed after this month's offsets, 212 million of it more than 90 days past due. 20 terminated agents get a reminder draft.

## How the agent payment check works

```
gross commission                        from the commission system (commissions.csv)
- personal income tax withheld          rate and threshold in config/payment_rules.toml
- debt recovered                        advances and clawbacks that are due, up to what is left
= net amount to pay                     compared with agent_payments.csv
```

The rules live in `config/payment_rules.toml`. The withholding rate (10%) and threshold (2,000,000 VND) are example values for the demo; check them against current tax guidance and company policy before using this on real data.

## Data governance and AI

Payment files hold names, bank accounts and tax codes, so the AI step follows `config/data_policy.toml`:

| Setting | Default | What it does |
|---|---|---|
| `provider` | `none` | `none` writes rule-based notes; `ollama` uses a model on this machine; `api` uses an OpenAI-compatible service |
| `allow_external_ai` | `false` | Any provider that would send data off the machine is refused until this is `true` |
| `restricted` | names, bank accounts, tax codes | Never sent to any model, local or not |
| `pseudonymize` | `agent_id` | Replaced with a token before sending and mapped back locally |
| `allowed` | reason codes and amounts | Every other column is dropped |
| audit log | `data/output/ai_audit_log.jsonl` | Each request: time, provider, host, columns, row count and a SHA-256 of the payload, never the data |

```bash
python src/ai_assist.py                      # rules only
ollama pull qwen2.5:3b && python src/ai_assist.py --provider ollama
# api: set allow_external_ai = true in the policy, then
# set AI_API_KEY in your environment and run with --provider api
```

The tests check that restricted columns never reach the model, that IDs are tokens, that an outside API is refused by default, and that a remote Ollama server counts as outside.

For free-text fields (for example agent emails), a PII detector such as Microsoft Presidio could replace the column rules.

## Project layout

```
config/            payment rules and data policy (TOML)
sql/               reconciliation and agent payment queries
src/generator/     synthetic data with known errors
src/reconcile.py   bank reconciliation (pandas)
src/journal.py     journal entries from the reconciliation result
src/agent_payments.py, src/debt_monitor.py, src/sql_checks.py, src/excel_report.py
src/governance.py, src/ai_assist.py
run_all.py         runs every step in order
```

## Known limits

- **Synthetic data only.** The errors are planted, so the checks are tested against a known answer, not real-world mess.
- **Matching is one-to-one.** Each settlement has the payment's transaction ID. Real bank files have batches, duplicates and missing IDs.
- **Refunds and chargebacks are not matched yet.**
- **Debt aging assumes the expected offsets were applied**, not the offsets in the payment file.
- **The Ollama and API paths are tested with a fake model**, not a live one.

`docs/ROADMAP.md` lists the next versions.
