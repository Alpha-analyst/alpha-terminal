import numpy as np
import pytest

from alpha_terminal import lbo, options
from alpha_terminal.lbo import LBOInputs


def base(**kw):
    d = dict(ebitda0=100.0)
    d.update(kw)
    return LBOInputs(**d)


def test_sources_equal_uses():
    su = lbo.run(base())["sources_uses"]
    assert su["Amount"].iloc[-1] == pytest.approx(su["Use amount"].iloc[-1])


def test_irr_consistent_with_moic():
    r = lbo.run(base())
    assert r["irr"] == pytest.approx(r["moic"] ** (1 / 5) - 1)


def test_debt_never_negative_and_bridge_adds_up():
    r = lbo.run(base(ebitda_growth=0.2, senior_x=1.0, sub_x=0.0))
    assert (r["schedule"]["Senior close"] >= -1e-9).all()
    b = r["bridge"]
    parts = b["Entry equity"] + b["EBITDA growth"] + b["Multiple expansion"] + b["Debt paydown & cash"] + b["Fees"]
    assert parts == pytest.approx(b["Exit equity"])


def test_leverage_boosts_irr_when_returns_exceed_cost_of_debt():
    low = lbo.run(base(senior_x=1.0, sub_x=0.0))["irr"]
    high = lbo.run(base(senior_x=4.0, sub_x=1.0))["irr"]
    assert high > low


def test_too_much_debt_rejected():
    with pytest.raises(ValueError):
        lbo.run(base(entry_multiple=4.0, senior_x=4.0, sub_x=1.0))


def test_irr_grid_shape_and_direction():
    g = lbo.irr_grid(base(), [7, 8, 9], [7, 8, 9])
    assert g.shape == (3, 3)
    assert g.iloc[0, 2] > g.iloc[2, 0]   # buy cheap, sell rich beats the reverse


def test_put_call_parity():
    S, K, T, r, s, q = 100, 95, 0.5, 0.07, 0.3, 0.02
    c = options.price(S, K, T, r, s, q, "call")
    p = options.price(S, K, T, r, s, q, "put")
    assert c - p == pytest.approx(S * np.exp(-q * T) - K * np.exp(-r * T))


def test_implied_vol_roundtrip():
    px = options.price(100, 110, 0.25, 0.06, 0.42, 0, "put")
    assert options.implied_vol(px, 100, 110, 0.25, 0.06, 0, "put") == pytest.approx(0.42, abs=1e-6)


def test_greeks_signs():
    c = options.greeks(100, 100, 0.5, 0.06, 0.3, 0, "call")
    p = options.greeks(100, 100, 0.5, 0.06, 0.3, 0, "put")
    assert 0 < c["Delta"] < 1 and -1 < p["Delta"] < 0
    assert c["Gamma"] == pytest.approx(p["Gamma"]) and c["Vega"] > 0
    assert c["Delta"] - p["Delta"] == pytest.approx(1)


def test_expired_option_is_intrinsic():
    assert options.price(120, 100, 0, 0.05, 0.3) == 20


# --------------------------------------------------------------- command line + theme
from alpha_terminal import commands, theme
import pandas as pd


def test_command_parsing():
    assert commands.parse("tcs dcf") == {"ticker": "TCS", "function": "DCF", "exchange": None}
    assert commands.parse("AAPL US Equity GP <GO>") == {"ticker": "AAPL", "function": "GP", "exchange": "US / Global"}
    assert commands.parse("LBO") == {"ticker": None, "function": "LBO", "exchange": None}
    assert commands.parse("reliance bse")["exchange"] == "BSE (India)"


def test_grid_renders_and_escapes():
    df = pd.DataFrame({"A": [1.0, -2.0], "B": ["<x>", None]}, index=["r1", "r2"])
    h = theme.grid(df, {"A": lambda v: f"{v:.1f}"}, color_cols=("A",))
    assert "&lt;x&gt;" in h and "class='dn'" in h and "—" in h


def test_kpi_cards_and_tab_labels():
    h = theme.kpis([("IRR", "21.0%", "up"), ("MOIC", "2.59x")])
    assert h.count("class=\"kpi\"") == 2 and "class=\"up\"" in h
    assert set(commands.TAB_LABELS) == set(commands.FUNCTIONS)
