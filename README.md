# 📟 Alpha Terminal

> This project is **Episode 5: The terminal awakens** of [Alpha Analyst](https://alpha-analyst.github.io/#ep-alpha-terminal), my portfolio told as a manga.

**A Bloomberg / LSEG-style equity research terminal in Python.** Type any NSE, BSE or global ticker and get a full research pack: market overview, technical charts, financial statements, a fully editable DCF, Monte Carlo simulations, risk analytics and peer comparison, all in a dark trading-terminal interface.

![tests](https://github.com/Alpha-analyst/alpha-terminal/actions/workflows/ci.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

### 🔗 Try it

| | Link | What you get |
|---|---|---|
| **Live demo** | **[alpha-analyst.github.io/alpha-terminal](https://alpha-analyst.github.io/alpha-terminal/)** | Click through all 10 screens in your browser. Nothing to install; runs on demo data. |
| **Full live app** | **[alpha-analyst-terminal.streamlit.app](https://alpha-analyst-terminal.streamlit.app)** | The complete app with live NSE / BSE / US data, editable models and exports. |
| **Source code** | [github.com/Alpha-analyst/alpha-terminal](https://github.com/Alpha-analyst/alpha-terminal) | Python package, Streamlit app and 46 unit tests |

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://alpha-analyst-terminal.streamlit.app)

<!-- ![Alpha Terminal](docs/screenshot.png) -->

---

## Features

Alpha Terminal combines a terminal **command line** with **clickable tabs**: type `TCS DCF` and press Enter, or just click a tab. Every screen opens with **KPI cards** for the headline numbers, then dense terminal panels. A live **market monitor strip** runs across the top and a status bar along the bottom.

```
GUJALKALI DES <GO>        TCS DCF        RELIANCE BSE GP        AAPL US LBO        HELP
```

| Function | Name | What it shows |
|---|---|---|
| `DES` | Description launchpad | Key statistics (valuation, profitability, leverage) · 1-year chart · total returns 1D–3Y · **analyst consensus and target prices** · 52-week range bar · technical and risk snapshots · top news |
| `GP` | Graph price | Candle / OHLC / line chart · SMA 20/50/200 · Bollinger Bands · volume · RSI · MACD · weekend gaps removed · study values |
| `FA` | Financial analysis | 12-line highlights (growth, margins, FCF conversion, ROE, debt/EBITDA) · charts · full statements · CSV export |
| `DCF` | Discounted cash flow | Editable 5-year FCFF model · EV-to-equity bridge · WACC × g heatmap · reverse DCF · bear/base/bull and probability-weighted value · football field including analyst targets · CSV export |
| `LBO` | Leveraged buyout | Sources and uses · senior and subordinated debt with mandatory amortisation and **cash sweep** · credit stats · **IRR / MOIC** · value-creation bridge (EBITDA growth, multiple expansion, deleveraging) · IRR heatmap over entry and exit multiples |
| `MC` | Monte Carlo | GBM or historical-bootstrap price fans · probability of touching the 52-week high/low · expected drawdown · Monte Carlo DCF fair-value distribution |
| `RISK` | Risk analytics | Sharpe, Sortino, Calmar, VaR / CVaR, skew, kurtosis, beta, alpha · underwater curve · fat tails vs normal · rolling volatility and beta · **monthly return heatmap** · stress test · position VaR |
| `OVME` | Option valuation | Black-Scholes-Merton price · all Greeks · implied volatility from a market premium · P&L today vs at expiry · delta and gamma profiles |
| `COMP` | Comparables | Peer multiples table with median row · 1-year relative performance |
| `N` | News | Latest headlines with source and time |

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

## Data sources

| Data | Source |
|---|---|
| NSE stock prices (daily history, adjusted for splits and bonuses) | **NSE Bhavcopy** MCP server: official NSE end-of-day files |
| NSE live quote (last traded price, day's range, volume) | **NSE Live** MCP server: refreshed every minute in market hours |
| Nifty 50, Nifty Bank, India VIX (monitor strip and benchmark) | NSE Live and NSE Bhavcopy |
| BSE and US stocks, financial statements, analyst targets, news | Yahoo Finance (yfinance) |

The app talks to both NSE servers directly over the Model Context Protocol (streamable HTTP,
JSON-RPC), with no extra SDK. To switch NSE data on, add the two server URLs as
environment variables, or as Streamlit secrets (on Streamlit Cloud: **Manage app → Settings → Secrets**):

```toml
NSE_LIVE_URL = "https://<nse-live-server>/mcp"
NSE_BHAVCOPY_URL = "https://<nse-bhavcopy-server>/mcp"
```

The header and status bar show which source is in use (`NSE official · live 15:29` or
`Yahoo Finance · delayed`). If an NSE server is slow or down, that ticker quietly falls back to Yahoo.

## Project structure

```
alpha-terminal/
├── app.py                     # Streamlit terminal UI (10 functions)
├── alpha_terminal/
│   ├── nse.py               # NSE Live + Bhavcopy MCP client, split/bonus adjustment
│   ├── data.py                # yfinance loaders, news, market monitor, demo data
│   ├── technicals.py          # SMA, EMA, RSI, MACD, Bollinger, ATR, signals
│   ├── risk.py                # returns, Sharpe/Sortino, drawdown, beta, VaR/CVaR, stress test
│   ├── valuation.py           # FCFF DCF, sensitivity, reverse DCF, CAPM WACC, multiples
│   ├── simulation.py          # GBM, bootstrap, Monte Carlo DCF, scenarios
│   ├── lbo.py                 # LBO: sources & uses, debt schedule, cash sweep, IRR/MOIC
│   ├── options.py             # Black-Scholes-Merton, Greeks, implied volatility
│   ├── commands.py            # command-line parser (TICKER [MARKET] [FUNCTION])
│   └── theme.py               # terminal design system, panels, tables, Plotly layout
├── tests/                     # 46 unit tests for the finance maths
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

**LBO**
Interest is charged on opening debt balances, so there's no circular reference. Free cash flow first covers mandatory amortisation, then 100% of the excess repays senior debt. IRR = MOIC^(1/n) − 1, since there are no interim dividends. The value-creation bridge splits the equity gain into EBITDA growth, change in multiple and debt paydown, net of fees.

**Options**
Black-Scholes-Merton with continuous dividend yield. Vega is per 1 vol point and theta is per calendar day. Implied volatility is solved with Brent's method.

**VaR / CVaR**
Historical quantile, parametric (normal) and expected shortfall.

## Run the tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

Among other checks, the tests confirm that a zero-growth DCF equals a perpetuity, that a reverse DCF recovers its input growth, that GBM's mean matches e^{μT}, that LBO sources equal uses, that the value-creation bridge adds up to exit equity, that leverage raises IRR when returns beat the cost of debt, that put-call parity holds, and that implied volatility round-trips.

## Roadmap ideas
- Portfolio tab (PORT): holdings, factor exposure, efficient frontier
- Earnings tab (EE): quarterly results vs estimates
- One-page PDF tear sheet export
- Live NSE option chain with an implied-volatility smile

## Disclaimer
For research and education only. Not investment advice. Data from Yahoo Finance may be delayed, incomplete or wrong. Always check against company filings.

---
Built by [Alpha-analyst](https://github.com/Alpha-analyst) · MIT licence
