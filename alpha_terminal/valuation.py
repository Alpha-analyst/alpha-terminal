"""Valuation models: FCFF DCF, sensitivity, reverse DCF, WACC, multiples."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from .data import Company, row


@dataclass
class DCFInputs:
    revenue0: float                 # base-year revenue (year 0)
    growth: tuple = (0.10,) * 5     # revenue growth for each forecast year
    margin_start: float = 0.15      # EBITDA margin, year 1
    margin_end: float = 0.18        # EBITDA margin, final year (linear ramp)
    da_pct: float = 0.04            # D&A as % of revenue
    capex_pct: float = 0.06         # capex as % of revenue
    nwc_pct: float = 0.10           # change in NWC as % of change in revenue
    tax: float = 0.25
    wacc: float = 0.12
    g: float = 0.05                 # terminal growth
    net_debt: float = 0.0
    shares: float = 1.0

    @property
    def years(self) -> int:
        return len(self.growth)


def dcf(p: DCFInputs) -> dict:
    if p.wacc <= p.g:
        raise ValueError("WACC must exceed terminal growth")
    n = p.years
    rev = p.revenue0 * np.cumprod(1 + np.asarray(p.growth, dtype=float))
    prev = np.r_[p.revenue0, rev[:-1]]
    margin = np.linspace(p.margin_start, p.margin_end, n)
    ebitda = rev * margin
    da = rev * p.da_pct
    ebit = ebitda - da
    nopat = ebit * (1 - p.tax)
    capex = rev * p.capex_pct
    dnwc = (rev - prev) * p.nwc_pct
    fcff = nopat + da - capex - dnwc
    disc = (1 + p.wacc) ** -np.arange(1, n + 1)
    pv = fcff * disc
    tv = fcff[-1] * (1 + p.g) / (p.wacc - p.g)
    pv_tv = tv * disc[-1]
    ev = pv.sum() + pv_tv
    equity = ev - p.net_debt
    table = pd.DataFrame({"Revenue": rev, "Growth": p.growth, "EBITDA": ebitda, "EBITDA margin": margin,
                          "D&A": da, "EBIT": ebit, "NOPAT": nopat, "Capex": capex, "ΔNWC": dnwc,
                          "FCFF": fcff, "Discount factor": disc, "PV FCFF": pv},
                         index=[f"Y{i}" for i in range(1, n + 1)])
    return {"table": table, "pv_fcff": float(pv.sum()), "tv": float(tv), "pv_tv": float(pv_tv),
            "ev": float(ev), "equity": float(equity), "per_share": float(equity / p.shares),
            "tv_share": float(pv_tv / ev) if ev else np.nan,
            "implied_ev_ebitda": float(ev / ebitda[0]) if ebitda[0] else np.nan}


def sensitivity(p: DCFInputs, waccs, gs) -> pd.DataFrame:
    grid = [[dcf(replace(p, wacc=w, g=g))["per_share"] if w > g else np.nan for g in gs] for w in waccs]
    return pd.DataFrame(grid, index=[f"{w:.1%}" for w in waccs], columns=[f"{g:.1%}" for g in gs])


def reverse_dcf(p: DCFInputs, price: float, lo: float = -0.3, hi: float = 0.6) -> float | None:
    """Constant revenue growth the market price implies, holding everything else fixed."""
    f = lambda gr: dcf(replace(p, growth=(gr,) * p.years))["per_share"] - price
    try:
        return float(brentq(f, lo, hi))
    except ValueError:
        return None


def capm_wacc(rf: float, beta: float, erp: float, cost_debt: float, tax: float,
              equity_value: float, debt_value: float) -> float:
    ke = rf + beta * erp
    total = equity_value + debt_value
    if total <= 0:
        return ke
    return equity_value / total * ke + debt_value / total * cost_debt * (1 - tax)


def multiples_range(metric: float, low: float, high: float, net_debt: float, shares: float,
                    enterprise: bool) -> tuple[float, float]:
    """Per-share value range from a multiple band. enterprise=True for EV multiples."""
    vals = []
    for m in (low, high):
        v = metric * m
        if enterprise:
            v -= net_debt
        vals.append(v / shares)
    return min(vals), max(vals)


def inputs_from_company(c: Company, price: float | None = None) -> DCFInputs:
    """Best-effort DCF defaults from reported statements; every value is editable in the app."""
    rev = row(c.income, "Total Revenue", "Operating Revenue")
    ebitda = row(c.income, "EBITDA", "Normalized EBITDA")
    da = row(c.cashflow, "Depreciation And Amortization", "Depreciation Amortization Depletion")
    capex = row(c.cashflow, "Capital Expenditure").abs()

    r0 = float(rev.iloc[0]) if len(rev) else float(c.get("totalRevenue", 1e9))
    m0 = float(ebitda.iloc[0] / r0) if len(ebitda) else 0.15
    if len(rev) >= 2:
        hist = float((rev.iloc[0] / rev.iloc[-1]) ** (1 / (len(rev) - 1)) - 1)
    else:
        hist = 0.08
    g1 = float(np.clip(hist, 0.02, 0.20))
    growth = tuple(np.linspace(g1, max(0.05, g1 * 0.6), 5).round(4))
    da_pct = float(da.iloc[0] / r0) if len(da) else 0.04
    capex_pct = float(capex.iloc[0] / r0) if len(capex) else max(da_pct, 0.05)
    debt = float(c.get("totalDebt", 0) or 0)
    cash = float(c.get("totalCash", 0) or 0)
    shares = float(c.get("sharesOutstanding") or (c.get("marketCap", 0) / price if price else 1) or 1)
    beta = c.get("beta", 1.0) or 1.0
    india = c.symbol.endswith((".NS", ".BO"))
    rf, erp = (0.068, 0.06) if india else (0.042, 0.05)
    mcap = c.get("marketCap", price * shares if price else 0) or 0
    wacc = float(np.clip(capm_wacc(rf, beta, erp, rf + 0.025, 0.25, mcap, debt), 0.08, 0.16))
    g = 0.05 if india else 0.03
    return DCFInputs(revenue0=r0, growth=growth, margin_start=round(m0, 4),
                     margin_end=round(min(m0 + 0.02, 0.6), 4), da_pct=round(da_pct, 4),
                     capex_pct=round(capex_pct, 4), nwc_pct=0.10, tax=0.25, wacc=round(wacc, 4),
                     g=g, net_debt=debt - cash, shares=shares)
