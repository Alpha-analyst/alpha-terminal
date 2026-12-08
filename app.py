"""Alpha Terminal: a Bloomberg / LSEG-style equity research terminal.

Run:  streamlit run app.py
Type commands like  TCS DCF  ·  RELIANCE GP  ·  AAPL US LBO  ·  HELP
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from scipy import stats

from alpha_terminal import commands, data, lbo, nse, options, risk, simulation, technicals, valuation
from alpha_terminal.theme import (AMBER, BLUE, CSS, GREEN, GREY, LINE, PANEL, RED, TEXT, VIOLET, chg_cls,
                                  fmt_num, grid, kpis, kv, layout, panel, pct)

st.set_page_config(page_title="Alpha Terminal", page_icon="📟", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(CSS, unsafe_allow_html=True)
HEAT = [[0, RED], [0.5, "#111111"], [1, GREEN]]
FN_KEYS = list(commands.FUNCTIONS)

# ------------------------------------------------------------------ state + command line
for k, v in {"ticker": "GUJALKALI", "exchange": "NSE (India)", "fn": "DES", "cmd": "", "help": False}.items():
    st.session_state.setdefault(k, v)


def run_command():
    raw = st.session_state.cmd
    if raw.strip().upper() in ("HELP", "?", "H"):
        st.session_state.help = True
    else:
        c = commands.parse(raw)
        if c["exchange"]:
            st.session_state.exchange = c["exchange"]
        if c["ticker"]:
            st.session_state.ticker = c["ticker"]
        if c["function"]:
            st.session_state.fn = c["function"]
        st.session_state.help = False
    st.session_state.cmd = ""


# ------------------------------------------------------------------ cached loaders
@st.cache_data(ttl=300, show_spinner=False)
def get_prices_src(sym, period):
    """(prices, is_demo, source). NSE stocks and indices come from the official NSE servers
    when they're configured; everything else, or any NSE failure, falls back to Yahoo."""
    if nse.enabled():
        try:
            if nse.is_nse_symbol(sym):
                return nse.load_prices(sym, period), False, "NSE"
            if sym in nse.INDEX_NAMES:
                return nse.load_index_history(sym, period), False, "NSE"
        except Exception:
            pass
    try:
        return data.load_prices(sym, period), False, "Yahoo"
    except Exception:
        return data.demo_prices(sym), True, "Demo"


def get_prices(sym, period):
    px_, demo_, _ = get_prices_src(sym, period)
    return px_, demo_


@st.cache_data(ttl=60, show_spinner=False)
def get_live_quote(sym):
    try:
        return nse.load_quote(sym) if nse.enabled() and nse.is_nse_symbol(sym) else None
    except Exception:
        return None


@st.cache_data(ttl=600, show_spinner=False)
def get_nse_status():
    return nse.status()


@st.cache_data(ttl=3600, show_spinner=False)
def get_company(sym):
    try:
        c = data.load_company(sym)
        if not c.info and c.income.empty:
            raise ValueError
        return c
    except Exception:
        return data.demo_company(sym)


@st.cache_data(ttl=900, show_spinner=False)
def get_news(sym):
    try:
        return data.load_news(sym)
    except Exception:
        return []


@st.cache_data(ttl=60, show_spinner=False)
def get_monitor(exchange):
    out = []
    for name, s in data.MONITOR.get(exchange, []):
        if nse.enabled() and s in nse.INDEX_NAMES:
            try:
                v, c = nse.load_index_quote(s)
                out.append((name, v, c))
                continue
            except Exception:
                pass
        try:
            c = data.load_prices(s, "5d")["Close"]
            out.append((name, float(c.iloc[-1]), float(c.iloc[-1] / c.iloc[-2] - 1)))
        except Exception:
            out.append((name, None, None))
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def get_mc_dcf(p, n):
    return simulation.mc_dcf(p, n=n)


def html(s):
    st.markdown(s, unsafe_allow_html=True)


def chart(fig, title=None, h=380):
    st.plotly_chart(layout(fig, title, h), use_container_width=True, config={"displaylogo": False})


# ------------------------------------------------------------------ sidebar (settings)
with st.sidebar:
    html("<div class='am' style='font-weight:600'>SETTINGS</div>")
    period = st.selectbox("Price history", ["1y", "2y", "5y", "10y", "max"], index=2)
    rf = st.number_input("Risk-free rate", 0.0, 0.15, 0.068, 0.001, format="%.3f")
    peers_raw = st.text_input("Peers", "TATACHEM, DCMSHRIRAM, CHEMPLASTS")
    if nse.enabled():
        ns = get_nse_status()
        st.caption(f"NSE live: {ns['live']} · NSE history: {ns['history']} (checked {ns['checked']})")
    st.caption("Data: NSE (official) for NSE stocks and indices when connected, else Yahoo Finance · "
               "research & education only")

# ------------------------------------------------------------------ top bar
c1, c2 = st.columns([5, 2])
c1.text_input("cmd", key="cmd", on_change=run_command, label_visibility="collapsed",
              placeholder=f"{st.session_state.ticker} {st.session_state.fn} <GO>   ·   e.g. TCS DCF · AAPL US GP · HELP")
c2.markdown(f"<div class='mu' style='padding-top:9px;text-align:right'>{st.session_state.exchange} · "
            f"{datetime.now():%d-%b-%Y %H:%M}</div>", unsafe_allow_html=True)

mon = get_monitor(st.session_state.exchange)
html("<div class='mon'>" + "".join(
    f"<div><b>{n}</b>{'—' if v is None else f'{v:,.2f}'} "
    f"<span class='{chg_cls(c)}'>{'' if c is None else f'{c * 100:+.2f}%'}</span></div>" for n, v, c in mon) + "</div>")

if st.session_state.help:
    rows = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in commands.FUNCTIONS.items())
    html(panel("HELP · FUNCTIONS", "<table class='kv'>" + rows + "</table>"
               "<div class='mu' style='margin-top:6px'>Syntax: TICKER [MARKET] [FUNCTION] · markets IN, BSE, US · "
               "examples: <span class='am'>INFY DCF</span>, <span class='am'>RELIANCE BSE GP</span>, "
               "<span class='am'>MSFT US LBO</span></div>"))

# ------------------------------------------------------------------ load security
try:
    sym = data.normalize_symbol(st.session_state.ticker, st.session_state.exchange)
except ValueError:
    st.stop()
bench_sym = data.BENCHMARKS[st.session_state.exchange]
with st.spinner(f"Loading {sym}…"):
    px, demo_px, px_src = get_prices_src(sym, period)
    bench, _ = get_prices(bench_sym, period)
    live_q = get_live_quote(sym)
    co = get_company(sym)
