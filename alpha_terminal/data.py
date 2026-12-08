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

    income = safe("financials")
    if income.empty:
        income = safe("income_stmt")
    balance, cashflow = safe("balance_sheet"), safe("cashflow")

    # Yahoo's quote-summary feed (t.info) is often empty or rate-limited on cloud hosts.
    # fast_info uses a different endpoint, so take shares / market cap from it when missing.
    if not info.get("sharesOutstanding") or not info.get("marketCap"):
        try:
            fi = t.fast_info
            for key, attr in (("sharesOutstanding", "shares"), ("marketCap", "market_cap"),
                              ("currentPrice", "last_price"), ("currency", "currency")):
                if not info.get(key):
                    try:
                        v = fi[attr]
                        if v:
                            info[key] = v
                    except Exception:
                        pass
        except Exception:
            pass

    info = fill_ratios(info, income, balance, cashflow, info.get("currentPrice"))
    return Company(symbol, info, income, balance, cashflow)


def _first(s: pd.Series):
    return float(s.iloc[0]) if len(s) else None


def fill_ratios(info: dict, income: pd.DataFrame, balance: pd.DataFrame,
                cashflow: pd.DataFrame, price: float | None = None) -> dict:
    """Fill valuation and profitability ratios that Yahoo left blank, computed from the
    reported annual statements. Values Yahoo did return are never overwritten."""
    out = dict(info or {})

    def need(k):
        v = out.get(k)
        return v is None or (isinstance(v, float) and np.isnan(v))

    rev = _first(row(income, "Total Revenue", "Operating Revenue"))
    ni = _first(row(income, "Net Income Common Stockholders", "Net Income",
                    "Net Income From Continuing Operation Net Minority Interest"))
    ebitda = _first(row(income, "EBITDA", "Normalized EBITDA"))
    ebit = _first(row(income, "Operating Income", "EBIT"))
    eps = _first(row(income, "Diluted EPS", "Basic EPS"))
    equity = _first(row(balance, "Stockholders Equity", "Common Stock Equity",
                        "Total Equity Gross Minority Interest"))
    assets = _first(row(balance, "Total Assets"))
    debt = _first(row(balance, "Total Debt"))
    cash = _first(row(balance, "Cash Cash Equivalents And Short Term Investments",
                      "Cash And Cash Equivalents"))
    shares_bs = _first(row(balance, "Ordinary Shares Number", "Share Issued"))
    divs = _first(row(cashflow, "Cash Dividends Paid", "Common Stock Dividend Paid"))

    if need("sharesOutstanding") and shares_bs:
        out["sharesOutstanding"] = shares_bs
    shares = out.get("sharesOutstanding")
    if need("marketCap") and price and shares:
        out["marketCap"] = price * shares
    mcap = out.get("marketCap")
    if need("totalRevenue") and rev:
        out["totalRevenue"] = rev
    if need("totalDebt") and debt is not None:
        out["totalDebt"] = debt
    if need("totalCash") and cash is not None:
        out["totalCash"] = cash
    if need("ebitda") and ebitda:
        out["ebitda"] = ebitda
    if need("enterpriseValue") and mcap:
        out["enterpriseValue"] = mcap + (out.get("totalDebt") or 0) - (out.get("totalCash") or 0)
    ev = out.get("enterpriseValue")

    if need("trailingEps") and eps:
        out["trailingEps"] = eps
    if need("trailingPE"):
        if price and out.get("trailingEps") and out["trailingEps"] > 0:
            out["trailingPE"] = price / out["trailingEps"]
        elif mcap and ni and ni > 0:
            out["trailingPE"] = mcap / ni
    if need("priceToBook") and mcap and equity and equity > 0:
        out["priceToBook"] = mcap / equity
    if need("enterpriseToEbitda") and ev and ebitda and ebitda > 0:
        out["enterpriseToEbitda"] = ev / ebitda
    if need("enterpriseToRevenue") and ev and rev:
        out["enterpriseToRevenue"] = ev / rev
    if need("returnOnEquity") and ni is not None and equity and equity > 0:
        out["returnOnEquity"] = ni / equity
    if need("returnOnAssets") and ni is not None and assets:
        out["returnOnAssets"] = ni / assets
    if need("operatingMargins") and ebit is not None and rev:
        out["operatingMargins"] = ebit / rev
    if need("profitMargins") and ni is not None and rev:
        out["profitMargins"] = ni / rev
    if need("debtToEquity") and debt is not None and equity and equity > 0:
        out["debtToEquity"] = debt / equity * 100          # Yahoo reports this in percent
    if need("dividendYield") and divs and mcap:
        out["dividendYield"] = abs(divs) / mcap
    return out


MONITOR = {
    "NSE (India)": [("NIFTY", "^NSEI"), ("SENSEX", "^BSESN"), ("BANKNIFTY", "^NSEBANK"), ("INDIA VIX", "^INDIAVIX"),
                    ("USDINR", "INR=X"), ("BRENT", "BZ=F"), ("GOLD", "GC=F"), ("S&P 500", "^GSPC")],
    "US / Global": [("S&P 500", "^GSPC"), ("NASDAQ", "^IXIC"), ("DOW", "^DJI"), ("VIX", "^VIX"),
                    ("UST 10Y", "^TNX"), ("BRENT", "BZ=F"), ("GOLD", "GC=F")],
}
MONITOR["BSE (India)"] = MONITOR["NSE (India)"]


def load_news(symbol: str, n: int = 12) -> list[dict]:
    """Headlines from yfinance; handles both the old flat and the newer nested schema."""
    import yfinance as yf

    items = yf.Ticker(symbol).news or []
    out = []
    for it in items[:n]:
        c = it.get("content", it)
        url = (c.get("canonicalUrl") or {}).get("url") if isinstance(c.get("canonicalUrl"), dict) else c.get("link")
        prov = c.get("provider")
        pub = prov.get("displayName") if isinstance(prov, dict) else c.get("publisher", "")
        ts = c.get("pubDate") or c.get("providerPublishTime")
        try:
            ts = pd.to_datetime(ts, unit="s") if isinstance(ts, (int, float)) else pd.to_datetime(ts)
        except Exception:
            ts = None
        if c.get("title"):
            out.append({"title": c["title"], "publisher": pub or "", "url": url or "", "time": ts})
    return out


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
