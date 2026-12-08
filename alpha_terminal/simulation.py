"""Monte Carlo engines: price paths (GBM, bootstrap) and DCF uncertainty."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from .valuation import DCFInputs, dcf


def gbm_paths(s0: float, mu: float, sigma: float, days: int = 252, n: int = 10_000,
              seed: int | None = 42) -> np.ndarray:
    """Paths of shape (n, days+1) under geometric Brownian motion (annual mu, sigma)."""
    rng = np.random.default_rng(seed)
    dt = 1 / 252
    z = rng.standard_normal((n, days))
    steps = (mu - 0.5 * sigma**2) * dt + sigma * np.sqrt(dt) * z
    return s0 * np.exp(np.hstack([np.zeros((n, 1)), np.cumsum(steps, axis=1)]))


def bootstrap_paths(returns: pd.Series, s0: float, days: int = 252, n: int = 10_000,
                    seed: int | None = 42) -> np.ndarray:
    """Resample historical daily returns: keeps fat tails and skew that GBM misses."""
    rng = np.random.default_rng(seed)
    r = np.asarray(returns.dropna(), dtype=float)
    draws = rng.choice(r, size=(n, days), replace=True)
    return s0 * np.hstack([np.ones((n, 1)), np.cumprod(1 + draws, axis=1)])


def fan(paths: np.ndarray, qs=(5, 25, 50, 75, 95)) -> pd.DataFrame:
    return pd.DataFrame({f"P{q}": np.percentile(paths, q, axis=0) for q in qs})


def path_stats(paths: np.ndarray, s0: float, levels: dict | None = None) -> dict:
    end = paths[:, -1]
    ret = end / s0 - 1
    out = {"Median end price": float(np.median(end)),
           "Mean end price": float(end.mean()),
           "P(gain)": float((end > s0).mean()),
           "5% worst return": float(np.percentile(ret, 5)),
           "95% best return": float(np.percentile(ret, 95)),
           "Expected max drawdown": float((paths / np.maximum.accumulate(paths, axis=1) - 1).min(axis=1).mean())}
    for name, lvl in (levels or {}).items():
        touch = (paths >= lvl).any(axis=1) if lvl > s0 else (paths <= lvl).any(axis=1)
        out[f"P(touch {name})"] = float(touch.mean())
    return out


def mc_dcf(base: DCFInputs, n: int = 5_000, wacc_sd: float = 0.01, g_range: float = 0.01,
           growth_sd: float = 0.03, margin_sd: float = 0.02, capex_sd: float = 0.01,
           seed: int | None = 7) -> np.ndarray:
    """Per-share values with uncertain WACC, terminal g, growth, margin and capex intensity."""
    rng = np.random.default_rng(seed)
    out = np.empty(n)
    gbar = float(np.mean(base.growth))
    for i in range(n):
        g = rng.uniform(base.g - g_range, base.g + g_range)
        w = max(rng.normal(base.wacc, wacc_sd), g + 0.02)
        shift = rng.normal(0, growth_sd)
        growth = tuple(np.clip(np.asarray(base.growth) + shift, -0.2, 0.5))
        me = float(np.clip(rng.normal(base.margin_end, margin_sd), 0.0, 0.8))
        cx = float(max(rng.normal(base.capex_pct, capex_sd), 0.0))
        out[i] = dcf(replace(base, wacc=w, g=g, growth=growth, margin_end=me, capex_pct=cx))["per_share"]
    return out


def scenarios(base: DCFInputs) -> pd.DataFrame:
    """Bear / base / bull with standard shocks around the base case."""
    gbar = np.asarray(base.growth)
    cases = {
        "Bear": replace(base, growth=tuple(gbar - 0.04), margin_end=base.margin_end - 0.03,
                        wacc=base.wacc + 0.01, g=base.g - 0.01),
        "Base": base,
        "Bull": replace(base, growth=tuple(gbar + 0.04), margin_end=base.margin_end + 0.02,
                        wacc=base.wacc - 0.005, g=base.g + 0.005),
    }
    rows = {k: {"Avg growth": float(np.mean(v.growth)), "Final margin": v.margin_end,
                "WACC": v.wacc, "Terminal g": v.g, "Value/share": dcf(v)["per_share"]}
            for k, v in cases.items()}
    return pd.DataFrame(rows).T