demo = demo_px or co.demo
close = px["Close"]
last, prev = float(close.iloc[-1]), float(close.iloc[-2])
if live_q:  # NSE live quote: exact last traded price and previous close
    last = live_q["last"]
    prev = live_q.get("prev") or prev
src_label = {"NSE": "NSE official" + (f" · live {live_q['time'][11:16]}" if live_q and live_q.get("time") else ""),
             "Yahoo": "Yahoo Finance · delayed", "Demo": "DEMO DATA"}[px_src]
# Yahoo's quote-summary feed is often blank on cloud hosts: fill ratios from the statements
# and the latest close, and infer the currency from the exchange suffix.
_info = data.fill_ratios(co.info, co.income, co.balance, co.cashflow, last)
if not _info.get("currency"):
    _info["currency"] = "INR" if sym.endswith((".NS", ".BO")) else "USD"
co = replace(co, info=_info)
cur = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}.get(co.get("currency", ""), "")
chg = last / prev - 1
ta = technicals.add_all(px)
rets = risk.simple_returns(close)
rsum = risk.summary(close, bench["Close"], rf)
hi52, lo52 = close.tail(252).max(), close.tail(252).min()
cr = 1e7 if cur == "₹" else 1e6
unit = "₹ cr" if cur == "₹" else f"{cur}M"

html(f"<div class='hdr'><span class='tk'>{sym.split('.')[0]} {'IN' if sym.endswith(('.NS', '.BO')) else 'US'} Equity</span>"
     f"<span class='nm'>{co.get('longName', sym)}</span><span class='px'>{cur}{last:,.2f}</span>"
     f"<span class='{chg_cls(chg)}'>{last - prev:+,.2f} ({chg * 100:+.2f}%)</span>"
     f"<span class='mu'>Vol {px['Volume'].iloc[-1]:,.0f}</span>"
     f"<span class='mu'>52W {cur}{lo52:,.2f} – {cur}{hi52:,.2f}</span>"
     f"<span class='mu'>{co.get('sector', '')} · {co.get('industry', '')}</span>"
     f"<span class='mu'>as of {close.index[-1]:%d-%b-%Y} · {src_label}</span></div>")
if demo:
    st.warning("DEMO MODE · live data unavailable for this ticker, showing a synthetic dataset.")

fn = st.radio("fn", FN_KEYS, key="fn", horizontal=True, label_visibility="collapsed",
              format_func=lambda f: f"{f} · {commands.TAB_LABELS[f]}")

i0 = co.info
html(kpis([
    ("Market cap", fmt_num(i0.get("marketCap"), cur)),
    ("P/E (TTM)", f"{i0['trailingPE']:.1f}x" if i0.get("trailingPE") else ("n/m · loss" if (i0.get("profitMargins") or 0) < 0 else "—")),
    ("EV/EBITDA", f"{i0['enterpriseToEbitda']:.1f}x" if i0.get("enterpriseToEbitda") else "—"),
    ("P/B", f"{i0['priceToBook']:.2f}x" if i0.get("priceToBook") else "—"),
    ("ROE", pct(i0.get("returnOnEquity"))),
    ("1Y return", pct(close.iloc[-1] / close.iloc[-min(252, len(close))] - 1, sign=True),
     chg_cls(close.iloc[-1] / close.iloc[-min(252, len(close))] - 1)),
    ("Ann. volatility", pct(rsum["Ann. volatility"])),
    ("Max drawdown", pct(rsum["Max drawdown"]), "dn"),
]))


# ================================================================== DES
def f_des():
    l, m, r = st.columns([1.15, 2.2, 1.15])
    i = co.info
    with l:
        html(panel("KEY STATISTICS", kv([
            ("Market cap", fmt_num(i.get("marketCap"), cur)),
            ("Enterprise value", fmt_num(i.get("enterpriseValue"), cur)),
            ("Shares out", fmt_num(i.get("sharesOutstanding"))),
            ("P/E (TTM)", f"{i['trailingPE']:.1f}x" if i.get("trailingPE") else ("n/m · loss" if (i.get("profitMargins") or 0) < 0 else "—")),
            ("P/E (fwd)", f"{i['forwardPE']:.1f}x" if i.get("forwardPE") else "—"),
            ("EV/EBITDA", f"{i['enterpriseToEbitda']:.1f}x" if i.get("enterpriseToEbitda") else "—"),
            ("EV/Sales", f"{i['enterpriseToRevenue']:.2f}x" if i.get("enterpriseToRevenue") else "—"),
            ("P/B", f"{i['priceToBook']:.2f}x" if i.get("priceToBook") else "—"),
            ("Dividend yield", (pct(i.get("dividendYield"), 2) if (i.get("dividendYield") or 0) < 1
                                else f"{i['dividendYield']:.2f}%")),
            ("ROE", pct(i.get("returnOnEquity"))), ("ROA", pct(i.get("returnOnAssets"))),
            ("Operating margin", pct(i.get("operatingMargins"))), ("Net margin", pct(i.get("profitMargins"))),
            ("Debt / equity", f"{i['debtToEquity'] / 100:.2f}x" if i.get("debtToEquity") else "—"),
            ("Beta vs index (calc)", f"{rsum.get('Beta', np.nan):.2f}"),
        ])))
    with m:
        d = close.tail(252)
        fig = go.Figure(go.Scatter(x=d.index, y=d, line=dict(color=AMBER, width=1.6), fill="tozeroy",
                                   fillcolor="rgba(251,139,30,0.08)", name=sym))
        fig.add_hline(y=d.iloc[0], line=dict(color=GREY, dash="dot", width=1))
        fig.update_yaxes(range=[d.min() * 0.95, d.max() * 1.03])
        chart(fig, "GP · 1 YEAR", 300)
        per = {lbl: close.iloc[-1] / close.iloc[-min(n, len(close))] - 1
               for lbl, n in (("1D", 2), ("1W", 5), ("1M", 21), ("3M", 63), ("6M", 126), ("YTD", None),
                              ("1Y", 252), ("3Y", 756)) if n}
        ytd = close[close.index.year == close.index[-1].year]
        per["YTD"] = close.iloc[-1] / ytd.iloc[0] - 1
        html(panel("TOTAL RETURN (PRICE)", "<table class='grid'><tr>" + "".join(f"<th>{k}</th>" for k in per) +
                   "</tr><tr>" + "".join(f"<td class='{chg_cls(v)}'>{v * 100:+.1f}%</td>" for v in per.values()) +
                   "</tr></table>"))
        if i.get("longBusinessSummary"):
            html(panel("DES · BUSINESS", f"<div style='font-size:12.5px;line-height:1.55'>"
                                         f"{i['longBusinessSummary'][:900]}…</div>"))
    with r:
        tgt = i.get("targetMeanPrice")
        html(panel("ANR · ANALYST CONSENSUS", kv([
            ("Rating", str(i.get("recommendationKey", "—")).replace("_", " ").upper()),
            ("Mean score (1=buy, 5=sell)", f"{i['recommendationMean']:.2f}" if i.get("recommendationMean") else "—"),
            ("Analysts", i.get("numberOfAnalystOpinions", "—")),
            ("Target mean", f"{cur}{tgt:,.0f}" if tgt else "—"),
            ("Target high / low", f"{cur}{i['targetHighPrice']:,.0f} / {cur}{i['targetLowPrice']:,.0f}"
             if i.get("targetHighPrice") and i.get("targetLowPrice") else "—"),
            ("Implied upside", pct(tgt / last - 1, sign=True) if tgt else "—", chg_cls(tgt / last - 1) if tgt else ""),
        ])))
        pos = (last - lo52) / (hi52 - lo52) if hi52 > lo52 else 0.5
        html(panel("52-WEEK RANGE", f"<div class='mu'>{cur}{lo52:,.0f}<span style='float:right'>{cur}{hi52:,.0f}</span></div>"
                   f"<div style='position:relative;height:8px;background:#1a1a1a;border:1px solid {LINE};margin:4px 0'>"
                   f"<div style='position:absolute;left:{pos * 100:.1f}%;top:-4px;width:3px;height:14px;background:{AMBER}'></div></div>"
                   f"<div class='mu'>at {pos * 100:.0f}% of range · {pct(last / hi52 - 1, sign=True)} from high</div>"))
        sig = technicals.signals(ta)
        html(panel("TECHNICAL SNAPSHOT", kv([(k, f"{a} {b}".strip(),
                                              "up" if a in ("Above", "Bullish", "Oversold", "Golden cross regime")
                                              else "dn" if a in ("Below", "Bearish", "Overbought", "Death cross regime")
                                              else "") for k, (a, b) in sig.items()])))
        html(panel("RISK SNAPSHOT", kv([("Ann. volatility", pct(rsum["Ann. volatility"])),
                                        ("Sharpe", f"{rsum['Sharpe']:.2f}"),
                                        ("Max drawdown", pct(rsum["Max drawdown"]), "dn"),
                                        ("1D VaR 95%", pct(rsum["VaR 95% (1D, hist)"]), "dn")])))
        news = get_news(sym)[:5]
        if news:
            html(panel("N · TOP NEWS", "<div class='news'>" + "".join(
                f"<div><a href='{n['url']}' target='_blank'>{n['title']}</a><br>"
                f"<span class='mu'>{n['publisher']} · {n['time']:%d-%b %H:%M}</span></div>" if n["time"] is not None else
                f"<div><a href='{n['url']}' target='_blank'>{n['title']}</a></div>" for n in news) + "</div>"))


