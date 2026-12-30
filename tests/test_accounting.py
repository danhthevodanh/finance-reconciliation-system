import pandas as pd


def test_double_entry_identity():
    gross = 100.0
    fee = 3.0
    cash = gross - fee
    assert round(cash + fee - gross, 2) == 0.0
