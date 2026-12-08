import numpy as np
import pandas as pd
import pytest

from alpha_terminal import data, risk, simulation, technicals, valuation
from alpha_terminal.valuation import DCFInputs


@pytest.fixture
def px():
    return data.demo_prices("TEST", days=800, seed=1)


# --------------------------------------------------------------- data
def test_normalize_symbol():
    assert data.normalize_symbol("tcs") == "TCS.NS"
    assert data.normalize_symbol("reliance", "BSE (India)") == "RELIANCE.BO"
    assert data.normalize_symbol("aapl", "US / Global") == "AAPL"
    assert data.normalize_symbol("^nsei") == "^NSEI"
    assert data.normalize_symbol("infy.ns") == "INFY.NS"


def test_demo_prices_ohlc_consistent(px):
    assert (px["High"] >= px[["Open", "Close"]].max(axis=1) - 1e-9).all()
    assert (px["Low"] <= px[["Open", "Close"]].min(axis=1) + 1e-9).all()


# --------------------------------------------------------------- technicals
def test_rsi_bounds_and_extremes(px):
    r = technicals.rsi(px["Close"]).dropna()
    assert r.between(0, 100).all()
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert technicals.rsi(up).iloc[-1] == pytest.approx(100)


def test_macd_hist_identity(px):
    m = technicals.macd(px["Close"])
    assert np.allclose(m["Hist"], m["MACD"] - m["Signal"])


def test_add_all_and_signals(px):
    df = technicals.add_all(px)
    for col in ("SMA200", "RSI14", "BB_Up", "ATR14"):
        assert col in df
    assert "RSI14" in technicals.signals(df)


# --------------------------------------------------------------- risk
def test_max_drawdown_known():
    s = pd.Series([100, 120, 60, 90, 130.0], index=pd.bdate_range("2026-01-01", periods=5))
    mdd, peak, trough = risk.max_drawdown(s)
    assert mdd == pytest.approx(-0.5)
    assert peak == s.index[1] and trough == s.index[2]


def test_var_ordering(px):
    r = risk.simple_returns(px["Close"])
    assert risk.var_historical(r, 0.99) >= risk.var_historical(r, 0.95) > 0
    assert risk.cvar(r, 0.95) >= risk.var_historical(r, 0.95)


def test_beta_of_self_is_one(px):
    r = risk.simple_returns(px["Close"])
    b, a, c = risk.beta_alpha(r, r)
    assert b == pytest.approx(1) and c == pytest.approx(1) and a == pytest.approx(0, abs=1e-12)


def test_summary_keys(px):
    s = risk.summary(px["Close"], px["Close"])
    assert {"Sharpe", "Max drawdown", "Beta", "CVaR 95% (1D)"} <= s.keys()


# --------------------------------------------------------------- valuation
def flat_inputs(**kw):
    base = dict(revenue0=1000.0, growth=(0.0,) * 5, margin_start=0.2, margin_end=0.2, da_pct=0.05,
                capex_pct=0.05, nwc_pct=0.1, tax=0.25, wacc=0.10, g=0.0, net_debt=100.0, shares=10.0)
    base.update(kw)
    return DCFInputs(**base)


def test_dcf_zero_growth_is_perpetuity():
    # FCFF = (200 - 50) * 0.75 = 112.5 every year -> EV = 112.5 / 0.10
    out = valuation.dcf(flat_inputs())
    assert out["ev"] == pytest.approx(1125.0)
    assert out["per_share"] == pytest.approx((1125.0 - 100) / 10)


def test_dcf_rejects_bad_wacc():
    with pytest.raises(ValueError):
        valuation.dcf(flat_inputs(wacc=0.03, g=0.05))


def test_sensitivity_monotone():
    p = flat_inputs(growth=(0.08,) * 5, g=0.04)
    grid = valuation.sensitivity(p, [0.09, 0.10, 0.11], [0.03, 0.04, 0.05])
    assert (grid.diff(axis=0).dropna() < 0).all().all()   # higher WACC -> lower value
    assert (grid.diff(axis=1).dropna(axis=1) > 0).all().all()  # higher g -> higher value


def test_reverse_dcf_roundtrip():
    p = flat_inputs(growth=(0.07,) * 5, g=0.03)
    price = valuation.dcf(p)["per_share"]
    assert valuation.reverse_dcf(p, price) == pytest.approx(0.07, abs=1e-6)


def test_inputs_from_demo_company():
    p = valuation.inputs_from_company(data.demo_company(), price=590)
    assert p.wacc > p.g and p.shares > 0
    assert np.isfinite(valuation.dcf(p)["per_share"])


def test_multiples_range():
    lo, hi = valuation.multiples_range(100, 5, 8, net_debt=50, shares=10, enterprise=True)
    assert (lo, hi) == (45, 75)


# --------------------------------------------------------------- simulation
def test_gbm_mean_matches_theory():
    paths = simulation.gbm_paths(100, mu=0.10, sigma=0.3, days=252, n=40_000, seed=0)
    assert paths.shape == (40_000, 253)
    assert paths[:, -1].mean() == pytest.approx(100 * np.exp(0.10), rel=0.02)


def test_bootstrap_and_stats(px):
    r = risk.simple_returns(px["Close"])
    paths = simulation.bootstrap_paths(r, 100, days=60, n=2000)
    st = simulation.path_stats(paths, 100, {"+20%": 120, "-20%": 80})
    assert 0 <= st["P(gain)"] <= 1 and st["Expected max drawdown"] <= 0
    assert list(simulation.fan(paths).columns) == ["P5", "P25", "P50", "P75", "P95"]


def test_mc_dcf_centred_on_base():
    p = flat_inputs(growth=(0.08,) * 5, g=0.04)
    vals = simulation.mc_dcf(p, n=2000)
    base = valuation.dcf(p)["per_share"]
    assert np.median(vals) == pytest.approx(base, rel=0.15)


def test_scenarios_ordered():
    sc = simulation.scenarios(flat_inputs(growth=(0.08,) * 5, g=0.04))
    v = sc["Value/share"]
    assert v["Bear"] < v["Base"] < v["Bull"]