# ================================================================== GP
def f_gp():
    a, b, c = st.columns([2, 3, 2])
    look = a.radio("Window", ["3M", "6M", "1Y", "2Y", "5Y", "MAX"], index=2, horizontal=True, key="gpw")
    show = b.multiselect("Studies", ["SMA20", "SMA50", "SMA200", "Bollinger", "Volume", "RSI", "MACD"],
                         ["SMA50", "SMA200", "Volume", "RSI", "MACD"])
    kind = c.radio("Type", ["Candle", "OHLC", "Line"], horizontal=True, key="gpt")
    n = {"3M": 63, "6M": 126, "1Y": 252, "2Y": 504, "5Y": 1260}.get(look, len(ta))
    d = ta.tail(n)
    lower = [s for s in ("Volume", "RSI", "MACD") if s in show]
    rows = 1 + len(lower)
    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.015,
                        row_heights=[0.58] + [0.42 / max(len(lower), 1)] * len(lower))
    if kind == "Candle":
        fig.add_candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close, name=sym,
                            increasing_line_color=GREEN, decreasing_line_color=RED, row=1, col=1)
    elif kind == "OHLC":
        fig.add_ohlc(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close, name=sym,
                     increasing_line_color=GREEN, decreasing_line_color=RED, row=1, col=1)
    else:
        fig.add_scatter(x=d.index, y=d.Close, name=sym, line=dict(color=AMBER, width=1.6), row=1, col=1)
    for s, col in (("SMA20", BLUE), ("SMA50", AMBER), ("SMA200", VIOLET)):
        if s in show:
            fig.add_scatter(x=d.index, y=d[s], name=s, line=dict(color=col, width=1.2), row=1, col=1)
    if "Bollinger" in show:
        fig.add_scatter(x=d.index, y=d.BB_Up, name="BB", line=dict(color=GREY, width=0.8, dash="dot"), row=1, col=1)
        fig.add_scatter(x=d.index, y=d.BB_Low, showlegend=False, line=dict(color=GREY, width=0.8, dash="dot"),
                        fill="tonexty", fillcolor="rgba(140,140,140,0.06)", row=1, col=1)
    fig.add_hline(y=last, line=dict(color=AMBER, width=0.8, dash="dot"), row=1, col=1,
                  annotation_text=f"{last:,.2f}", annotation_font_color=AMBER)
    for k, s in enumerate(lower, start=2):
        if s == "Volume":
            fig.add_bar(x=d.index, y=d.Volume, name="Volume", marker_color=np.where(d.Close >= d.Open, GREEN, RED),
                        opacity=0.55, row=k, col=1)
        elif s == "RSI":
            fig.add_scatter(x=d.index, y=d.RSI14, name="RSI 14", line=dict(color=AMBER, width=1.1), row=k, col=1)
            for lvl in (30, 70):
                fig.add_hline(y=lvl, line=dict(color=GREY, dash="dot", width=0.7), row=k, col=1)
        else:
            fig.add_bar(x=d.index, y=d.Hist, name="MACD hist", marker_color=np.where(d.Hist >= 0, GREEN, RED),
                        row=k, col=1)
            fig.add_scatter(x=d.index, y=d.MACD, name="MACD", line=dict(color=BLUE, width=1), row=k, col=1)
            fig.add_scatter(x=d.index, y=d.Signal, name="Signal", line=dict(color=AMBER, width=1), row=k, col=1)
        fig.update_yaxes(title_text=s, row=k, col=1)
    fig.update_layout(xaxis_rangeslider_visible=False)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    chart(fig, f"GP · {sym} · {look}", 720)
    lastrow = ta.iloc[-1]
    html(panel("STUDY VALUES (LAST BAR)", kv([
        ("SMA 20 / 50 / 200", " / ".join(f"{lastrow[c]:,.1f}" if lastrow[c] == lastrow[c] else "—"
                                         for c in ("SMA20", "SMA50", "SMA200"))),
        ("RSI 14", f"{lastrow.RSI14:.1f}"), ("MACD / signal", f"{lastrow.MACD:.2f} / {lastrow.Signal:.2f}"),
        ("Bollinger up / low", f"{lastrow.BB_Up:,.1f} / {lastrow.BB_Low:,.1f}"), ("ATR 14", f"{lastrow.ATR14:,.2f}")])))


