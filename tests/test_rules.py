import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agent_payments import check_payments, expected_payments  # noqa: E402
from debt_monitor import bucket  # noqa: E402
from rules import load_rules, pit_withheld  # noqa: E402

RULES = load_rules()


def test_withholding_threshold_and_rate():
    t = RULES["withholding"]["threshold_vnd"]
    assert pit_withheld(t - 1, RULES) == 0
    assert pit_withheld(t, RULES) == round(t * RULES["withholding"]["rate"])


def test_debt_offset_never_makes_net_negative():
    comm = pd.DataFrame({"agent_id": ["A", "B"], "gross_commission": [5_000_000, 1_000_000]})
    debts = pd.DataFrame({"agent_id": ["A", "B"], "amount": [10_000_000, 300_000],
                          "due_date": ["2026-01-01", "2026-01-01"]})
    e = expected_payments(comm, debts, RULES).set_index("agent_id")
    assert e.loc["A", "exp_net"] == 0 and e.loc["A", "exp_offset"] == 5_000_000 - e.loc["A", "exp_pit"]
    assert e.loc["B", "exp_net"] == 700_000


def test_future_debt_is_not_offset():
    comm = pd.DataFrame({"agent_id": ["A"], "gross_commission": [5_000_000]})
    debts = pd.DataFrame({"agent_id": ["A"], "amount": [1_000_000], "due_date": ["2099-01-01"]})
    assert expected_payments(comm, debts, RULES)["exp_offset"].iloc[0] == 0


def test_payment_to_unknown_agent_is_flagged():
    comm = pd.DataFrame({"agent_id": ["A"], "gross_commission": [1_000_000]})
    exp = expected_payments(comm, pd.DataFrame(columns=["agent_id", "amount", "due_date"]), RULES)
    paid = pd.DataFrame({"payment_id": ["P1", "P2"], "agent_id": ["A", "ZZ"], "amount_paid": [1_000_000, 50],
                         "pit_withheld": [0, 0], "debt_offset": [0, 0]})
    r = check_payments(exp, paid, RULES).set_index("agent_id")
    assert r.loc["A", "reason_code"] == "MATCHED"
    assert r.loc["ZZ", "reason_code"] == "UNEXPECTED_PAYMENT"


def test_aging_buckets():
    edges = RULES["debt"]["aging_buckets"]
    assert [bucket(d, edges) for d in [-5, 0, 1, 30, 31, 90, 91]] == [
        "Not yet due", "Not yet due", "1-30", "1-30", "31-60", "61-90", "90+"]


def test_several_commission_rows_offset_the_debt_once():
    comm = pd.DataFrame({"agent_id": ["A", "A"], "gross_commission": [1_000_000, 1_000_000]})
    debts = pd.DataFrame({"agent_id": ["A"], "amount": [500_000], "due_date": ["2026-01-01"]})
    e = expected_payments(comm, debts, RULES)
    assert len(e) == 1 and e["exp_offset"].iloc[0] == 500_000


def test_payment_with_no_agent_id_is_flagged_not_dropped():
    comm = pd.DataFrame({"agent_id": ["A"], "gross_commission": [1_000_000]})
    exp = expected_payments(comm, pd.DataFrame(columns=["agent_id", "amount", "due_date"]), RULES)
    paid = pd.DataFrame({"payment_id": ["P1", "P2"], "agent_id": ["A", None], "amount_paid": [1_000_000, 70_000],
                         "pit_withheld": [0, 0], "debt_offset": [0, 0]})
    r = check_payments(exp, paid, RULES).set_index("agent_id")
    assert r.loc["UNKNOWN", "reason_code"] == "UNEXPECTED_PAYMENT"


def test_duplicate_agent_master_rows_are_refused():
    import pytest
    from debt_monitor import age
    agents = pd.DataFrame({"agent_id": ["A", "A"], "channel": ["Agency"] * 2, "status": ["ACTIVE"] * 2})
    debts = pd.DataFrame({"debt_id": ["D1"], "agent_id": ["A"], "remaining": [1], "due_date": ["2026-01-01"]})
    with pytest.raises(ValueError):
        age(debts, agents, RULES)


def test_planted_errors_survive_for_any_seed():
    from generator.generate_agent_data import build
    for seed in range(1, 31):
        f = build(seed)
        paid_ids = set(f["agent_payments"]["agent_id"])
        key = f["injected_errors"]
        assert (f["agent_payments"]["amount_paid"] > 0).all()
        assert set(key.loc[key["error"] != "MISSING_PAYMENT", "agent_id"]) <= paid_ids, seed


def test_commission_with_no_agent_id_is_still_checked():
    comm = pd.DataFrame({"agent_id": ["A", None], "gross_commission": [1_000_000, 800_000]})
    exp = expected_payments(comm, pd.DataFrame(columns=["agent_id", "amount", "due_date"]), RULES)
    paid = pd.DataFrame({"payment_id": ["P1"], "agent_id": ["A"], "amount_paid": [1_000_000],
                         "pit_withheld": [0], "debt_offset": [0]})
    r = check_payments(exp, paid, RULES).set_index("agent_id")
    assert r.loc["UNKNOWN", "reason_code"] == "MISSING_PAYMENT"


def test_generator_runs_with_debt_offset_turned_off():
    import copy
    from generator.generate_agent_data import build
    rules = copy.deepcopy(RULES)
    rules["debt"]["offset_against_commission"] = False
    f = build(7, rules)
    assert "DEBT_NOT_OFFSET" not in set(f["injected_errors"]["error"])
