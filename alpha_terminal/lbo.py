"""Leveraged buyout model: sources & uses, debt schedule with cash sweep, returns."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd


@dataclass
class LBOInputs:
    ebitda0: float                  # LTM EBITDA at entry
    entry_multiple: float = 8.0     # EV / LTM EBITDA paid
    exit_multiple: float = 8.0      # EV / EBITDA at exit
    years: int = 5
    ebitda_growth: float = 0.08
    margin_uplift: float = 0.0      # extra annual EBITDA growth from operating improvements
    senior_x: float = 3.0           # senior debt / EBITDA
    sub_x: float = 1.0              # subordinated debt / EBITDA
    senior_rate: float = 0.10
    sub_rate: float = 0.13
    senior_amort: float = 0.05      # mandatory annual amortisation, % of original senior
    da_pct: float = 0.25            # D&A as % of EBITDA
    capex_pct: float = 0.30         # capex as % of EBITDA
    nwc_pct: float = 0.10           # change in NWC as % of change in EBITDA
    tax: float = 0.25
    fees_pct: float = 0.02          # transaction fees, % of EV
    sweep: float = 1.0              # share of excess cash used to repay senior debt


def run(p: LBOInputs) -> dict:
    ev = p.ebitda0 * p.entry_multiple
    fees = ev * p.fees_pct
    senior0 = p.ebitda0 * p.senior_x
    sub0 = p.ebitda0 * p.sub_x
    equity0 = ev + fees - senior0 - sub0
    if equity0 <= 0:
        raise ValueError("Debt exceeds purchase price: sponsor equity must be positive")

    su = pd.DataFrame({
        "Sources": ["Senior debt", "Subordinated debt", "Sponsor equity", "Total"],
        "Amount": [senior0, sub0, equity0, senior0 + sub0 + equity0],
        "Uses": ["Enterprise value", "Fees", "", "Total"],
        "Use amount": [ev, fees, np.nan, ev + fees],
    })

    g = p.ebitda_growth + p.margin_uplift
    senior, sub, cash = senior0, sub0, 0.0
    prev_e = p.ebitda0
    rows = []
    for y in range(1, p.years + 1):
        e = prev_e * (1 + g)
        da = e * p.da_pct
        interest = senior * p.senior_rate + sub * p.sub_rate     # on opening balances (no circularity)
        ebt = e - da - interest
        taxes = max(ebt, 0) * p.tax
        capex = e * p.capex_pct
        dnwc = (e - prev_e) * p.nwc_pct
        fcf = e - interest - taxes - capex - dnwc                  # levered free cash flow
        mand = min(senior, senior0 * p.senior_amort)
        avail = fcf - mand
        sweep_amt = min(max(avail, 0) * p.sweep, senior - mand)
        senior_open = senior
        senior = senior - mand - sweep_amt
        cash += avail - sweep_amt
        rows.append({"Year": y, "EBITDA": e, "Interest": interest, "Taxes": taxes, "Capex": capex,
                     "ΔNWC": dnwc, "Levered FCF": fcf, "Mandatory amort.": mand, "Cash sweep": sweep_amt,
                     "Senior open": senior_open, "Senior close": senior, "Sub debt": sub, "Cash": cash,
                     "Net debt / EBITDA": (senior + sub - cash) / e,
                     "Interest cover": e / interest if interest else np.inf})
        prev_e = e
    sched = pd.DataFrame(rows).set_index("Year")

    exit_ev = prev_e * p.exit_multiple
    net_debt_exit = senior + sub - cash
    equity_exit = exit_ev - net_debt_exit
    moic = equity_exit / equity0
    irr = moic ** (1 / p.years) - 1 if moic > 0 else -1.0

    # value-creation bridge: EBITDA growth, multiple change, deleveraging
    bridge = {
        "Entry equity": equity0,
        "EBITDA growth": (prev_e - p.ebitda0) * p.entry_multiple,
        "Multiple expansion": prev_e * (p.exit_multiple - p.entry_multiple),
        "Debt paydown & cash": (senior0 + sub0) - net_debt_exit,
        "Fees": -fees,
        "Exit equity": equity_exit,
    }
    return {"sources_uses": su, "schedule": sched, "entry_ev": ev, "equity0": equity0,
            "exit_ev": exit_ev, "net_debt_exit": net_debt_exit, "equity_exit": equity_exit,
            "moic": moic, "irr": irr, "bridge": bridge}


def irr_grid(p: LBOInputs, entries, exits) -> pd.DataFrame:
    def safe(e, x):
        try:
            return run(replace(p, entry_multiple=e, exit_multiple=x))["irr"]
        except ValueError:
            return np.nan
    return pd.DataFrame([[safe(e, x) for x in exits] for e in entries],
                        index=[f"{e:.1f}x" for e in entries], columns=[f"{x:.1f}x" for x in exits])