# ================================================================== FA
def f_fa():
    rev = data.row(co.income, "Total Revenue").sort_index()
    if rev.empty:
        html(panel("FA", "<div class='mu'>No financial statements available for this ticker.</div>"))
        return
    get = lambda df, *n: data.row(df, *n).reindex(rev.index)
    eb, ni = get(co.income, "EBITDA", "Normalized EBITDA"), get(co.income, "Net Income")
    ebit = get(co.income, "EBIT", "Operating Income")
    fcf, cfo = get(co.cashflow, "Free Cash Flow"), get(co.cashflow, "Operating Cash Flow")
    eq, debt = get(co.balance, "Stockholders Equity", "Common Stock Equity"), get(co.balance, "Total Debt")
    yrs = [x.strftime("FY%y") for x in rev.index]
    t = pd.DataFrame({
        f"Revenue ({unit})": rev / cr, "Growth y/y": rev.pct_change(), f"EBITDA ({unit})": eb / cr,
        "EBITDA margin": eb / rev, f"EBIT ({unit})": ebit / cr, f"Net income ({unit})": ni / cr,
        "Net margin": ni / rev, f"CFO ({unit})": cfo / cr, f"FCF ({unit})": fcf / cr, "FCF conversion": fcf / ni,
        "ROE": ni / eq, "Debt / EBITDA": debt / eb}).T
    t.columns = yrs
    pct_rows = {"Growth y/y", "EBITDA margin", "Net margin", "FCF conversion", "ROE"}
    out = t.copy().astype(object)
    for idx in t.index:
        for c in t.columns:
            v = t.loc[idx, c]
            out.loc[idx, c] = "—" if v != v else (f"{v * 100:.1f}%" if idx in pct_rows else
                                                  f"{v:.2f}x" if idx == "Debt / EBITDA" else f"{v:,.0f}")
    l, r = st.columns([1.3, 1])
    with l:
        html(panel("FA · FINANCIAL HIGHLIGHTS", grid(out), "annual · reported"))
    with r:
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        for s, nm, c in ((rev, "Revenue", "#3a3a3a"), (eb, "EBITDA", AMBER), (ni, "Net income", BLUE),
                         (fcf, "FCF", GREEN)):
            fig.add_bar(x=yrs, y=s.values / cr, name=nm, marker_color=c)
        fig.add_scatter(x=yrs, y=(eb / rev * 100).values, name="EBITDA %", secondary_y=True,
                        line=dict(color=TEXT, width=2), mode="lines+markers")
        fig.update_yaxes(showgrid=False, secondary_y=True, side="left")
        chart(fig, f"REVENUE · EBITDA · NI · FCF ({unit})", 360)
    st.download_button("⬇ Export highlights CSV", t.to_csv().encode(), f"{sym}_FA.csv", "text/csv")
    for title, df in (("INCOME STATEMENT", co.income), ("BALANCE SHEET", co.balance), ("CASH FLOW", co.cashflow)):
        if not df.empty:
            with st.expander(title):
                d = (df / cr).round(1)
                d.columns = [c.strftime("%b-%Y") if hasattr(c, "strftime") else c for c in d.columns]
                st.dataframe(d, use_container_width=True)


