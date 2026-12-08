"""NSE MCP integration: parsing, corporate-action adjustment and a full JSON-RPC round trip
against a local fake MCP server that replays real NSE responses."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pandas as pd
import pytest

from alpha_terminal import nse

ROWS = [  # real NSE bhavcopy rows for GUJALKALI (trimmed, deliberately out of order)
    {"symbol": "GUJALKALI", "series": "EQ", "open": 591.9, "high": 591.9, "low": 577.0, "close": 579.7,
     "volume": 47730, "date": "2026-12-07"},
    {"symbol": "GUJALKALI", "series": "EQ", "open": 582.8, "high": 586.55, "low": 578.05, "close": 582.65,
     "volume": 34863, "date": "2026-12-08"},
    {"symbol": "GUJALKALI", "series": "EQ", "open": 583.9, "high": 593.4, "low": 578.45, "close": 588.95,
     "volume": 24951, "date": "2026-12-04"},
]
QUOTE = {"updatedAt": "2026-12-08T13:02:27Z", "stock": {
    "symbol": "GUJALKALI", "series": "EQ", "openPrice": 582.8, "highPrice": 586.55, "lowPrice": 578.05,
    "preClosePrice": 579.7, "lastTradedPrice": 585.6, "change": 5.9, "perChange": 1.02, "volume": 34863,
    "fiftyTwoWeekHigh": 815.0, "fiftyTwoWeekLow": 409.15, "latestTimestamp": "2026-12-08 16:00:27"}}
INDEX_Q = {"index": {"indexName": "NIFTY 50", "last": 25935.35, "previousClose": 25921.2, "percChange": 0.05}}


def test_history_frame_sorts_and_types():
    df = nse.history_frame(ROWS)
    assert list(df.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert df.index.is_monotonic_increasing
    assert df["Close"].iloc[-1] == 582.65


def test_history_frame_prefers_eq_series_and_dedupes():
    rows = ROWS + [dict(ROWS[1], series="BL", close=1.0), dict(ROWS[1])]
    df = nse.history_frame(rows)
    assert len(df) == 3 and df["Close"].iloc[-1] == 582.65


def test_bonus_adjustment_halves_pre_event_prices():
    idx = pd.to_datetime(["2018-09-03", "2018-09-04"])
    px = pd.DataFrame({"Open": [1400.0, 700], "High": [1400.0, 700], "Low": [1400.0, 700],
                       "Close": [1400.0, 700], "Volume": [100.0, 200]}, index=idx)
    out = nse.adjust_for_actions(px, [{"exDate": "2018-09-04", "actionType": "BONUS", "adjustmentFactor": 0.5},
                                      {"exDate": "2018-06-14", "actionType": "DIVIDEND", "adjustmentFactor": 1.0}])
    assert out["Close"].tolist() == [700, 700]
    assert out["Volume"].tolist() == [200, 200]


def test_parse_quote_and_live_bar():
    q = nse.parse_quote(QUOTE)
    assert q["last"] == 585.6 and q["prev"] == 579.7 and q["pct"] == pytest.approx(0.0102)
    df = nse.merge_live_bar(nse.history_frame(ROWS), q)
    assert df["Close"].iloc[-1] == 585.6 and len(df) == 3   # today's bar refreshed, not duplicated


def test_index_quote_parse():
    v, c = nse.parse_index_quote(INDEX_Q)
    assert v == 25935.35 and c == pytest.approx(0.0005)


def test_chunk_ends_walk_back():
    ends = nse._chunk_ends(12, 3, today=pd.Timestamp("2026-12-08").date())
    assert ends == ["2026-12-08", "2026-09-08", "2026-06-08", "2026-03-08"]


def test_disabled_without_urls(monkeypatch):
    monkeypatch.delenv("NSE_LIVE_URL", raising=False)
    monkeypatch.delenv("NSE_BHAVCOPY_URL", raising=False)
    assert not nse.enabled()
    with pytest.raises(nse.NSEUnavailable):
        nse.load_quote("GUJALKALI.NS")


# ---------------------------------------------------------------- fake MCP server
TODAY = pd.Timestamp.today().strftime("%Y-%m-%d")


class _Handler(BaseHTTPRequestHandler):
    sse = False

    def log_message(self, *a):
        pass

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "id" not in msg:  # notification
            self.send_response(202)
            self.end_headers()
            return
        if msg["method"] == "initialize":
            result = {"protocolVersion": nse.PROTOCOL_VERSION, "capabilities": {"tools": {}},
                      "serverInfo": {"name": "fake-nse", "version": "1"}}
        else:
            assert self.headers.get("Mcp-Session-Id") == "s-1"
            name, args = msg["params"]["name"], msg["params"]["arguments"]
            payload = {"cm_get_stock_quote": QUOTE,
                       "cm_get_index_quote": INDEX_Q,
                       "get_index_history": {"data": []},
                       "get_stock_history": {"data": ROWS if args.get("endDate") in (TODAY, "today") else []},
                       "get_corporate_actions": {"actions": []}}[name]
            result = {"content": [{"type": "text", "text": json.dumps(payload)}]}
        body = json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result})
        self.send_response(200)
        self.send_header("Mcp-Session-Id", "s-1")
        if self.sse:
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(f"event: message\ndata: {body}\n\n".encode())
        else:
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body.encode())


@pytest.fixture(params=[False, True], ids=["json", "sse"])
def server(request, monkeypatch):
    handler = type("H", (_Handler,), {"sse": request.param})
    srv = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/mcp"
    monkeypatch.setenv("NSE_LIVE_URL", url)
    monkeypatch.setenv("NSE_BHAVCOPY_URL", url)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setitem(nse.PERIOD_MONTHS, "tiny", 3)
    yield url
    srv.shutdown()


def test_round_trip_quote_and_index(server):
    assert nse.enabled()
    assert nse.load_quote("GUJALKALI.NS")["last"] == 585.6
    v, c = nse.load_index_quote("^NSEI")
    assert v == 25935.35 and c == pytest.approx(0.0005)
    assert nse.status()["live"] == "connected"


def test_round_trip_history_too_short_raises(server):
    # only 3 rows come back, so the loader refuses and the app falls back to Yahoo
    with pytest.raises(nse.NSEUnavailable):
        nse.load_prices("GUJALKALI.NS", "tiny")
