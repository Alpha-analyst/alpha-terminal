"""Technical indicators on a price DataFrame (Open/High/Low/Close/Volume)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    """Wilder's RSI (0-100)."""
    d = s.diff()
    gain = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0).where(gain.notna())


def macd(s: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(s, fast) - ema(s, slow)
    sig = ema(line, signal)
    return pd.DataFrame({"MACD": line, "Signal": sig, "Hist": line - sig})


def bollinger(s: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = sma(s, n)
    sd = s.rolling(n).std()
    return pd.DataFrame({"BB_Mid": mid, "BB_Up": mid + k * sd, "BB_Low": mid - k * sd})


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev = df["Close"].shift()
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - prev).abs(), (df["Low"] - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def add_all(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    c = out["Close"]
    for n in (20, 50, 200):
        out[f"SMA{n}"] = sma(c, n)
    out["RSI14"] = rsi(c)
    out = out.join(macd(c)).join(bollinger(c))
    out["ATR14"] = atr(out)
    return out


def signals(df: pd.DataFrame) -> dict:
    """Plain-language read of the latest bar. Expects add_all() output."""
    last = df.iloc[-1]
    c = last["Close"]
    sig = {}
    for n in (50, 200):
        v = last.get(f"SMA{n}")
        if pd.notna(v):
            sig[f"vs SMA{n}"] = ("Above" if c > v else "Below", f"{(c / v - 1) * 100:+.1f}%")
    r = last.get("RSI14")
    if pd.notna(r):
        sig["RSI14"] = ("Overbought" if r > 70 else "Oversold" if r < 30 else "Neutral", f"{r:.0f}")
    if pd.notna(last.get("MACD")):
        sig["MACD"] = ("Bullish" if last["MACD"] > last["Signal"] else "Bearish", f"{last['Hist']:+.2f}")
    if pd.notna(last.get("SMA50")) and pd.notna(last.get("SMA200")):
        sig["Trend"] = ("Golden cross regime" if last["SMA50"] > last["SMA200"] else "Death cross regime", "")
    return sig
