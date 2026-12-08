"""Terminal design system: colours, CSS, Plotly layout and HTML panel helpers."""
from html import escape

AMBER = "#FB8B1E"   # labels, headers, active function
GREEN = "#2BD67B"
RED = "#FF433D"
BLUE = "#4AA3FF"
VIOLET = "#B48CFF"
GREY = "#8C8C8C"
BG = "#000000"
PANEL = "#0A0A0A"
GRID = "#1E1E1E"
LINE = "#2A2A2A"
TEXT = "#EDEDED"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&display=swap');
:root {{ --amber:{AMBER}; }}
html, body, [class*="css"], .stApp, .stMarkdown, input, textarea, button, select,
[data-testid="stDataFrame"] * {{ font-family:'IBM Plex Mono', Menlo, monospace !important; }}
.stApp {{ background:{BG}; }}
#MainMenu, footer, [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"] {{ display:none !important; }}
.block-container {{ padding:0.6rem 1.2rem 2.5rem; max-width:100%; }}
section[data-testid="stSidebar"] {{ background:{PANEL}; border-right:1px solid {LINE}; }}

/* command line */
div[data-testid="stTextInput"] input {{ background:#000; color:{AMBER}; border:1px solid {AMBER};
  border-radius:0; font-size:15px; letter-spacing:.04em; text-transform:uppercase; }}

/* function bar: clickable tabs (v1) driven by the command line (v2) */
div[role="radiogroup"] {{ gap:0 !important; flex-wrap:wrap; border-bottom:1px solid {LINE}; margin-bottom:6px; }}
div[role="radiogroup"] label {{ background:transparent; border:none; border-bottom:2px solid transparent;
  padding:6px 14px 5px !important; margin:0 !important; border-radius:0; cursor:pointer; }}