# ================================================================== DCF
def f_dcf():
    base = valuation.inputs_from_company(co, last)
    l, r = st.columns([1, 2.6])
    with l:
        html("<div class='pnl-h'>ASSUMPTIONS</div>")
        g1 = st.number_input("Revenue growth Y1", -0.5, 1.0, float(base.growth[0]), 0.005, format="%.3f")
        g5 = st.number_input("Revenue growth Y5", -0.5, 1.0, float(base.growth[-1]), 0.005, format="%.3f")
        m0 = st.number_input("EBITDA margin Y1", 0.0, 0.9, float(base.margin_start), 0.005, format="%.3f")
        m1 = st.number_input("EBITDA margin Y5", 0.0, 0.9, float(base.margin_end), 0.005, format="%.3f")
        da_ = st.number_input("D&A % revenue", 0.0, 0.5, float(base.da_pct), 0.005, format="%.3f")
        cx = st.number_input("Capex % revenue", 0.0, 0.6, float(base.capex_pct), 0.005, format="%.3f")
        nwc = st.number_input("ΔNWC % Δrevenue", 0.0, 0.6, float(base.nwc_pct), 0.01, format="%.2f")
        tax = st.number_input("Tax rate", 0.0, 0.5, float(base.tax), 0.01, format="%.2f")
        wacc = st.number_input("WACC", 0.04, 0.30, float(base.wacc), 0.0025, format="%.4f")
        tg = st.number_input("Terminal growth", 0.0, 0.10, float(base.g), 0.0025, format="%.4f")
        nd = st.number_input(f"Net debt ({unit})", value=float(base.net_debt / cr), format="%.1f") * cr
        sh = st.number_input("Shares (M)", value=float(base.shares / 1e6), format="%.2f") * 1e6
    if wacc <= tg + 0.005:
        tg = wacc - 0.005
        st.warning(f"Terminal growth capped at {tg:.2%} (must stay below WACC).")
    p = replace(base, growth=tuple(np.linspace(g1, g5, 5)), margin_start=m0, margin_end=m1, wacc=wacc, g=tg,
                da_pct=da_, capex_pct=cx, nwc_pct=nwc, tax=tax, net_debt=nd, shares=max(sh, 1))
    res = valuation.dcf(p)
    up = res["per_share"] / last - 1
    implied = valuation.reverse_dcf(p, last)
    sc = simulation.scenarios(p)
    ws = np.round(np.linspace(wacc - 0.02, wacc + 0.02, 5), 4)
    gs = np.round(np.linspace(max(tg - 0.01, 0), tg + 0.01, 5), 4)
    sens = valuation.sensitivity(p, ws, gs)
    with r:
        pw0 = (sc["Value/share"] * pd.Series({"Bear": 0.25, "Base": 0.5, "Bull": 0.25})).sum()
        html(kpis([("Intrinsic value", f"{cur}{res['per_share']:,.0f}"), ("Upside", pct(up, sign=True), chg_cls(up)),
                   ("Prob-weighted", f"{cur}{pw0:,.0f}", chg_cls(pw0 / last - 1)),
                   (f"EV ({unit})", f"{res['ev'] / cr:,.0f}"),
                   ("Implied growth", pct(implied) if implied is not None else "n/a")]))
        a, b, c = st.columns(3)
        with a:
            html(panel("DCF · VALUE", kv([
                ("Intrinsic value / share", f"{cur}{res['per_share']:,.2f}"),
                ("Current price", f"{cur}{last:,.2f}"),
                ("Upside / downside", pct(up, sign=True), chg_cls(up)),
                ("Market-implied growth", pct(implied) if implied is not None else "n/a")])))
        with b:
            html(panel("ENTERPRISE → EQUITY", kv([
                (f"PV of FCFF ({unit})", f"{res['pv_fcff'] / cr:,.0f}"),
                (f"PV of terminal ({unit})", f"{res['pv_tv'] / cr:,.0f}"),
                (f"Enterprise value ({unit})", f"{res['ev'] / cr:,.0f}"),
                (f"Equity value ({unit})", f"{res['equity'] / cr:,.0f}")])))
        with c:
            w = pd.Series({"Bear": 0.25, "Base": 0.5, "Bull": 0.25})
            pw = (sc["Value/share"] * w).sum()
            html(panel("SCENARIOS", kv([(k, f"{cur}{v:,.0f}  ({(v / last - 1) * 100:+.0f}%)", chg_cls(v / last - 1))
                                        for k, v in sc["Value/share"].items()] +
                                       [("Prob-weighted 25/50/25", f"{cur}{pw:,.0f}", chg_cls(pw / last - 1))])))
        t = res["table"].copy()
        money = [x for x in t.columns if x not in ("Growth", "EBITDA margin", "Discount factor")]
        t[money] = t[money] / cr
        f = {x: (lambda v: f"{v:,.0f}") for x in money}
        f.update({"Growth": lambda v: f"{v * 100:.1f}%", "EBITDA margin": lambda v: f"{v * 100:.1f}%",
                  "Discount factor": lambda v: f"{v:.3f}"})
        disp = pd.DataFrame({k: [f[k](v) for v in t[k]] for k in t.columns}, index=t.index).T
        html(panel("FCFF PROJECTION", grid(disp), f"{unit} · TV {pct(res['tv_share'])} of EV"))
        x, y = st.columns(2)
        with x:
            fig = go.Figure(go.Heatmap(z=sens.values / last - 1, x=sens.columns, y=sens.index,
                                       text=sens.round(0).values, texttemplate="%{text:,.0f}", colorscale=HEAT,
                                       zmid=0, showscale=False))
            fig.update_xaxes(title="terminal g", side="bottom")
            fig.update_yaxes(title="WACC", autorange="reversed", side="left")
            chart(fig, "SENSITIVITY · VALUE / SHARE", 300)
        with y:
            fig = go.Figure(go.Waterfall(x=["PV FCFF", "PV TV", "EV", "Net debt", "Equity"],
                                         measure=["relative", "relative", "total", "relative", "total"],
                                         y=[res["pv_fcff"] / cr, res["pv_tv"] / cr, 0, -p.net_debt / cr, 0],
                                         connector=dict(line=dict(color=GREY)),
                                         increasing=dict(marker_color=GREEN), decreasing=dict(marker_color=RED),
                                         totals=dict(marker_color=AMBER)))
            chart(fig, f"EV BRIDGE ({unit})", 300)
    eb0 = res["table"]["EBITDA"].iloc[0]
    bars = {"52-week range": (lo52, hi52),
            "DCF scenarios": (sc["Value/share"].min(), sc["Value/share"].max()),
            "DCF sensitivity": (np.nanmin(sens.values), np.nanmax(sens.values))}
    if co.get("enterpriseToEbitda"):
        mlt = co.get("enterpriseToEbitda")
        bars["EV/EBITDA ±20%"] = valuation.multiples_range(eb0, mlt * .8, mlt * 1.2, p.net_debt, p.shares, True)
    eps = co.get("trailingEps")
    if eps and co.get("trailingPE"):
        bars["P/E ±20%"] = (eps * co.get("trailingPE") * .8, eps * co.get("trailingPE") * 1.2)
    if co.get("targetLowPrice") and co.get("targetHighPrice"):
        bars["Analyst targets"] = (co.get("targetLowPrice"), co.get("targetHighPrice"))
    fig = go.Figure()
    for k, (lbl, (lo, hi)) in enumerate(bars.items()):
        fig.add_bar(y=[lbl], x=[hi - lo], base=[lo], orientation="h",
                    marker_color=[GREY, AMBER, AMBER, BLUE, BLUE, VIOLET][k % 6],
                    hovertemplate=f"{lbl}: {cur}{lo:,.0f} – {cur}{hi:,.0f}<extra></extra>")
    fig.add_vline(x=last, line=dict(color=TEXT, dash="dash"), annotation_text=f"Px {cur}{last:,.0f}")
    fig.update_layout(showlegend=False, hovermode="closest")
    chart(fig, "FOOTBALL FIELD · VALUE / SHARE", 320)
    st.download_button("⬇ Export DCF CSV", res["table"].to_csv().encode(), f"{sym}_DCF.csv", "text/csv")


