"""Market and fundamentals data loaders.

Live data comes from Yahoo Finance through ``yfinance`` (imported lazily so the
analytics modules and tests work without it). If a download fails, the app can
fall back to a reproducible synthetic dataset (demo mode).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

EXCHANGE_SUFFIX = {"NSE (India)": ".NS", "BSE (India)": ".BO", "US / Global": ""}

BENCHMARKS = {
    "NSE (India)": "^NSEI",   # Nifty 50
    "BSE (India)": "^BSESN",  # Sensex
    "US / Global": "^GSPC",   # S&P 500
}


def normalize_symbol(symbol: str, exchange: str = "NSE (India)") -> str:
    """Turn 'tcs' + NSE into 'TCS.NS'. Symbols that already carry a suffix or
    start with '^' (indices) are left alone."""
    s = symbol.strip().upper()
    if not s:
        raise ValueError("Empty symbol")
    if s.startswith("^") or "." in s:
        return s
    return s + EXCHANGE_SUFFIX.get(exchange, "")


@dataclass
class Company:
    symbol: str
    info: dict = field(default_factory=dict)
    income: pd.DataFrame = field(default_factory=pd.DataFrame)   # rows = items, cols = years
    balance: pd.DataFrame = field(default_factory=pd.DataFrame)
    cashflow: pd.DataFrame = field(default_factory=pd.DataFrame)
    demo: bool = False

    def get(self, key, default=None):
        v = self.info.get(key, default)
        return default if v is None else v


def row(df: pd.DataFrame, *names: str) -> pd.Series:
    """First matching line item from a financial statement, newest year first.
    Returns an empty Series if none of the names exist."""
    if df is None or df.empty:
        return pd.Series(dtype=float)
    for n in names:
        if n in df.index:
            return pd.to_numeric(df.loc[n], errors="coerce").dropna()
    return pd.Series(dtype=float)


# ----------------------------------------------------------------- live data
def load_prices(symbol: str, period: str = "5y") -> pd.DataFrame:
    import yfinance as yf

    df = yf.Ticker(symbol).history(period=period, auto_adjust=True)
    if df is None or df.empty:
        raise ValueError(f"No price data for {symbol}")
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()


def load_company(symbol: str) -> Company:
    import yfinance as yf

    t = yf.Ticker(symbol)
    try:
        info = t.info or {}
    except Exception:
        info = {}

    def safe(attr):
        try:
            v = getattr(t, attr)
            return v if isinstance(v, pd.DataFrame) else pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    return Company(symbol, info, safe("financials"), safe("balance_sheet"), safe("cashflow"))


# ----------------------------------------------------------------- demo data
def demo_prices(symbol: str = "DEMO", days: int = 1260, s0: float = 500.0,
                mu: float = 0.12, sigma: float = 0.30, seed: int | None = None) -> pd.DataFrame:
    """Synthetic OHLCV following geometric Brownian motion. Deterministic per symbol."""
    if seed is None:
        seed = abs(hash(symbol)) % (2**32)
    rng = np.random.default_rng(seed)
    dt = 1 / 252
    r = rng.normal((mu - 0.5 * sigma**2) * dt, sigma * np.sqrt(dt), days)
    close = s0 * np.exp(np.cumsum(r))
    spread = np.abs(rng.normal(0, sigma * np.sqrt(dt) / 2, days))
    high = close * (1 + spread)
    low = close * (1 - spread)
    open_ = np.r_[s0, close[:-1]]
    vol = rng.lognormal(13, 0.4, days).astype(int)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    return pd.DataFrame({"Open": open_, "High": np.maximum.reduce([high, open_, close]),
                         "Low": np.minimum.reduce([low, open_, close]),
                         "Close": close, "Volume": vol}, index=idx)


def demo_company(symbol: str = "DEMO") -> Company:
    years = pd.to_datetime(["2026-03-31", "2025-03-31", "2024-03-31", "2023-03-31"])
    rev = np.array([5400, 4800, 4400, 4100.0]) * 1e7
    ebitda = rev * np.array([0.165, 0.14, 0.13, 0.15])
    ni = ebitda * 0.32
    income = pd.DataFrame([rev, ebitda, ni], index=["Total Revenue", "EBITDA", "Net Income"], columns=years)
    cashflow = pd.DataFrame([rev * 0.09, -rev * 0.12, ebitda * 0.6 - rev * 0.12],
                            index=["Depreciation And Amortization", "Capital Expenditure", "Free Cash Flow"],
                            columns=years)
    balance = pd.DataFrame([rev * 1.1, rev * 0.1, rev * 0.05],
                           index=["Stockholders Equity", "Total Debt", "Cash And Cash Equivalents"],
                           columns=years)
    info = {"longName": f"{symbol} Demo Industries", "sector": "Materials", "industry": "Chemicals",
            "currency": "INR", "sharesOutstanding": 73_400_000, "marketCap": 4.3e10, "beta": 0.9,
            "trailingPE": 18.0, "forwardPE": 15.0, "priceToBook": 0.8, "enterpriseToEbitda": 6.5,
            "returnOnEquity": 0.06, "profitMargins": 0.05, "dividendYield": 0.025,
            "totalDebt": float(rev[0] * 0.1), "totalCash": float(rev[0] * 0.05),
            "longBusinessSummary": "Synthetic company used when live data is unavailable (demo mode)."}
    return Company(symbol, info, income, balance, cashflow, demo=True)
