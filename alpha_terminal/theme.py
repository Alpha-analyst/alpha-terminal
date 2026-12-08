"""Terminal look: colours, CSS and a Plotly layout helper."""

AMBER = "#FFA028"
GREEN = "#2BD67B"
RED = "#FF4D4D"
BLUE = "#3FA9F5"
GREY = "#8A8F98"
BG = "#0B0E11"
PANEL = "#12161C"
GRID = "#1F252D"
TEXT = "#E6E6E6"

CSS = f"""
<style>
html, body, [class*="css"], .stMarkdown, .stDataFrame {{ font-family: 'IBM Plex Mono', 'Menlo', monospace; }}
.block-container {{ padding-top: 1.2rem; max-width: 1500px; }}
.tbar {{ display:flex; flex-wrap:wrap; gap:18px; align-items:baseline; border-bottom:1px solid {AMBER};
        padding:4px 0 8px; margin-bottom:10px; }}
.tk {{ color:{AMBER}; font-weight:600; font-size:20px; }}
.px {{ font-size:20px; color:{TEXT}; }}
.up {{ color:{GREEN}; }} .dn {{ color:{RED}; }} .mu {{ color:{GREY}; font-size:12px; }}
.kpi {{ border:1px solid {GRID}; background:{PANEL}; padding:8px 10px; border-radius:3px; }}
.kpi span {{ color:{GREY}; font-size:11px; display:block; text-transform:uppercase; letter-spacing:.05em; }}
.kpi b {{ color:{TEXT}; font-size:17px; font-weight:500; }}
.sec {{ color:{AMBER}; font-weight:600; letter-spacing:.06em; border-bottom:1px solid {GRID};
        margin:14px 0 6px; padding-bottom:3px; font-size:13px; }}
.stTabs [data-baseweb="tab"] {{ font-family:'IBM Plex Mono', monospace; color:{GREY}; }}
.stTabs [aria-selected="true"] {{ color:{AMBER} !important; }}
</style>
"""


def layout(fig, title: str | None = None, height: int = 420):
    fig.update_layout(
        template="plotly_dark", height=height, paper_bgcolor=BG, plot_bgcolor=BG,
        font=dict(family="IBM Plex Mono, Menlo, monospace", size=11, color=TEXT),
        title=dict(text=title, font=dict(color=AMBER, size=13)) if title else None,
        margin=dict(l=10, r=10, t=40 if title else 10, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0, bgcolor="rgba(0,0,0,0)"),
        hovermode="x unified",
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, showspikes=True, spikecolor=GREY, spikethickness=1)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def kpi(label: str, value: str, cls: str = "") -> str:
    return f'<div class="kpi"><span>{label}</span><b class="{cls}">{value}</b></div>'


def fmt_num(x, cur: str = "", digits: int = 2) -> str:
    """Compact number: 1.2T / 3.4B / 5.6M with an optional currency prefix."""
    if x is None or x != x:
        return "—"
    a = abs(x)
    for d, s in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if a >= d:
            return f"{cur}{x / d:,.{digits}f}{s}"
    return f"{cur}{x:,.{digits}f}"


def pct(x, digits: int = 1, sign: bool = False) -> str:
    if x is None or x != x:
        return "—"
    return f"{x * 100:+.{digits}f}%" if sign else f"{x * 100:.{digits}f}%"