# ================================================================== LBO
def f_lbo():
    eb_ttm = co.get("ebitda") or (data.row(co.income, "EBITDA").iloc[0] if not data.row(co.income, "EBITDA").empty else None)
    if not eb_ttm or eb_ttm <= 0:
        html(panel("LBO", "<div class='mu'>Needs positive EBITDA; not available for this ticker.</div>"))
        return
    cur_mult = co.get("enterpriseToEbitda") or 8.0
    l, r = st.columns([1, 2.6])
    with l:
        html("<div class='pnl-h'>DEAL ASSUMPTIONS</div>")
        e0 = st.number_input(f"LTM EBITDA ({unit})", value=float(eb_ttm / cr), format="%.1f") * cr
        entry = st.number_input("Entry EV/EBITDA", 1.0, 40.0, float(round(cur_mult * 1.25, 1)), 0.5,
                                help="Default = current multiple + 25% control premium")
        exit_ = st.number_input("Exit EV/EBITDA", 1.0, 40.0, float(round(cur_mult * 1.25, 1)), 0.5)
        yrs = st.slider("Holding period (yrs)", 3, 7, 5)
        g = st.number_input("EBITDA growth", -0.2, 0.5, 0.08, 0.01, format="%.2f")
        upl = st.number_input("Ops uplift (extra growth)", 0.0, 0.2, 0.02, 0.01, format="%.2f")
        sx = st.number_input("Senior debt (x EBITDA)", 0.0, 10.0, 3.0, 0.25)
        bx = st.number_input("Sub debt (x EBITDA)", 0.0, 5.0, 1.0, 0.25)
        sr = st.number_input("Senior rate", 0.0, 0.3, 0.10, 0.005, format="%.3f")
        br = st.number_input("Sub rate", 0.0, 0.3, 0.13, 0.005, format="%.3f")
        cxp = st.number_input("Capex % EBITDA", 0.0, 1.0, 0.30, 0.05)
        fee = st.number_input("Fees % EV", 0.0, 0.1, 0.02, 0.005, format="%.3f")
    p = lbo.LBOInputs(ebitda0=e0, entry_multiple=entry, exit_multiple=exit_, years=yrs, ebitda_growth=g,
                      margin_uplift=upl, senior_x=sx, sub_x=bx, senior_rate=sr, sub_rate=br, capex_pct=cxp,
                      fees_pct=fee)
    try:
        res = lbo.run(p)
    except ValueError as e:
        r.error(str(e))
        return
    with r:
        irr_c = "up" if res["irr"] >= 0.20 else ("" if res["irr"] >= 0.15 else "dn")
        html(kpis([("IRR", pct(res["irr"]), irr_c), ("MOIC", f"{res['moic']:.2f}x", irr_c),
                   (f"Equity in ({unit})", f"{res['equity0'] / cr:,.0f}"),
                   (f"Equity out ({unit})", f"{res['equity_exit'] / cr:,.0f}"),
                   ("Exit leverage", f"{res['schedule']['Net debt / EBITDA'].iloc[-1]:.2f}x")]))
        a, b, c = st.columns(3)
        irr_cls = "up" if res["irr"] >= 0.20 else ("" if res["irr"] >= 0.15 else "dn")
        with a:
            html(panel("RETURNS", kv([("IRR", pct(res["irr"]), irr_cls), ("MOIC", f"{res['moic']:.2f}x", irr_cls),
                                      (f"Equity in ({unit})", f"{res['equity0'] / cr:,.0f}"),
                                      (f"Equity out ({unit})", f"{res['equity_exit'] / cr:,.0f}")]),
                       "hurdle 20% IRR"))
        with b:
            su = res["sources_uses"]
            html(panel("SOURCES & USES", kv([(f"{s}", f"{v / cr:,.0f}") for s, v in zip(su.Sources, su.Amount)] +
                                            [(f"{u}", f"{v / cr:,.0f}") for u, v in zip(su.Uses, su["Use amount"]) if u]),
                       unit))
        with c:
            sch = res["schedule"]
            html(panel("CREDIT", kv([("Entry leverage", f"{sx + bx:.2f}x"),
                                     ("Exit net debt / EBITDA", f"{sch['Net debt / EBITDA'].iloc[-1]:.2f}x"),
                                     ("Min interest cover", f"{sch['Interest cover'].min():.2f}x",
                                      "dn" if sch["Interest cover"].min() < 2 else ""),
                                     ("Equity % of sources", pct(res['equity0'] / su['Amount'].iloc[-1]))])))
        s = sch.copy()
        money = [x for x in s.columns if x not in ("Net debt / EBITDA", "Interest cover")]
        s[money] = s[money] / cr
        s.index = [f"Y{y}" for y in s.index]
        disp = pd.DataFrame({k: [f"{v:,.0f}" if k in money else f"{v:.2f}x" for v in s[k]] for k in s.columns},
                            index=s.index).T
        html(panel("DEBT SCHEDULE · CASH SWEEP", grid(disp), unit))
        x, y = st.columns(2)
        with x:
            br_ = res["bridge"]
            fig = go.Figure(go.Waterfall(x=list(br_), y=[v / cr for v in br_.values()],
                                         measure=["absolute", "relative", "relative", "relative", "relative", "total"],
                                         connector=dict(line=dict(color=GREY)), increasing=dict(marker_color=GREEN),
                                         decreasing=dict(marker_color=RED), totals=dict(marker_color=AMBER)))
            chart(fig, f"VALUE CREATION BRIDGE ({unit})", 320)
        with y:
            eg = np.round(np.linspace(entry - 2, entry + 2, 5), 1)
            xg = np.round(np.linspace(exit_ - 2, exit_ + 2, 5), 1)
            ig = lbo.irr_grid(p, eg, xg)
            fig = go.Figure(go.Heatmap(z=ig.values - 0.20, x=ig.columns, y=ig.index,
                                       text=(ig.values * 100).round(1), texttemplate="%{text}%",
                                       colorscale=HEAT, zmid=0, showscale=False))
            fig.update_xaxes(title="exit multiple")
            fig.update_yaxes(title="entry multiple", autorange="reversed", side="left")
            chart(fig, "IRR · ENTRY × EXIT MULTIPLE (vs 20% hurdle)", 320)
    st.download_button("⬇ Export LBO schedule CSV", sch.to_csv().encode(), f"{sym}_LBO.csv", "text/csv")
    st.caption("Illustrative take-private model on public data: interest on opening balances, 100% senior cash sweep, "
               "no dividends or management rollover.")


# ================================================================== MC
def f_mc():
    a, b, c, d = st.columns(4)
    horizon = a.slider("Horizon (days)", 21, 504, 252, 21)
    nsim = b.select_slider("Paths", [1000, 5000, 10000, 20000], 10000)
    model = c.radio("Model", ["GBM", "Bootstrap"], horizontal=True, key="mcm")
    sigma = d.number_input("σ (ann.)", 0.01, 2.0, float(risk.ann_vol(rets)), 0.01, format="%.3f")
    mu = st.slider("Drift μ (ann.)", -0.30, 0.40, 0.0, 0.01)
    paths = (simulation.gbm_paths(last, mu, sigma, horizon, nsim) if model == "GBM"
             else simulation.bootstrap_paths(rets.tail(756), last, horizon, nsim))
    f = simulation.fan(paths)
    st_ = simulation.path_stats(paths, last, {"52W high": hi52, "52W low": lo52})
    html(kpis([("Median end price", f"{cur}{st_['Median end price']:,.0f}"), ("P(gain)", pct(st_["P(gain)"])),
               ("5% worst return", pct(st_["5% worst return"], sign=True), "dn"),
               ("P(touch 52W high)", pct(st_["P(touch 52W high)"])),
               ("P(touch 52W low)", pct(st_["P(touch 52W low)"]), "dn")]))
    l, r = st.columns([2.4, 1])
    with l:
        x = pd.bdate_range(close.index[-1], periods=horizon + 1)
        fig = go.Figure()
        fig.add_scatter(x=close.index[-252:], y=close.tail(252), name="History", line=dict(color=TEXT, width=1.4))
        for k in range(min(40, nsim)):
            fig.add_scatter(x=x, y=paths[k], line=dict(color=BLUE, width=0.4), opacity=0.22, showlegend=False,
                            hoverinfo="skip")
        for lo_, hi_, a_ in (("P5", "P95", 0.12), ("P25", "P75", 0.28)):
            fig.add_scatter(x=x, y=f[hi_], line=dict(width=0), showlegend=False, hoverinfo="skip")
            fig.add_scatter(x=x, y=f[lo_], fill="tonexty", fillcolor=f"rgba(251,139,30,{a_})", line=dict(width=0),
                            name=f"{lo_}–{hi_}")
        fig.add_scatter(x=x, y=f.P50, name="Median", line=dict(color=AMBER, width=2))
        chart(fig, f"MC · {model} · {nsim:,} PATHS", 430)
    with r:
        html(panel("PATH STATISTICS", kv([(k, f"{cur}{v:,.0f}" if "price" in k else pct(v),
                                           "dn" if "worst" in k or "drawdown" in k else "")
                                          for k, v in st_.items()])))
        end = paths[:, -1]
        fig = go.Figure(go.Histogram(x=end, nbinsx=50, marker_color=AMBER, opacity=0.85))
        fig.add_vline(x=last, line=dict(color=TEXT, dash="dash"))
        chart(fig, "TERMINAL DISTRIBUTION", 255)
    html("<div class='pnl-h'>MONTE CARLO DCF · uncertain WACC, g, growth, margin, capex</div>")
    vals = get_mc_dcf(valuation.inputs_from_company(co, last), 2500)
    vals = vals[np.isfinite(vals)]
    q = np.percentile(vals, [5, 25, 50, 75, 95])
    l, r = st.columns([2.4, 1])
    with l:
        clip = vals[(vals > np.percentile(vals, 1)) & (vals < np.percentile(vals, 99))]
        fig = go.Figure(go.Histogram(x=clip, nbinsx=70, marker_color=BLUE, opacity=0.85))
        fig.add_vline(x=last, line=dict(color=AMBER, dash="dash", width=2), annotation_text="Px")
        chart(fig, None, 280)
    with r:
        html(panel("FAIR VALUE DISTRIBUTION", kv([(f"P{p_}", f"{cur}{v:,.0f}") for p_, v in zip((5, 25, 50, 75, 95), q)] +
                                                 [("P(value > price)", pct((vals > last).mean()))])))