div[role="radiogroup"] label:hover {{ background:#111; }}
div[role="radiogroup"] label > div:first-child {{ display:none; }}
div[role="radiogroup"] label p {{ color:{GREY}; font-size:12.5px; font-weight:500; letter-spacing:.03em; }}
div[role="radiogroup"] label:has(input:checked) {{ border-bottom-color:{AMBER}; background:#0F0F0F; }}
div[role="radiogroup"] label:has(input:checked) p {{ color:{AMBER}; }}

/* KPI cards (v1) */
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:6px; margin:4px 0 10px; }}
.kpi {{ border:1px solid {LINE}; border-top:2px solid {AMBER}; background:{PANEL}; padding:7px 10px; }}
.kpi span {{ color:{GREY}; font-size:10.5px; display:block; text-transform:uppercase; letter-spacing:.06em; }}
.kpi b {{ color:{TEXT}; font-size:19px; font-weight:500; }}

/* monitor strip */
.mon {{ display:flex; gap:0; border-top:1px solid {LINE}; border-bottom:1px solid {LINE}; margin-bottom:6px;
  overflow-x:auto; white-space:nowrap; font-size:12px; }}
.mon div {{ padding:3px 12px; border-right:1px solid {LINE}; }}
.mon b {{ color:{AMBER}; font-weight:500; margin-right:6px; }}

/* security header */
.hdr {{ display:flex; flex-wrap:wrap; gap:18px; align-items:baseline; padding:4px 0 6px;
  border-bottom:2px solid {AMBER}; margin-bottom:8px; }}
.hdr .tk {{ background:{AMBER}; color:#000; font-weight:600; padding:1px 8px; font-size:16px; }}
.hdr .nm {{ color:{TEXT}; font-size:14px; }}
.hdr .px {{ color:{TEXT}; font-size:22px; font-weight:500; }}
.up {{ color:{GREEN} !important; }} .dn {{ color:{RED} !important; }} .mu {{ color:{GREY}; font-size:12px; }}
.am {{ color:{AMBER}; }}

/* panels */
.pnl {{ border:1px solid {LINE}; background:{PANEL}; margin-bottom:8px; }}
.pnl-h {{ display:flex; justify-content:space-between; background:#141414; border-bottom:1px solid {LINE};
  padding:3px 8px; color:{AMBER}; font-size:12px; font-weight:600; letter-spacing:.06em; }}
.pnl-h span {{ color:{GREY}; font-weight:400; }}
.pnl-b {{ padding:6px 8px; }}
table.kv {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
table.kv td {{ padding:2px 4px; border-bottom:1px dotted {GRID}; }}
table.kv td:first-child {{ color:{AMBER}; white-space:nowrap; }}
table.kv td:last-child {{ text-align:right; color:{TEXT}; }}
table.grid {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
table.grid th {{ color:{AMBER}; font-weight:500; text-align:right; border-bottom:1px solid {LINE}; padding:3px 6px; }}
table.grid th:first-child, table.grid td:first-child {{ text-align:left; }}
table.grid td {{ text-align:right; padding:2px 6px; border-bottom:1px dotted {GRID}; color:{TEXT}; }}
table.grid tr.tot td {{ border-top:1px solid {AMBER}; font-weight:600; }}
.news a {{ color:{TEXT}; text-decoration:none; }} .news a:hover {{ color:{AMBER}; }}
.news div {{ padding:4px 0; border-bottom:1px dotted {GRID}; font-size:12.5px; }}
.status {{ position:fixed; bottom:0; left:0; right:0; background:{AMBER}; color:#000; font-size:11.5px;
  padding:2px 12px; z-index:999; font-weight:500; display:flex; gap:24px; }}
div[data-testid="stMetric"], div[data-testid="stExpander"] {{ border:1px solid {LINE}; border-radius:0; background:{PANEL}; }}
.stNumberInput label p, .stSlider label p, .stSelectbox label p, .stRadio > label p {{ color:{AMBER}; font-size:11.5px; }}
.stDownloadButton button {{ border-radius:0; border:1px solid {AMBER}; color:{AMBER}; background:#000; }}
</style>
"""


def layout(fig, title: str | None = None, height: int = 420):
    fig.update_layout(
        template="plotly_dark", height=height, paper_bgcolor=PANEL, plot_bgcolor=PANEL,
        font=dict(family="IBM Plex Mono, Menlo, monospace", size=11, color=TEXT),
        title=dict(text=title, font=dict(color=AMBER, size=12), x=0.01) if title else None,
        margin=dict(l=8, r=8, t=34 if title else 8, b=8),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, bgcolor="rgba(0,0,0,0)", font=dict(size=10)),
        hovermode="x unified", hoverlabel=dict(bgcolor="#141414", bordercolor=AMBER, font_family="IBM Plex Mono"),
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, showspikes=True, spikecolor=GREY, spikethickness=1,
                     linecolor=LINE)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=LINE, side="right")
    return fig


def kpi(label: str, value: str, cls: str = "") -> str:
    return f'<div class="kpi"><span>{escape(label)}</span><b class="{cls}">{escape(str(value))}</b></div>'


def kpis(items) -> str:
    """items: iterable of (label, value[, css class]) -> a responsive row of KPI cards."""
    return "<div class='kpis'>" + "".join(kpi(*(tuple(i) + ("",))[:3]) for i in items) + "</div>"


def panel(title: str, body_html: str, right: str = "") -> str:
    return (f"<div class='pnl'><div class='pnl-h'>{escape(title)}<span>{escape(right)}</span></div>"
            f"<div class='pnl-b'>{body_html}</div></div>")


def kv(rows) -> str:
    """rows: iterable of (label, value[, css class])."""
    out = []
    for r in rows:
        lbl, val, cls = (r + ("",))[:3]
        out.append(f"<tr><td>{escape(str(lbl))}</td><td class='{cls}'>{escape(str(val))}</td></tr>")
    return "<table class='kv'>" + "".join(out) + "</table>"


def grid(df, fmt=None, total_last: bool = False, color_cols=()) -> str:
    """Render a DataFrame as a dense terminal table. fmt: callable or {col: callable}."""
    fmt = fmt or {}
    head = "<tr><th></th>" + "".join(f"<th>{escape(str(c))}</th>" for c in df.columns) + "</tr>"
    body = []
    for i, (idx, row) in enumerate(df.iterrows()):
        cells = []
        for c, v in row.items():
            f = fmt.get(c) if isinstance(fmt, dict) else fmt
            s = f(v) if f and v == v and v is not None else ("—" if v is None or v != v else str(v))
            cls = ""
            if c in color_cols and isinstance(v, (int, float)) and v == v:
                cls = "up" if v > 0 else "dn" if v < 0 else ""
            cells.append(f"<td class='{cls}'>{escape(s)}</td>")
        tr = " class='tot'" if total_last and i == len(df) - 1 else ""
        body.append(f"<tr{tr}><td>{escape(str(idx))}</td>{''.join(cells)}</tr>")
    return "<table class='grid'>" + head + "".join(body) + "</table>"


def fmt_num(x, cur: str = "", digits: int = 2) -> str:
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


def chg_cls(x) -> str:
    return "" if x is None or x != x else ("up" if x >= 0 else "dn")
