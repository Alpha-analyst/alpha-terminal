"""Alpha Terminal: Bloomberg / LSEG-style equity research terminal.

Run:  streamlit run app.py
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from scipy import stats

from alpha_terminal import data, risk, simulation, technicals, valuation
from alpha_terminal.theme import (AMBER, BLUE, CSS, GREEN, GREY, RED, TEXT, fmt_num, kpi,
                                  layout, pct)

st.set_page_config(page_title="Alpha Terminal", page_icon="📟", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)


# ------------------------------------------------------------------ loaders
@st.cache_data(ttl=3600, show_spinner=False)
def get_prices(sym: str, period: str) -> tuple[pd.DataFrame, bool]:
    try:
        return data.load_prices(sym, period), False
    except Exception:
        return data.demo_prices(sym), True


@st.cache_data(ttl=3600, show_spinner=False)
def get_company(sym: str) -> data.Company:
    try:
        c = data.load_company(sym)
        if not c.info and c.income.empty:
            raise ValueError
        return c
    except Exception:
        return data.demo_company(sym)


@st.cache_data(ttl=3600, show_spinner=False)
def get_mc_dcf(p: valuation.DCFInputs, n: int) -> np.ndarray:
    return simulation.mc_dcf(p, n=n)


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown(f"<div class='tk'>ALPHA TERMINAL</div><div class='mu'>equity research · v1.0</div>",
                unsafe_allow_html=True)
    exchange = st.selectbox("Exchange", list(data.EXCHANGE_SUFFIX), index=0)
    raw = st.text_input("Ticker", "GUJALKALI", help="e.g. TCS, RELIANCE, HDFCBANK · AAPL with US / Global")
    period = st.selectbox("History", ["1y", "2y", "5y", "10y", "max"], index=2)
    peers_raw = st.text_input("Peers (comma separated)", "TATACHEM, DCMSHRIRAM, CHEMPLASTS")
    rf = st.number_input("Risk-free rate", 0.0, 0.15, 0.068, 0.001, format="%.3f")
    st.caption("Data: Yahoo Finance via yfinance. For education, not investment advice.")

try:
    sym = data.normalize_symbol(raw, exchange)
except ValueError:
    st.stop()

bench_sym = data.BENCHMARKS[exchange]
with st.spinner(f"Loading {sym}…"):
    px, demo_px = get_prices(sym, period)
    bench, _ = get_prices(bench_sym, period)
    co = get_company(sym)

demo = demo_px or co.demo
cur = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}.get(co.get("currency", ""), "")
close = px["Close"]
last, prev = float(close.iloc[-1]), float(close.iloc[-2])
chg = last / prev - 1
ta = technicals.add_all(px)
rsum = risk.summary(close, bench["Close"], rf)

# ------------------------------------------------------------------ header bar
name = co.get("longName", sym)
cls = "up" if chg >= 0 else "dn"
hi52, lo52 = close.tail(252).max(), close.tail(252).min()
st.markdown(
    f"<div class='tbar'><span class='tk'>{sym} <span class='mu'>Equity</span></span>"
    f"<span>{name}</span><span class='px'>{cur}{last:,.2f}</span>"
    f"<span class='{cls}'>{chg * 100:+.2f}%</span>"
    f"<span class='mu'>52W {cur}{lo52:,.0f} – {cur}{hi52:,.0f}</span>"
    f"<span class='mu'>{co.get('sector', '')} · {co.get('industry', '')}</span>"
    f"<span class='mu'>as of {close.index[-1]:%d-%b-%Y}</span></div>",
    unsafe_allow_html=True)
if demo:
    st.warning("Live data unavailable: showing a synthetic DEMO dataset. Check the ticker or your connection.")

tabs = st.tabs(["DES  Overview", "GP  Chart", "FA  Financials", "DCF  Valuation",
                "MC  Simulation", "RISK  Analytics", "COMP  Peers"])

# ================================================================== DES
with tabs[0]:
    k = [
        ("Market cap", fmt_num(co.get("marketCap"), cur)),
        ("P/E (TTM)", f"{co.get('trailingPE', np.nan):.1f}x" if co.get("trailingPE") else "—"),
        ("Fwd P/E", f"{co.get('forwardPE'):.1f}x" if co.get("forwardPE") else "—"),
        ("EV/EBITDA", f"{co.get('enterpriseToEbitda'):.1f}x" if co.get("enterpriseToEbitda") else "—"),
        ("P/B", f"{co.get('priceToBook'):.2f}x" if co.get("priceToBook") else "—"),
        ("ROE", pct(co.get("returnOnEquity"))),
        ("Net margin", pct(co.get("profitMargins"))),
        ("Div yield", pct(co.get("dividendYield"), 2) if (co.get("dividendYield") or 0) < 1
         else f"{co.get('dividendYield'):.2f}%"),
        ("Beta (calc)", f"{rsum.get('Beta', np.nan):.2f}"),
        ("Ann. vol", pct(rsum["Ann. volatility"])),
        ("CAGR", pct(rsum["CAGR"], sign=True)),
        ("Max DD", pct(rsum["Max drawdown"])),
    ]
    cols = st.columns(6)
    for i, (l, v) in enumerate(k):
        cols[i % 6].markdown(kpi(l, v), unsafe_allow_html=True)

    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown("<div class='sec'>PRICE VS BENCHMARK · rebased to 100</div>", unsafe_allow_html=True)
        j = pd.concat([close, bench["Close"]], axis=1, join="inner").dropna()
        j = j / j.iloc[0] * 100
        fig = go.Figure()
        fig.add_scatter(x=j.index, y=j.iloc[:, 0], name=sym, line=dict(color=AMBER, width=2))
        fig.add_scatter(x=j.index, y=j.iloc[:, 1], name=bench_sym, line=dict(color=GREY, width=1.5))
        st.plotly_chart(layout(fig, height=340), use_container_width=True)
    with c2:
        st.markdown("<div class='sec'>TECHNICAL SIGNALS</div>", unsafe_allow_html=True)
        sig = technicals.signals(ta)
        st.dataframe(pd.DataFrame(sig, index=["Signal", "Value"]).T, use_container_width=True)
        st.markdown("<div class='sec'>PERIOD RETURNS</div>", unsafe_allow_html=True)
        rets = {lbl: close.iloc[-1] / close.iloc[-min(n, len(close))] - 1
                for lbl, n in (("1W", 5), ("1M", 21), ("3M", 63), ("6M", 126), ("1Y", 252), ("3Y", 756))}
        fig = go.Figure(go.Bar(x=list(rets), y=[v * 100 for v in rets.values()],
                               marker_color=[GREEN if v >= 0 else RED for v in rets.values()],
                               text=[f"{v * 100:+.1f}%" for v in rets.values()], textposition="outside"))
        st.plotly_chart(layout(fig, height=220), use_container_width=True)
    if co.get("longBusinessSummary"):
        with st.expander("Business description"):
            st.write(co.get("longBusinessSummary"))

# ================================================================== GP
with tabs[1]:
    look = st.select_slider("Window", ["3M", "6M", "1Y", "2Y", "5Y", "All"], value="1Y")
    n = {"3M": 63, "6M": 126, "1Y": 252, "2Y": 504, "5Y": 1260}.get(look, len(ta))
    d = ta.tail(n)
    show = st.multiselect("Overlays", ["SMA20", "SMA50", "SMA200", "Bollinger"], ["SMA50", "SMA200"])
    fig = make_subplots(rows=4, cols=1, shared_xaxes=True, vertical_spacing=0.02,
                        row_heights=[0.55, 0.12, 0.16, 0.17])
    fig.add_candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close, name=sym,
                        increasing_line_color=GREEN, decreasing_line_color=RED, row=1, col=1)
    for s, c in (("SMA20", BLUE), ("SMA50", AMBER), ("SMA200", "#C678DD")):
        if s in show:
            fig.add_scatter(x=d.index, y=d[s], name=s, line=dict(color=c, width=1.3), row=1, col=1)
    if "Bollinger" in show:
        fig.add_scatter(x=d.index, y=d.BB_Up, name="BB up", line=dict(color=GREY, width=0.8, dash="dot"), row=1, col=1)
        fig.add_scatter(x=d.index, y=d.BB_Low, name="BB low", line=dict(color=GREY, width=0.8, dash="dot"),
                        fill="tonexty", fillcolor="rgba(138,143,152,0.07)", row=1, col=1)
    fig.add_bar(x=d.index, y=d.Volume, name="Volume", row=2, col=1,
                marker_color=np.where(d.Close >= d.Open, GREEN, RED), opacity=0.6)
    fig.add_scatter(x=d.index, y=d.RSI14, name="RSI14", line=dict(color=AMBER, width=1.2), row=3, col=1)
    for lvl in (30, 70):
        fig.add_hline(y=lvl, line=dict(color=GREY, dash="dot", width=0.8), row=3, col=1)
    fig.add_bar(x=d.index, y=d.Hist, name="MACD hist", row=4, col=1,
                marker_color=np.where(d.Hist >= 0, GREEN, RED))
    fig.add_scatter(x=d.index, y=d.MACD, name="MACD", line=dict(color=BLUE, width=1.1), row=4, col=1)
    fig.add_scatter(x=d.index, y=d.Signal, name="Signal", line=dict(color=AMBER, width=1.1), row=4, col=1)
    fig.update_layout(xaxis_rangeslider_visible=False)
    for r, t in ((1, "Price"), (2, "Vol"), (3, "RSI"), (4, "MACD")):
        fig.update_yaxes(title_text=t, row=r, col=1)
    st.plotly_chart(layout(fig, height=780), use_container_width=True)

# ================================================================== FA
with tabs[2]:
    inc = data.row(co.income, "Total Revenue")
    if inc.empty:
        st.info("No financial statements available for this ticker.")
    else:
        rev = inc.sort_index()
        eb = data.row(co.income, "EBITDA", "Normalized EBITDA").reindex(rev.index)
        ni = data.row(co.income, "Net Income").reindex(rev.index)
        fcf = data.row(co.cashflow, "Free Cash Flow").reindex(rev.index)
        yrs = [d.strftime("FY%y") for d in rev.index]
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        for s, nm, c in ((rev, "Revenue", GREY), (eb, "EBITDA", AMBER), (ni, "Net income", BLUE), (fcf, "FCF", GREEN)):
            fig.add_bar(x=yrs, y=s.values, name=nm, marker_color=c)
        fig.add_scatter(x=yrs, y=(eb / rev * 100).values, name="EBITDA margin %", secondary_y=True,
                        line=dict(color=TEXT, width=2), mode="lines+markers")
        fig.add_scatter(x=yrs, y=(ni / rev * 100).values, name="Net margin %", secondary_y=True,
                        line=dict(color=TEXT, width=1.5, dash="dot"), mode="lines+markers")
        fig.update_yaxes(title_text="%", secondary_y=True, showgrid=False)
        st.plotly_chart(layout(fig, "REVENUE · EBITDA · NET INCOME · FCF", 420), use_container_width=True)
    for title, df in (("INCOME STATEMENT", co.income), ("BALANCE SHEET", co.balance), ("CASH FLOW", co.cashflow)):
        if not df.empty:
            with st.expander(title, expanded=title == "INCOME STATEMENT"):
                show_df = df.copy()
                show_df.columns = [c.strftime("%b-%Y") if hasattr(c, "strftime") else c for c in show_df.columns]
                st.dataframe((show_df / 1e7).round(1).rename_axis(f"{cur} crore" if cur == "₹" else "×1e7"),
                             use_container_width=True)

# ================================================================== DCF
with tabs[3]:
    base = valuation.inputs_from_company(co, last)
    st.markdown("<div class='sec'>ASSUMPTIONS · edit any input</div>", unsafe_allow_html=True)
    a = st.columns(6)
    g1 = a[0].number_input("Growth Y1", -0.5, 1.0, float(base.growth[0]), 0.005, format="%.3f")
    g5 = a[1].number_input("Growth Y5", -0.5, 1.0, float(base.growth[-1]), 0.005, format="%.3f")
    m0 = a[2].number_input("EBITDA margin Y1", 0.0, 0.9, float(base.margin_start), 0.005, format="%.3f")
    m1 = a[3].number_input("EBITDA margin Y5", 0.0, 0.9, float(base.margin_end), 0.005, format="%.3f")
    wacc = a[4].number_input("WACC", 0.04, 0.30, float(base.wacc), 0.0025, format="%.4f")
    tg = a[5].number_input("Terminal g", 0.0, 0.10, float(base.g), 0.0025, format="%.4f")
    b = st.columns(6)
    da_ = b[0].number_input("D&A % rev", 0.0, 0.5, float(base.da_pct), 0.005, format="%.3f")
    cx = b[1].number_input("Capex % rev", 0.0, 0.6, float(base.capex_pct), 0.005, format="%.3f")
    nwc = b[2].number_input("ΔNWC % Δrev", 0.0, 0.6, float(base.nwc_pct), 0.01, format="%.2f")
    tax = b[3].number_input("Tax rate", 0.0, 0.5, float(base.tax), 0.01, format="%.2f")
    nd = b[4].number_input("Net debt", value=float(base.net_debt), format="%.0f")
    sh = b[5].number_input("Shares", value=float(base.shares), format="%.0f")
    if wacc <= tg + 0.005:
        tg = wacc - 0.005
        st.warning(f"Terminal growth capped at {tg:.2%}: it must stay below WACC.")
    p = replace(base, growth=tuple(np.linspace(g1, g5, 5)), margin_start=m0, margin_end=m1, wacc=wacc, g=tg,
                da_pct=da_, capex_pct=cx, nwc_pct=nwc, tax=tax, net_debt=nd, shares=max(sh, 1))
    res = valuation.dcf(p)
    up = res["per_share"] / last - 1
    implied = valuation.reverse_dcf(p, last)
    kc = st.columns(6)
    for col, (l, v, c) in zip(kc, [
        ("Intrinsic value", f"{cur}{res['per_share']:,.0f}", ""),
        ("Upside / downside", pct(up, sign=True), "up" if up >= 0 else "dn"),
        ("Enterprise value", fmt_num(res["ev"], cur), ""),
        ("TV % of EV", pct(res["tv_share"]), ""),
        ("Implied EV/EBITDA Y1", f"{res['implied_ev_ebitda']:.1f}x", ""),
        ("Market-implied growth", pct(implied) if implied is not None else "—", ""),
    ]):
        col.markdown(kpi(l, v, c), unsafe_allow_html=True)

    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown("<div class='sec'>FCFF PROJECTION</div>", unsafe_allow_html=True)
        t = res["table"].copy()
        money = [c for c in t.columns if c not in ("Growth", "EBITDA margin", "Discount factor")]
        t[money] = t[money] / 1e7
        st.dataframe(t.style.format({**{c: "{:,.0f}" for c in money}, "Growth": "{:.1%}",
                                     "EBITDA margin": "{:.1%}", "Discount factor": "{:.3f}"}),
                     use_container_width=True)
        st.caption("Money columns in units of 1e7 (₹ crore for Indian stocks).")
    with c2:
        st.markdown("<div class='sec'>EV → EQUITY BRIDGE</div>", unsafe_allow_html=True)
        fig = go.Figure(go.Waterfall(
            x=["PV FCFF", "PV terminal", "Enterprise value", "Net debt", "Equity value"],
            measure=["relative", "relative", "total", "relative", "total"],
            y=[res["pv_fcff"], res["pv_tv"], 0, -p.net_debt, 0],
            connector=dict(line=dict(color=GREY)), increasing=dict(marker_color=GREEN),
            decreasing=dict(marker_color=RED), totals=dict(marker_color=AMBER)))
        st.plotly_chart(layout(fig, height=330), use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("<div class='sec'>SENSITIVITY · WACC × TERMINAL g (value/share)</div>", unsafe_allow_html=True)
        ws = np.round(np.linspace(wacc - 0.02, wacc + 0.02, 5), 4)
        gs = np.round(np.linspace(max(tg - 0.01, 0), tg + 0.01, 5), 4)
        grid = valuation.sensitivity(p, ws, gs)
        fig = go.Figure(go.Heatmap(z=grid.values / last - 1, x=grid.columns, y=grid.index,
                                   text=grid.round(0).values, texttemplate="%{text:,.0f}",
                                   colorscale=[[0, RED], [0.5, "#1F252D"], [1, GREEN]], zmid=0,
                                   colorbar=dict(title="vs price", tickformat=".0%")))
        fig.update_xaxes(title="Terminal g")
        fig.update_yaxes(title="WACC", autorange="reversed")
        st.plotly_chart(layout(fig, height=330), use_container_width=True)
    with c2:
        st.markdown("<div class='sec'>SCENARIOS</div>", unsafe_allow_html=True)
        sc = simulation.scenarios(p)
        sc["vs price"] = sc["Value/share"] / last - 1
        st.dataframe(sc.style.format({"Avg growth": "{:.1%}", "Final margin": "{:.1%}", "WACC": "{:.1%}",
                                      "Terminal g": "{:.1%}", "Value/share": "{:,.0f}", "vs price": "{:+.1%}"}),
                     use_container_width=True)
        w = pd.Series({"Bear": 0.25, "Base": 0.5, "Bull": 0.25})
        st.markdown(kpi("Probability-weighted value (25/50/25)", f"{cur}{(sc['Value/share'] * w).sum():,.0f}"),
                    unsafe_allow_html=True)

    st.markdown("<div class='sec'>FOOTBALL FIELD · value per share</div>", unsafe_allow_html=True)
    eb0 = res["table"]["EBITDA"].iloc[0]
    eps = (co.get("forwardEps") or (co.get("trailingEps")) or np.nan)
    bv = co.get("bookValue")
    bars = {"52-week range": (lo52, hi52),
            "DCF scenarios": (sc["Value/share"].min(), sc["Value/share"].max()),
            "DCF sensitivity": (np.nanmin(grid.values), np.nanmax(grid.values)),
            "EV/EBITDA ±25% of DCF-implied": valuation.multiples_range(
                eb0, res["implied_ev_ebitda"] * 0.75, res["implied_ev_ebitda"] * 1.25, p.net_debt, p.shares, True)}
    if co.get("enterpriseToEbitda"):
        m = co.get("enterpriseToEbitda")
        bars["EV/EBITDA current ±20%"] = valuation.multiples_range(eb0, m * 0.8, m * 1.2, p.net_debt, p.shares, True)
    if eps and eps == eps and co.get("trailingPE"):
        bars["P/E current ±20%"] = (eps * co.get("trailingPE") * 0.8, eps * co.get("trailingPE") * 1.2)
    if bv and co.get("priceToBook"):
        bars["P/B current ±20%"] = (bv * co.get("priceToBook") * 0.8, bv * co.get("priceToBook") * 1.2)
    fig = go.Figure()
    for i, (lbl, (lo, hi)) in enumerate(bars.items()):
        fig.add_bar(y=[lbl], x=[hi - lo], base=[lo], orientation="h", name=lbl,
                    marker_color=[GREY, AMBER, AMBER, BLUE, BLUE, BLUE, BLUE][i % 7],
                    hovertemplate=f"{lbl}: {cur}{lo:,.0f} – {cur}{hi:,.0f}<extra></extra>")
    fig.add_vline(x=last, line=dict(color=TEXT, dash="dash"), annotation_text=f"Price {cur}{last:,.0f}")
    fig.update_layout(showlegend=False, hovermode="closest")
    st.plotly_chart(layout(fig, height=360), use_container_width=True)

# ================================================================== MC
with tabs[4]:
    c = st.columns(4)
    horizon = c[0].slider("Horizon (trading days)", 21, 504, 252, 21)
    nsim = c[1].select_slider("Paths", [1000, 5000, 10000, 20000], 10000)
    model = c[2].radio("Model", ["GBM", "Bootstrap (historical)"], horizontal=True)
    r = risk.simple_returns(close)
    sigma = c[3].number_input("Volatility (ann.)", 0.01, 2.0, float(risk.ann_vol(r)), 0.01, format="%.3f")
    mu = st.slider("Drift μ (ann.)", -0.30, 0.40, 0.0, 0.01, help="0 = no view; use risk-free for risk-neutral")
    paths = (simulation.gbm_paths(last, mu, sigma, horizon, nsim) if model == "GBM"
             else simulation.bootstrap_paths(r.tail(756), last, horizon, nsim))
    f = simulation.fan(paths)
    st_ = simulation.path_stats(paths, last, {"52W high": hi52, "52W low": lo52})
    cols = st.columns(len(st_))
    for col, (k_, v) in zip(cols, st_.items()):
        col.markdown(kpi(k_, f"{cur}{v:,.0f}" if "price" in k_ else pct(v)), unsafe_allow_html=True)
    c1, c2 = st.columns([3, 2])
    with c1:
        x = pd.bdate_range(close.index[-1], periods=horizon + 1)
        fig = go.Figure()
        fig.add_scatter(x=close.index[-252:], y=close.tail(252), name="History", line=dict(color=TEXT, width=1.5))
        for i in range(min(40, nsim)):
            fig.add_scatter(x=x, y=paths[i], line=dict(color=BLUE, width=0.4), opacity=0.25,
                            showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=x, y=f.P95, line=dict(width=0), showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=x, y=f.P5, fill="tonexty", fillcolor="rgba(255,160,40,0.12)", line=dict(width=0),
                        name="P5–P95")
        fig.add_scatter(x=x, y=f.P75, line=dict(width=0), showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=x, y=f.P25, fill="tonexty", fillcolor="rgba(255,160,40,0.28)", line=dict(width=0),
                        name="P25–P75")
        fig.add_scatter(x=x, y=f.P50, name="Median", line=dict(color=AMBER, width=2))
        st.plotly_chart(layout(fig, f"{model.upper()} PRICE FAN · {nsim:,} paths", 430), use_container_width=True)
    with c2:
        end = paths[:, -1]
        fig = go.Figure(go.Histogram(x=end, nbinsx=60, marker_color=AMBER, opacity=0.85))
        fig.add_vline(x=last, line=dict(color=TEXT, dash="dash"), annotation_text="Spot")
        st.plotly_chart(layout(fig, "TERMINAL PRICE DISTRIBUTION", 430), use_container_width=True)

    st.markdown("<div class='sec'>MONTE CARLO DCF · uncertain WACC, g, growth, margin, capex</div>",
                unsafe_allow_html=True)
    n_dcf = st.select_slider("DCF runs", [1000, 2500, 5000], 2500)
    base_p = valuation.inputs_from_company(co, last)
    vals = get_mc_dcf(base_p, n_dcf)
    vals = vals[np.isfinite(vals)]
    q = np.percentile(vals, [5, 25, 50, 75, 95])
    cc = st.columns(6)
    for col, (l, v) in zip(cc, [("P5", q[0]), ("P25", q[1]), ("Median", q[2]), ("P75", q[3]), ("P95", q[4])]):
        col.markdown(kpi(l, f"{cur}{v:,.0f}"), unsafe_allow_html=True)
    cc[5].markdown(kpi("P(value > price)", pct((vals > last).mean())), unsafe_allow_html=True)
    clip = vals[(vals > np.percentile(vals, 1)) & (vals < np.percentile(vals, 99))]
    fig = go.Figure(go.Histogram(x=clip, nbinsx=70, marker_color=BLUE, opacity=0.85))
    fig.add_vline(x=last, line=dict(color=AMBER, dash="dash", width=2), annotation_text="Price")
    st.plotly_chart(layout(fig, height=320), use_container_width=True)
    st.caption("MC DCF uses the auto-derived base case (not your edited DCF inputs) for comparability.")

# ================================================================== RISK
with tabs[5]:
    show = {k_: v for k_, v in rsum.items() if not k_.startswith("_")}
    cols = st.columns(5)
    for i, (k_, v) in enumerate(show.items()):
        is_ratio = k_ in ("Sharpe", "Sortino", "Beta", "Correlation", "Skew", "Excess kurtosis", "Calmar")
        cols[i % 5].markdown(kpi(k_, f"{v:.2f}" if is_ratio else pct(v)), unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        dd = risk.drawdown(close)
        fig = go.Figure(go.Scatter(x=dd.index, y=dd * 100, fill="tozeroy", line=dict(color=RED, width=1),
                                   fillcolor="rgba(255,77,77,0.25)", name="Drawdown"))
        st.plotly_chart(layout(fig, "UNDERWATER CURVE (%)", 320), use_container_width=True)
    with c2:
        rv = risk.rolling_vol(r, 63)
        rb = risk.simple_returns(bench["Close"])
        jj = pd.concat([r, rb], axis=1, join="inner").dropna()
        rbeta = jj.iloc[:, 0].rolling(126).cov(jj.iloc[:, 1]) / jj.iloc[:, 1].rolling(126).var()
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_scatter(x=rv.index, y=rv * 100, name="Rolling 3M vol %", line=dict(color=AMBER))
        fig.add_scatter(x=rbeta.index, y=rbeta, name="Rolling 6M beta", line=dict(color=BLUE), secondary_y=True)
        st.plotly_chart(layout(fig, "ROLLING VOLATILITY & BETA", 320), use_container_width=True)
    c1, c2 = st.columns(2)
    with c1:
        xs = np.linspace(r.min(), r.max(), 200)
        fig = go.Figure()
        fig.add_histogram(x=r, nbinsx=80, histnorm="probability density", marker_color=GREY, name="Daily returns")
        fig.add_scatter(x=xs, y=stats.norm.pdf(xs, r.mean(), r.std()), name="Normal fit", line=dict(color=AMBER))
        for lvl, c_ in ((0.95, AMBER), (0.99, RED)):
            fig.add_vline(x=-risk.var_historical(r, lvl), line=dict(color=c_, dash="dash"),
                          annotation_text=f"VaR {int(lvl * 100)}%")
        st.plotly_chart(layout(fig, "RETURN DISTRIBUTION vs NORMAL", 320), use_container_width=True)
    with c2:
        stt = risk.stress_test(last, rsum.get("Beta"))
        st.markdown("<div class='sec'>MARKET STRESS TEST (beta-implied)</div>", unsafe_allow_html=True)
        st.dataframe(stt.style.format({"Market shock": "{:.0%}", "Expected move": "{:+.1%}",
                                       "Implied price": cur + "{:,.0f}"}), use_container_width=True)
        pos = st.number_input("Position size", 0.0, value=1_000_000.0, step=100_000.0)
        st.markdown(kpi("1-day 95% VaR on position", f"{cur}{pos * rsum['VaR 95% (1D, hist)']:,.0f}", "dn"),
                    unsafe_allow_html=True)

# ================================================================== COMP
with tabs[6]:
    peers = [data.normalize_symbol(s_, exchange) for s_ in peers_raw.split(",") if s_.strip()]
    universe = [sym] + [p_ for p_ in peers if p_ != sym]
    rows, perf = [], {}
    for s_ in universe:
        c_ = co if s_ == sym else get_company(s_)
        pr, dm = (px, demo_px) if s_ == sym else get_prices(s_, "1y")
        rows.append({"Ticker": s_, "Name": (c_.get("shortName") or c_.get("longName") or s_)[:28],
                     "Mkt cap": c_.get("marketCap"), "P/E": c_.get("trailingPE"), "Fwd P/E": c_.get("forwardPE"),
                     "EV/EBITDA": c_.get("enterpriseToEbitda"), "P/B": c_.get("priceToBook"),
                     "ROE": c_.get("returnOnEquity"), "Net margin": c_.get("profitMargins"),
                     "1Y return": pr["Close"].iloc[-1] / pr["Close"].tail(252).iloc[0] - 1,
                     "Demo": dm or c_.demo})
        perf[s_] = pr["Close"].tail(252)
    comp = pd.DataFrame(rows).set_index("Ticker")
    num_cols = ["Mkt cap", "P/E", "Fwd P/E", "EV/EBITDA", "P/B", "ROE", "Net margin", "1Y return"]
    comp[num_cols] = comp[num_cols].apply(pd.to_numeric, errors="coerce")
    med = comp[["P/E", "Fwd P/E", "EV/EBITDA", "P/B", "ROE", "Net margin"]].median()
    st.dataframe(comp.style.format({"Mkt cap": lambda v: fmt_num(v, cur), "P/E": "{:.1f}", "Fwd P/E": "{:.1f}",
                                    "EV/EBITDA": "{:.1f}", "P/B": "{:.2f}", "ROE": "{:.1%}", "Net margin": "{:.1%}",
                                    "1Y return": "{:+.1%}"}, na_rep="—")
                 .highlight_max(subset=["ROE", "1Y return"], color="#143D2A")
                 .highlight_min(subset=["P/E", "EV/EBITDA", "P/B"], color="#143D2A"),
                 use_container_width=True)
    st.caption("Peer medians: " + " · ".join(f"{k_} {v:.2f}" for k_, v in med.dropna().items()))
    fig = go.Figure()
    for i, (s_, ser) in enumerate(perf.items()):
        ser = ser / ser.iloc[0] * 100
        fig.add_scatter(x=ser.index, y=ser, name=s_,
                        line=dict(width=2.5 if s_ == sym else 1.2, color=AMBER if s_ == sym else None))
    st.plotly_chart(layout(fig, "1-YEAR RELATIVE PERFORMANCE (rebased 100)", 380), use_container_width=True)

st.markdown("<div class='mu' style='margin-top:20px'>Alpha Terminal · for research and education only · "
            "not investment advice · data may be delayed or incomplete.</div>", unsafe_allow_html=True)
