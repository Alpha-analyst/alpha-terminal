# 📟 Alpha Terminal

**A Bloomberg / LSEG-style equity research terminal in Python.** Type any NSE, BSE or global ticker and get a full research pack: market overview, technical charts, financial statements, a fully editable DCF, Monte Carlo simulations, risk analytics and peer comparison, all in a dark trading-terminal interface.

![tests](https://github.com/Alpha-analyst/alpha-terminal/actions/workflows/ci.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

> Add a screenshot at `docs/screenshot.png` after your first run and uncomment the line below.
<!-- ![Alpha Terminal](docs/screenshot.png) -->

---

## Features

Each tab is named after the Bloomberg function it imitates.

| Tab | What you get |
|---|---|
| **DES** Overview | Market cap, P/E, forward P/E, EV/EBITDA, P/B, ROE, margins, dividend yield, calculated beta, volatility, CAGR, max drawdown · price vs benchmark · technical signal panel · period returns |
| **GP** Chart | Candlesticks with SMA 20/50/200 and Bollinger Bands · volume · RSI(14) · MACD(12,26,9) · 3M–5Y windows |
| **FA** Financials | Revenue, EBITDA, net income and FCF with margin trends · full income statement, balance sheet and cash flow |
| **DCF** Valuation | 5-year FCFF DCF, with every assumption editable · EV-to-equity waterfall · WACC × terminal-growth heatmap · reverse DCF (market-implied growth) · bear/base/bull scenarios · valuation football field |
| **MC** Simulation | 10,000-path GBM or historical-bootstrap price fans · terminal price distribution · probability of touching the 52-week high/low · Monte Carlo DCF with uncertain WACC, growth, margins and capex |
| **RISK** Analytics | Sharpe, Sortino, Calmar, VaR 95/99 (historical and parametric), CVaR, skew, kurtosis, beta, alpha · underwater curve · rolling volatility and beta · return distribution vs normal · market stress test · position VaR |
| **COMP** Peers | Peer multiples table with best-in-class highlighting, peer medians and 1-year relative performance |

Smart defaults: WACC is built from CAPM using the stock's beta and market-specific risk-free rate and equity risk premium. Growth, margins, D&A and capex intensity are taken from reported statements. You can override every input.

## Quick start

```bash
git clone https://github.com/Alpha-analyst/alpha-terminal.git
cd alpha-terminal
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Then open http://localhost:8501, choose an exchange and type a ticker (`TCS`, `RELIANCE`, `GUJALKALI`, or `AAPL` with *US / Global*).

If the data source can't be reached, the app switches to a clearly labelled **demo mode** with synthetic data, so the interface always loads.

### Deploy free (Streamlit Community Cloud)
1. Push this repo to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io), click **New app**, select the repo and choose `app.py`.
3. You get a public URL to put on your resume and LinkedIn.

## Project structure

```
alpha-terminal/
├── app.py                     # Streamlit UI (7 terminal tabs)
├── alpha_terminal/
│   ├── data.py                # yfinance loaders, symbol mapping, demo data
│   ├── technicals.py          # SMA, EMA, RSI, MACD, Bollinger, ATR, signals
│   ├── risk.py                # returns, Sharpe/Sortino, drawdown, beta, VaR/CVaR, stress test
│   ├── valuation.py           # FCFF DCF, sensitivity, reverse DCF, CAPM WACC, multiples
│   ├── simulation.py          # GBM, bootstrap, Monte Carlo DCF, scenarios
│   └── theme.py               # terminal colours, CSS, Plotly layout
├── tests/test_analytics.py    # 19 unit tests for the finance maths
└── .github/workflows/ci.yml   # runs the tests on every push
```

The finance logic is separate from the user interface, so every model can be imported and tested on its own:

```python
from alpha_terminal.valuation import DCFInputs, dcf, reverse_dcf
p = DCFInputs(revenue0=5400e7, growth=(0.09,)*5, margin_start=0.165, margin_end=0.18,
              da_pct=0.07, capex_pct=0.08, wacc=0.125, g=0.05, net_debt=300e7, shares=73.4e6)
print(dcf(p)["per_share"])          # ≈ 720  (fair value per share)
print(reverse_dcf(p, price=589))    # ≈ 0.024 (growth the market price implies)
```

## Methodology

**DCF (FCFF)**
FCFF = EBITDA − D&A, taxed, + D&A − Capex − ΔNWC.
Terminal value = FCFF₅ × (1 + g) / (WACC − g). Equity value = EV − net debt.

**WACC**
Kₑ = r_f + β × ERP. WACC = E/(D+E) × Kₑ + D/(D+E) × K_d × (1 − t).
India defaults: r_f 6.8%, ERP 6%. US defaults: r_f 4.2%, ERP 5%.

**Reverse DCF**
Uses Brent's root-finding method to solve for the constant revenue growth at which DCF value equals the market price.

**GBM**
S_{t+Δt} = S_t · exp((μ − σ²/2)Δt + σ√Δt · Z).

**Bootstrap**
Resamples actual daily returns, which keeps the fat tails and skew that GBM misses.

**Monte Carlo DCF**
Each run draws WACC ~ N, terminal g ~ U, a growth shift ~ N, terminal margin ~ N and capex intensity ~ N. The output is a distribution of fair values, not a single point estimate.

**VaR / CVaR**
Historical quantile, parametric (normal) and expected shortfall.

## Run the tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

Among other checks, the tests confirm that a zero-growth DCF equals a perpetuity, that a reverse DCF recovers its input growth, that GBM's mean matches e^{μT}, that a series has a beta of 1 against itself, and that bear < base < bull.

## Roadmap ideas
- LBO model tab (sources and uses, debt schedule, IRR/MOIC)
- Options pricing (Black-Scholes and Greeks) for F&O stocks
- Factor exposure (Fama-French) and portfolio optimisation
- PDF export of a one-page tear sheet

## Disclaimer
For research and education only. Not investment advice. Data from Yahoo Finance may be delayed, incomplete or wrong. Always check against company filings.

---
Built by [Alpha-analyst](https://github.com/Alpha-analyst) · MIT licence
