"""Official NSE data through the NSE Live and NSE Bhavcopy MCP servers.

Both servers speak the Model Context Protocol over streamable HTTP and need no login,
so the app calls them directly with plain JSON-RPC requests (no MCP SDK needed).

Configure the two server URLs with environment variables or Streamlit secrets:

    NSE_LIVE_URL      = "https://.../mcp"   # live quotes, live indices
    NSE_BHAVCOPY_URL  = "https://.../mcp"   # daily OHLCV history, corporate actions

When a URL is missing or a server can't be reached, every loader raises and the app
falls back to Yahoo Finance, so the terminal always loads.
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import pandas as pd

PROTOCOL_VERSION = "2025-03-26"

# yfinance benchmark symbol -> (NSE Live name, NSE Bhavcopy history name)
INDEX_NAMES = {
    "^NSEI": ("NIFTY 50", "Nifty 50"),
    "^NSEBANK": ("NIFTY BANK", "Nifty Bank"),
    "^CNXIT": ("NIFTY IT", "Nifty IT"),
    "^INDIAVIX": ("INDIA VIX", "India VIX"),
}

PERIOD_MONTHS = {"1y": 12, "2y": 24, "5y": 60, "10y": 120, "max": 240, "5d": 1}


class NSEUnavailable(RuntimeError):
    """Raised when a server is not configured or returns no usable data."""


def _setting(name: str) -> str | None:
    v = os.environ.get(name)
    if v:
        return v.strip()
    try:  # Streamlit secrets, when running inside Streamlit
        import streamlit as st

        v = st.secrets.get(name)
        return str(v).strip() if v else None
    except Exception:
        return None


def live_url() -> str | None:
    return _setting("NSE_LIVE_URL")


def bhavcopy_url() -> str | None:
    return _setting("NSE_BHAVCOPY_URL")


def enabled() -> bool:
    return bool(live_url() or bhavcopy_url())


# ----------------------------------------------------------------- minimal MCP client
def _parse_body(resp) -> dict:
    """A streamable-HTTP MCP reply is either JSON or a short SSE stream; return the JSON-RPC message."""
    ctype = resp.headers.get("Content-Type", "")
    text = resp.text
    if "text/event-stream" in ctype or text.lstrip().startswith(("event:", "data:")):
        msg = None
        for line in text.splitlines():
            if line.startswith("data:"):
                payload = line[5:].strip()
                if payload:
                    try:
                        cand = json.loads(payload)
                    except ValueError:
                        continue
                    if "result" in cand or "error" in cand:
                        msg = cand
        if msg is None:
            raise NSEUnavailable("empty event stream")
        return msg
    return resp.json() if text.strip() else {}


class MCPClient:
    def __init__(self, url: str, timeout: float = 20.0):
        import requests

        self.url = url
        self.timeout = timeout
        self.http = requests.Session()
        self.http.headers.update({"Accept": "application/json, text/event-stream",
                                  "Content-Type": "application/json"})
        self._id = 0
        self._ready = False

    def _post(self, method: str, params: dict | None = None, notify: bool = False) -> dict:
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            self._id += 1
            body["id"] = self._id
        r = self.http.post(self.url, json=body, timeout=self.timeout)
        sid = r.headers.get("Mcp-Session-Id")
        if sid:
            self.http.headers["Mcp-Session-Id"] = sid
        if notify:
            return {}
        r.raise_for_status()
        msg = _parse_body(r)
        if "error" in msg:
            raise NSEUnavailable(str(msg["error"]))
        return msg.get("result", {})

    def _init(self):
        if self._ready:
            return
        self._post("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                  "clientInfo": {"name": "alpha-terminal", "version": "1.1"}})
        try:
            self._post("notifications/initialized", notify=True)
        except Exception:
            pass
        self._ready = True

    def call(self, tool: str, args: dict) -> dict:
        self._init()
        res = self._post("tools/call", {"name": tool, "arguments": args})
        if res.get("isError"):
            raise NSEUnavailable(f"{tool}: {res.get('content')}")
        if isinstance(res.get("structuredContent"), dict):
            return res["structuredContent"]
        for part in res.get("content", []):
            if part.get("type") == "text":
                try:
                    return json.loads(part["text"])
                except ValueError:
                    raise NSEUnavailable(part["text"][:200])
        raise NSEUnavailable(f"{tool}: no content")


def _client(url: str | None) -> MCPClient:
    if not url:
        raise NSEUnavailable("server URL not configured")
    return MCPClient(url)


# ----------------------------------------------------------------- parsing (pure, tested)
def is_nse_symbol(yf_symbol: str) -> bool:
    return yf_symbol.upper().endswith(".NS")


def bare(yf_symbol: str) -> str:
    return yf_symbol.upper().removesuffix(".NS")


def history_frame(rows: list[dict]) -> pd.DataFrame:
    """Bhavcopy rows -> OHLCV frame indexed by date (EQ series, oldest first, no duplicates)."""
    if not rows:
        return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])
    df = pd.DataFrame(rows)
    if "series" in df:
        eq = df[df["series"].isin(["EQ", "BE", "BZ"])]
        df = eq if not eq.empty else df
    df["date"] = pd.to_datetime(df["date"])
    out = (df.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"})
             .set_index("date")[["Open", "High", "Low", "Close", "Volume"]]
             .apply(pd.to_numeric, errors="coerce"))
    out = out[~out.index.duplicated(keep="last")].sort_index()
    out.index.name = None
    return out[out["Close"] > 0]


def adjust_for_actions(px: pd.DataFrame, actions: list[dict]) -> pd.DataFrame:
    """Back-adjust raw bhavcopy prices for splits and bonuses.

    NSE's adjustmentFactor is the multiplier for pre-event prices (1:1 bonus -> 0.5), so every
    bar before an ex-date is multiplied by the factor and its volume divided by it."""
    if px.empty:
        return px
    out = px.copy()
    for a in actions or []:
        f = a.get("adjustmentFactor")
        if a.get("actionType") not in ("SPLIT", "BONUS") or not f or f == 1:
            continue
        ex = pd.Timestamp(a["exDate"])
        before = out.index < ex
        out.loc[before, ["Open", "High", "Low", "Close"]] *= f
        out.loc[before, "Volume"] = out.loc[before, "Volume"] / f
    return out


def index_frame(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    out = (df.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"})
             .set_index("date"))
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        out[c] = pd.to_numeric(out.get(c), errors="coerce")
    out = out[["Open", "High", "Low", "Close", "Volume"]].fillna({"Volume": 0})
    out = out[~out.index.duplicated(keep="last")].sort_index()
    out.index.name = None
    return out


def _chunk_ends(months: int, step: int, today: date | None = None) -> list[str]:
    """End dates for consecutive chunks of `step` months walking back from today."""
    end = pd.Timestamp(today or date.today())
    out = []
    for k in range(0, months, step):
        out.append((end - pd.DateOffset(months=k)).strftime("%Y-%m-%d"))
    return out


# ----------------------------------------------------------------- loaders
def load_prices(yf_symbol: str, period: str = "5y") -> pd.DataFrame:
    """Daily OHLCV from NSE bhavcopy, split/bonus adjusted, plus today's live bar when trading."""
    if not is_nse_symbol(yf_symbol):
        raise NSEUnavailable("not an NSE symbol")
    url = bhavcopy_url()
    sym = bare(yf_symbol)
    months = PERIOD_MONTHS.get(period, 60)
    ends = _chunk_ends(months, 3)

    def fetch(end):
        return _client(url).call("get_stock_history", {"symbol": sym, "months": 3, "endDate": end}).get("data", [])

    with ThreadPoolExecutor(max_workers=6) as ex:
        chunks = list(ex.map(fetch, ends))
    px = history_frame([r for ch in chunks for r in ch])
    if len(px) < 30:
        raise NSEUnavailable(f"too little NSE history for {sym}")
    start = (px.index[0] - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    try:
        ca = _client(url).call("get_corporate_actions",
                               {"symbol": sym, "fromDate": start, "toDate": date.today().isoformat()})
        px = adjust_for_actions(px, ca.get("actions", []))
    except Exception:
        pass  # unadjusted is still correct for the recent window
    try:
        q = load_quote(yf_symbol)
        px = merge_live_bar(px, q)
    except Exception:
        pass
    return px


def merge_live_bar(px: pd.DataFrame, q: dict) -> pd.DataFrame:
    """Append or refresh today's bar from a live quote."""
    if not q or not q.get("last"):
        return px
    ts = pd.Timestamp(q["time"]).normalize() if q.get("time") else pd.Timestamp(date.today())
    bar = pd.DataFrame({"Open": [q.get("open") or q["last"]], "High": [q.get("high") or q["last"]],
                        "Low": [q.get("low") or q["last"]], "Close": [q["last"]], "Volume": [q.get("volume") or 0]},
                       index=[ts])
    if len(px) and px.index[-1] > ts:
        return px
    return pd.concat([px[px.index != ts], bar]).sort_index()


def parse_quote(raw: dict) -> dict:
    s = raw.get("stock") or raw
    if not s or not s.get("lastTradedPrice"):
        raise NSEUnavailable("no live quote")
    return {"last": float(s["lastTradedPrice"]), "prev": float(s.get("preClosePrice") or 0) or None,
            "open": s.get("openPrice"), "high": s.get("highPrice"), "low": s.get("lowPrice"),
            "change": s.get("change"), "pct": (s.get("perChange") or 0) / 100, "volume": s.get("volume"),
            "hi52": s.get("fiftyTwoWeekHigh"), "lo52": s.get("fiftyTwoWeekLow"),
            "time": s.get("latestTimestamp"), "source": "NSE live"}


def load_quote(yf_symbol: str) -> dict:
    if not is_nse_symbol(yf_symbol):
        raise NSEUnavailable("not an NSE symbol")
    return parse_quote(_client(live_url()).call("cm_get_stock_quote", {"symbol": bare(yf_symbol)}))


def load_index_history(yf_symbol: str, period: str = "5y") -> pd.DataFrame:
    if yf_symbol not in INDEX_NAMES:
        raise NSEUnavailable("index not on NSE")
    url = bhavcopy_url()
    name = INDEX_NAMES[yf_symbol][1]
    ends = _chunk_ends(PERIOD_MONTHS.get(period, 60), 12)

    def fetch(end):
        return _client(url).call("get_index_history", {"indexName": name, "months": 12, "endDate": end}).get("data", [])

    with ThreadPoolExecutor(max_workers=6) as ex:
        chunks = list(ex.map(fetch, ends))
    df = index_frame([r for ch in chunks for r in ch])
    if len(df) < 30:
        raise NSEUnavailable("too little index history")
    return df


def parse_index_quote(raw: dict) -> tuple[float, float]:
    i = raw.get("index") or raw
    if not i or i.get("last") is None:
        raise NSEUnavailable("no index quote")
    return float(i["last"]), float(i.get("percChange") or 0) / 100


def load_index_quote(yf_symbol: str) -> tuple[float, float]:
    if yf_symbol not in INDEX_NAMES:
        raise NSEUnavailable("index not on NSE")
    raw = _client(live_url()).call("cm_get_index_quote", {"indexName": INDEX_NAMES[yf_symbol][0]})
    return parse_index_quote(raw)


def status() -> dict:
    """Which NSE servers are configured and answering (for the status bar / settings)."""
    out = {}
    for name, url, tool, args in (("live", live_url(), "cm_get_index_quote", {"indexName": "NIFTY 50"}),
                                  ("history", bhavcopy_url(), "get_index_history",
                                   {"indexName": "Nifty 50", "months": 1, "endDate": "today"})):
        if not url:
            out[name] = "not configured"
            continue
        try:
            _client(url).call(tool, args)
            out[name] = "connected"
        except Exception as e:  # noqa: BLE001
            out[name] = f"error: {str(e)[:80]}"
    out["checked"] = datetime.now().strftime("%H:%M")
    return out
