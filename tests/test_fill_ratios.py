import pandas as pd
import pytest

from alpha_terminal.data import fill_ratios


def _stmts():
    cols = [pd.Timestamp("2026-03-31"), pd.Timestamp("2025-03-31")]
    inc = pd.DataFrame({cols[0]: [1000.0, 200.0, 150.0, 100.0, 10.0],
                        cols[1]: [900.0, 180.0, 130.0, 90.0, 9.0]},
                       index=["Total Revenue", "EBITDA", "Operating Income", "Net Income", "Diluted EPS"])
    bal = pd.DataFrame({cols[0]: [500.0, 1000.0, 200.0, 50.0, 10.0]},
                       index=["Stockholders Equity", "Total Assets", "Total Debt",
                              "Cash And Cash Equivalents", "Ordinary Shares Number"])
    cf = pd.DataFrame({cols[0]: [-20.0]}, index=["Cash Dividends Paid"])
    return inc, bal, cf


def test_fills_blank_info_from_statements():
    inc, bal, cf = _stmts()
    out = fill_ratios({}, inc, bal, cf, price=150.0)
    assert out["marketCap"] == pytest.approx(1500)
    assert out["enterpriseValue"] == pytest.approx(1650)
    assert out["trailingPE"] == pytest.approx(15)
    assert out["priceToBook"] == pytest.approx(3)
    assert out["enterpriseToEbitda"] == pytest.approx(8.25)
    assert out["returnOnEquity"] == pytest.approx(0.2)
    assert out["operatingMargins"] == pytest.approx(0.15)
    assert out["profitMargins"] == pytest.approx(0.10)
    assert out["debtToEquity"] == pytest.approx(40)
    assert out["dividendYield"] == pytest.approx(20 / 1500)


def test_never_overwrites_yahoo_values():
    inc, bal, cf = _stmts()
    out = fill_ratios({"trailingPE": 22.0, "marketCap": 9999.0}, inc, bal, cf, price=150.0)
    assert out["trailingPE"] == 22.0
    assert out["marketCap"] == 9999.0


def test_empty_everything_is_safe():
    out = fill_ratios({}, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), None)
    assert "trailingPE" not in out
