"""Terminal command line: 'TCS DCF', 'AAPL US GP', 'LBO', 'HELP'."""
from __future__ import annotations

FUNCTIONS = {
    "DES": "Description & launchpad",
    "GP": "Graph price · technicals",
    "FA": "Financial analysis",
    "DCF": "Discounted cash flow",
    "LBO": "Leveraged buyout",
    "MC": "Monte Carlo simulation",
    "RISK": "Risk analytics",
    "OVME": "Option valuation",
    "COMP": "Peer comparables",
    "N": "News",
}

TAB_LABELS = {"DES": "Overview", "GP": "Chart", "FA": "Financials", "DCF": "Valuation", "LBO": "Buyout",
              "MC": "Simulation", "RISK": "Risk", "OVME": "Options", "COMP": "Peers", "N": "News"}

# market keywords -> exchange label used by data.EXCHANGE_SUFFIX
MARKETS = {"IN": "NSE (India)", "NSE": "NSE (India)", "IS": "NSE (India)",
           "BSE": "BSE (India)", "IB": "BSE (India)",
           "US": "US / Global", "UQ": "US / Global", "UN": "US / Global"}
NOISE = {"EQUITY", "<GO>", "GO", "<EQUITY>"}


def parse(cmd: str) -> dict:
    """Return {'ticker', 'function', 'exchange'}; any key may be None."""
    out = {"ticker": None, "function": None, "exchange": None}
    toks = [t for t in cmd.upper().replace(",", " ").split() if t not in NOISE]
    rest = []
    for t in toks:
        if t in FUNCTIONS and out["function"] is None:
            out["function"] = t
        elif t in MARKETS and out["exchange"] is None:
            out["exchange"] = MARKETS[t]
        else:
            rest.append(t)
    if rest:
        out["ticker"] = rest[0]
    return out