# ================================================================== RISK
def f_risk():
    show = {k: v for k, v in rsum.items() if not k.startswith("_")}
    ratios = {"Sharpe", "Sortino", "Beta", "Correlation", "Skew", "Excess kurtosis", "Calmar"}
    l, m, r = st.columns([1, 1.6, 1.6])
    with l:
        html(panel("RISK SUMMARY", kv([(k, f"{v:.2f}" if k in ratios else pct(v),
                                        "dn" if k.startswith(("VaR", "CVaR", "Max")) else "") for k, v in show.items()])))
        stt = risk.stress_test(last, rsum.get("Beta"))
        html(panel("STRESS · BETA-IMPLIED", kv([(f"Market {s * 100:+.0f}%", f"{cur}{p_:,.0f} ({m_ * 100:+.1f}%)", "dn")
                                               for s, m_, p_ in stt.itertuples(index=False)])))
        pos = st.number_input("Position value", 0.0, value=1_000_000.0, step=100_000.0)
        html(panel("POSITION VaR (1D)", kv([("95% historical", f"{cur}{pos * rsum['VaR 95% (1D, hist)']:,.0f}", "dn"),
                                            ("99% historical", f"{cur}{pos * rsum['VaR 99% (1D, hist)']:,.0f}", "dn"),
                                            ("95% CVaR", f"{cur}{pos * rsum['CVaR 95% (1D)']:,.0f}", "dn")])))
    with m:
        dd = risk.drawdown(close)
        fig = go.Figure(go.Scatter(x=dd.index, y=dd * 100, fill="tozeroy", line=dict(color=RED, width=1),
                                   fillcolor="rgba(255,67,61,0.22)", name="Drawdown %"))
        chart(fig, "UNDERWATER CURVE %", 300)
        xs = np.linspace(rets.min(), rets.max(), 200)
        fig = go.Figure()
        fig.add_histogram(x=rets, nbinsx=80, histnorm="probability density", marker_color="#3a3a3a", name="Daily")
        fig.add_scatter(x=xs, y=stats.norm.pdf(xs, rets.mean(), rets.std()), name="Normal", line=dict(color=AMBER))
        for lvl, c_ in ((0.95, AMBER), (0.99, RED)):
            fig.add_vline(x=-risk.var_historical(rets, lvl), line=dict(color=c_, dash="dash"))
        chart(fig, "RETURN DISTRIBUTION vs NORMAL · VaR 95/99", 300)
    with r:
        rv = risk.rolling_vol(rets, 63)
        jj = pd.concat([rets, risk.simple_returns(bench["Close"])], axis=1, join="inner").dropna()
        rb = jj.iloc[:, 0].rolling(126).cov(jj.iloc[:, 1]) / jj.iloc[:, 1].rolling(126).var()
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_scatter(x=rv.index, y=rv * 100, name="3M vol %", line=dict(color=AMBER))
        fig.add_scatter(x=rb.index, y=rb, name="6M beta", line=dict(color=BLUE), secondary_y=True)
        fig.update_yaxes(showgrid=False, secondary_y=True, side="left")
        chart(fig, "ROLLING VOLATILITY & BETA", 300)
        mret = close.resample("ME").last().pct_change().dropna()
        tbl = pd.DataFrame({"y": mret.index.year, "m": mret.index.month, "r": mret.values}).pivot(
            index="y", columns="m", values="r")
        fig = go.Figure(go.Heatmap(z=tbl.values * 100, x=[datetime(2000, m, 1).strftime("%b") for m in tbl.columns],
                                   y=tbl.index.astype(str), colorscale=HEAT, zmid=0, text=(tbl.values * 100).round(1),
                                   texttemplate="%{text}", showscale=False))
        fig.update_yaxes(side="left")
        chart(fig, "MONTHLY RETURNS %", 300)


