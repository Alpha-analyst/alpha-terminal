"""Return and risk analytics."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

TRADING_DAYS = 252


def log_returns(prices: pd.Series) -> pd.Series:
    return np.log(prices / prices.shift()).dropna()


def simple_returns(prices: pd.Series) -> pd.Series:
    return prices.pct_change().dropna()


def ann_return(prices: pd.Series) -> float:
    years = len(prices) / TRADING_DAYS
    return (prices.iloc[-1] / prices.iloc[0]) ** (1 / years) - 1 if years > 0 else np.nan


def ann_vol(r: pd.Series) -> float:
    return float(r.std() * np.sqrt(TRADING_DAYS))


def sharpe(r: pd.Series, rf: float = 0.0) -> float:
    ex = r - rf / TRADING_DAYS
    sd = ex.std()
    return float(ex.mean() / sd * np.sqrt(TRADING_DAYS)) if sd > 0 else np.nan


def sortino(r: pd.Series, rf: float = 0.0) -> float:
    ex = r - rf / TRADING_DAYS
    downside = np.sqrt((np.minimum(ex, 0) ** 2).mean())
    return float(ex.mean() / downside * np.sqrt(TRADING_DAYS)) if downside > 0 else np.nan


def drawdown(prices: pd.Series) -> pd.Series:
    return prices / prices.cummax() - 1


def max_drawdown(prices: pd.Series) -> tuple[float, pd.Timestamp, pd.Timestamp]:
    dd = drawdown(prices)
    trough = dd.idxmin()
    peak = prices.loc[:trough].idxmax()
    return float(dd.min()), peak, trough


def beta_alpha(r: pd.Series, rb: pd.Series) -> tuple[float, float, float]:
    """Beta, annualised Jensen's alpha (rf=0) and correlation vs a benchmark."""
    j = pd.concat([r, rb], axis=1, join="inner").dropna()
    if len(j) < 30:
        return np.nan, np.nan, np.nan
    x, y = j.iloc[:, 1], j.iloc[:, 0]
    b = float(np.cov(y, x, ddof=1)[0, 1] / x.var(ddof=1))
    a = float((y.mean() - b * x.mean()) * TRADING_DAYS)
    return b, a, float(y.corr(x))


def var_historical(r: pd.Series, level: float = 0.95) -> float:
    """1-period VaR as a positive loss fraction."""
    return float(-np.quantile(r, 1 - level))


def var_parametric(r: pd.Series, level: float = 0.95) -> float:
    return float(-(r.mean() + stats.norm.ppf(1 - level) * r.std()))


def cvar(r: pd.Series, level: float = 0.95) -> float:
    """Expected shortfall: average loss beyond the historical VaR."""
    cut = np.quantile(r, 1 - level)
    return float(-r[r <= cut].mean())


def rolling_vol(r: pd.Series, n: int = 63) -> pd.Series:
    return r.rolling(n).std() * np.sqrt(TRADING_DAYS)


def summary(prices: pd.Series, bench: pd.Series | None = None, rf: float = 0.0) -> dict:
    r = simple_returns(prices)
    mdd, peak, trough = max_drawdown(prices)
    out = {
        "CAGR": ann_return(prices),
        "Ann. volatility": ann_vol(r),
        "Sharpe": sharpe(r, rf),
        "Sortino": sortino(r, rf),
        "Max drawdown": mdd,
        "VaR 95% (1D, hist)": var_historical(r, 0.95),
        "VaR 99% (1D, hist)": var_historical(r, 0.99),
        "CVaR 95% (1D)": cvar(r, 0.95),
        "VaR 95% (1D, normal)": var_parametric(r, 0.95),
        "Skew": float(r.skew()),
        "Excess kurtosis": float(r.kurt()),
    }
    if out["Max drawdown"] < 0:
        out["Calmar"] = out["CAGR"] / abs(out["Max drawdown"])
    if bench is not None and len(bench) > 30:
        b, a, c = beta_alpha(r, simple_returns(bench))
        out.update({"Beta": b, "Alpha (ann.)": a, "Correlation": c})
    out["_dd_peak"], out["_dd_trough"] = peak, trough
    return out


def stress_test(price: float, beta: float, shocks=(-0.05, -0.10, -0.20, -0.30)) -> pd.DataFrame:
    """Beta-implied price under market-wide shocks (CAPM, ignores idiosyncratic risk)."""
    b = 1.0 if beta is None or np.isnan(beta) else beta
    return pd.DataFrame({"Market shock": shocks,
                         "Expected move": [b * s for s in shocks],
                         "Implied price": [price * (1 + b * s) for s in shocks]})