# ================================================================== OVME
def f_ovme():
    hv = risk.ann_vol(rets.tail(63))
    step = 50 if last > 2000 else 10 if last > 200 else 5 if last > 50 else 1
    l, r = st.columns([1, 2.6])
    with l:
        html("<div class='pnl-h'>OPTION TERMS</div>")
        kind = st.radio("Type", ["call", "put"], horizontal=True, key="ovk")
        K = st.number_input("Strike", value=float(round(last / step) * step), step=float(step))
        days = st.slider("Days to expiry", 1, 365, 30)
        vol = st.number_input("Volatility (default 3M historical)", 0.01, 3.0, float(round(hv, 4)), 0.01, format="%.4f")
        r_ = st.number_input("Rate", 0.0, 0.2, float(rf), 0.0025, format="%.4f")
        dy = co.get("dividendYield") or 0.0
        q = st.number_input("Dividend yield", 0.0, 0.2, float(dy if dy < 1 else dy / 100), 0.0025, format="%.4f")
        mkt = st.number_input("Market premium (optional, for IV)", 0.0, value=0.0)
    T = days / 365
    prem = options.price(last, K, T, r_, vol, q, kind)
    gk = options.greeks(last, K, T, r_, vol, q, kind)
    iv = options.implied_vol(mkt, last, K, T, r_, q, kind) if mkt > 0 else None
    with r:
        html(kpis([("Premium", f"{cur}{prem:,.2f}"), ("Delta", f"{gk['Delta']:.3f}"), ("Gamma", f"{gk['Gamma']:.4f}"),
                   ("Theta / day", f"{gk['Theta/day']:,.2f}", "dn"), ("Vega", f"{gk['Vega']:,.2f}"),
                   ("Implied vol", pct(iv) if iv else "—")]))
        a, b = st.columns(2)
        with a:
            intrinsic = max(last - K, 0) if kind == "call" else max(K - last, 0)
            html(panel("OVME · BLACK-SCHOLES-MERTON", kv([
                ("Theoretical premium", f"{cur}{prem:,.2f}"), ("Intrinsic / time value", f"{intrinsic:,.2f} / {prem - intrinsic:,.2f}"),
                ("Moneyness (S/K)", f"{last / K:.3f}"), ("Breakeven", f"{cur}{K + prem if kind == 'call' else K - prem:,.2f}"),
                ("Implied vol (from market px)", pct(iv) if iv else "—")])))
        with b:
            html(panel("GREEKS", kv([(k, f"{v:,.4f}") for k, v in gk.items()]), "vega per 1 vol pt · theta per day"))
        S = np.linspace(last * 0.7, last * 1.3, 121)
        today = [options.price(s, K, T, r_, vol, q, kind) - prem for s in S]
        expiry = [(max(s - K, 0) if kind == "call" else max(K - s, 0)) - prem for s in S]
        fig = go.Figure()
        fig.add_scatter(x=S, y=expiry, name="P&L at expiry", line=dict(color=AMBER, width=2))
        fig.add_scatter(x=S, y=today, name="P&L today", line=dict(color=BLUE, width=1.5, dash="dot"))
        fig.add_hline(y=0, line=dict(color=GREY, width=0.8))
        fig.add_vline(x=last, line=dict(color=TEXT, dash="dash"), annotation_text="Spot")
        chart(fig, f"LONG {kind.upper()} P&L · K={K:,.0f} · {days}D", 330)
        g_ = pd.DataFrame([options.greeks(s, K, T, r_, vol, q, kind) for s in S], index=S)
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_scatter(x=S, y=g_["Delta"], name="Delta", line=dict(color=GREEN))
        fig.add_scatter(x=S, y=g_["Gamma"], name="Gamma", line=dict(color=VIOLET), secondary_y=True)
        fig.update_yaxes(showgrid=False, secondary_y=True, side="left")
        chart(fig, "DELTA & GAMMA vs SPOT", 280)
    st.caption("European options, constant volatility. Indian stock options are European-style; use as a pricing reference.")


# ================================================================== COMP
def f_comp():
    peers = [data.normalize_symbol(s, st.session_state.exchange) for s in peers_raw.split(",") if s.strip()]
    universe = [sym] + [p for p in peers if p != sym]
    rows, perf = [], {}
    for s in universe:
        c = co if s == sym else get_company(s)
        pr, dm = (px, demo_px) if s == sym else get_prices(s, "1y")
        rows.append({"Ticker": s, "Name": (c.get("shortName") or c.get("longName") or s)[:24],
                     "Mkt cap": c.get("marketCap"), "P/E": c.get("trailingPE"), "Fwd P/E": c.get("forwardPE"),
                     "EV/EBITDA": c.get("enterpriseToEbitda"), "P/B": c.get("priceToBook"),
                     "ROE": c.get("returnOnEquity"), "Op margin": c.get("operatingMargins"),
                     "Net margin": c.get("profitMargins"),
                     "1Y return": pr["Close"].iloc[-1] / pr["Close"].tail(252).iloc[0] - 1})
        perf[s] = pr["Close"].tail(252)
    comp = pd.DataFrame(rows).set_index("Ticker")
    nums = [c for c in comp.columns if c != "Name"]
    comp[nums] = comp[nums].apply(pd.to_numeric, errors="coerce")
    med = comp[nums].median()
    med["Name"] = "Peer median"
    comp.loc["MEDIAN"] = med
    f = {"Mkt cap": lambda v: fmt_num(v, cur), "P/E": lambda v: f"{v:.1f}x", "Fwd P/E": lambda v: f"{v:.1f}x",
         "EV/EBITDA": lambda v: f"{v:.1f}x", "P/B": lambda v: f"{v:.2f}x", "ROE": lambda v: f"{v * 100:.1f}%",
         "Op margin": lambda v: f"{v * 100:.1f}%", "Net margin": lambda v: f"{v * 100:.1f}%",
         "1Y return": lambda v: f"{v * 100:+.1f}%", "Name": str}
    html(panel("COMP · RELATIVE VALUATION", grid(comp, f, total_last=True, color_cols=("1Y return",)),
               f"{len(universe)} securities"))
    fig = go.Figure()
    pal = [BLUE, VIOLET, GREEN, RED, GREY, "#4DD0E1"]
    for k, (s, ser) in enumerate(perf.items()):
        ser = ser / ser.iloc[0] * 100
        fig.add_scatter(x=ser.index, y=ser, name=s, line=dict(width=2.4 if s == sym else 1.2,
                                                              color=AMBER if s == sym else pal[k % len(pal)]))
    chart(fig, "1Y RELATIVE PERFORMANCE · REBASED 100", 380)


# ================================================================== N
def f_news():
    news = get_news(sym)
    if not news:
        html(panel("N · NEWS", "<div class='mu'>No headlines available (offline, or none returned by the source).</div>"))
        return
    html(panel(f"N · NEWS · {sym}", "<div class='news'>" + "".join(
        f"<div><span class='am'>{n['time']:%d-%b %H:%M}</span>  <a href='{n['url']}' target='_blank'>{n['title']}</a>"
        f"  <span class='mu'>{n['publisher']}</span></div>" if n["time"] is not None else
        f"<div><a href='{n['url']}' target='_blank'>{n['title']}</a> <span class='mu'>{n['publisher']}</span></div>"
        for n in news) + "</div>", f"{len(news)} stories"))


{"DES": f_des, "GP": f_gp, "FA": f_fa, "DCF": f_dcf, "LBO": f_lbo, "MC": f_mc, "RISK": f_risk,
 "OVME": f_ovme, "COMP": f_comp, "N": f_news}[fn]()

html(f"<div class='status'><span>ALPHA TERMINAL</span><span>{sym}</span><span>{commands.FUNCTIONS[fn]}</span>"
     f"<span>{'DEMO DATA' if demo else src_label}</span><span>Type HELP for functions</span>"
     f"<span style='margin-left:auto'>Research & education only · not investment advice</span></div>")
