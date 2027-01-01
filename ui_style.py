"""Look and feel for the Streamlit app: one CSS block and a few HTML helpers."""
from __future__ import annotations

import html

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea, select { font-family: 'Inter', system-ui, sans-serif !important; }
.block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1240px; }
[data-testid="stHeader"] { background: transparent; }

/* sidebar */
[data-testid="stSidebar"] { background: linear-gradient(180deg, #0b3b38 0%, #0f2f4a 100%); }
[data-testid="stSidebar"] * { color: #e6f4f1 !important; }
[data-testid="stSidebar"] .stButton button { background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.2); }
[data-testid="stSidebar"] .stButton button:hover { background: rgba(255,255,255,.16); }
.ns-brand { display:flex; align-items:center; gap:10px; font-weight:800; font-size:1.35rem; letter-spacing:-.02em; margin: .2rem 0 1.2rem; }
.ns-brand .dot { width:14px; height:14px; border-radius:50%; background:#f59e0b; box-shadow:0 0 0 5px rgba(245,158,11,.25); }
.ns-user { background: rgba(255,255,255,.08); border-radius: 12px; padding: 10px 12px; margin-bottom: 1rem; font-size: .9rem; }
.ns-user b { font-size: 1rem; }

/* hero */
.ns-hero { background: radial-gradient(1200px 300px at 0% 0%, #14b8a6 0%, transparent 60%),
                       linear-gradient(120deg, #0f766e 0%, #1e3a8a 100%);
           color: #fff; border-radius: 20px; padding: 26px 30px; margin-bottom: 1.3rem;
           box-shadow: 0 10px 30px rgba(15, 118, 110, .25); }
.ns-hero h1 { color:#fff; font-size: 1.9rem; font-weight: 800; letter-spacing: -.02em; margin: 0 0 4px; padding: 0; }
.ns-hero p { margin: 0; opacity: .88; }
.ns-chips { display:flex; gap:10px; flex-wrap:wrap; margin-top: 14px; }
.ns-chip { background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.22); padding: 6px 12px; border-radius: 999px; font-size: .85rem; }

/* stat tiles */
.ns-tiles { display:grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin-bottom: 1.2rem; }
.ns-tile { background:#fff; border:1px solid #e5e7eb; border-radius:16px; padding: 14px 16px; box-shadow: 0 1px 3px rgba(16,24,40,.06); }
.ns-tile .k { color:#6b7280; font-size:.78rem; font-weight:600; text-transform:uppercase; letter-spacing:.04em; }
.ns-tile .v { font-size:1.35rem; font-weight:800; color:#111827; margin-top: 2px; letter-spacing: -.01em;
              white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ns-tile .s { color:#6b7280; font-size:.8rem; margin-top: 2px; }

/* section titles */
.ns-section { font-size: 1.1rem; font-weight: 700; color: #111827; margin: .4rem 0 .6rem; display:flex; align-items:center; gap:8px; }
.ns-section .live { font-size:.7rem; font-weight:700; color:#059669; background:#d1fae5; padding:2px 8px; border-radius:999px; }
.ns-muted { color:#6b7280; font-size:.86rem; }

/* prediction cards */
.ns-pred { display:flex; align-items:center; gap:14px; background:#fff; border:1px solid #e5e7eb; border-radius:16px;
           padding: 14px 16px; margin-bottom: 10px; box-shadow: 0 1px 3px rgba(16,24,40,.06); }
.ns-pred .rank { flex: 0 0 38px; height:38px; border-radius: 12px; color:#fff; font-weight:800; display:flex; align-items:center; justify-content:center; font-size: 1.05rem; }
.ns-pred .body { flex: 1; min-width: 0; }
.ns-pred .name { font-weight: 700; color:#111827; }
.ns-pred .meta { color:#6b7280; font-size:.82rem; margin-top: 1px; }
.ns-pred .bar { height: 7px; background:#f3f4f6; border-radius:999px; margin-top: 8px; overflow:hidden; }
.ns-pred .bar span { display:block; height:100%; border-radius:999px; }
.ns-pred .pct { font-weight: 800; font-size: 1.35rem; color:#111827; white-space: nowrap; }
.ns-empty { border: 2px dashed #e5e7eb; border-radius: 16px; padding: 28px; text-align:center; color:#6b7280; }

/* containers & inputs */
[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 16px !important; }
.stButton button[kind="primary"] { background: linear-gradient(120deg, #0f766e, #1e40af); border: 0; font-weight: 600; }
.stButton button { border-radius: 10px; }
[data-testid="stDataFrame"] { border: 1px solid #e5e7eb; border-radius: 14px; overflow: hidden; }
iframe[title="streamlit_folium.st_folium"] { border-radius: 16px; box-shadow: 0 4px 18px rgba(16,24,40,.10); }

/* auth page */
.ns-auth-brand { background: linear-gradient(140deg, #0f766e 0%, #1e3a8a 100%); color:#fff; border-radius: 22px;
                 padding: 34px 32px; min-height: 430px; box-shadow: 0 12px 34px rgba(30,58,138,.25); }
.ns-auth-brand h1 { color:#fff; font-size: 2.1rem; font-weight: 800; letter-spacing:-.02em; margin: 14px 0 6px; padding: 0; }
.ns-auth-brand li { margin: 8px 0; opacity: .92; }
</style>
"""

RANK_COLORS = ["#0f766e", "#2563eb", "#d97706"]


def esc(s) -> str:
    return html.escape(str(s))


def hero(title: str, subtitle: str, chips: list[str] | None = None) -> str:
    chip_html = "".join(f'<span class="ns-chip">{esc(c)}</span>' for c in chips or [])
    return (f'<div class="ns-hero"><h1>{esc(title)}</h1><p>{esc(subtitle)}</p>'
            f'{f"<div class=ns-chips>{chip_html}</div>" if chip_html else ""}</div>')


def tiles(items: list[tuple[str, str, str]]) -> str:
    """items: (label, value, sub)"""
    inner = "".join(f'<div class="ns-tile"><div class="k">{esc(k)}</div><div class="v" title="{esc(v)}">{esc(v)}</div>'
                    f'<div class="s">{esc(s)}</div></div>' for k, v, s in items)
    return f'<div class="ns-tiles">{inner}</div>'


def section(title: str, live: bool = False) -> str:
    return f'<div class="ns-section">{esc(title)}{" <span class=live>● LIVE</span>" if live else ""}</div>'


def prediction_card(rank: int, p: dict) -> str:
    color = RANK_COLORS[rank - 1]
    extra = f" · gone here {p['visits_from_here']}× from this spot" if p.get("visits_from_here") else ""
    width = max(2.0, p["probability"] * 100)
    return (f'<div class="ns-pred"><div class="rank" style="background:{color}">{rank}</div>'
            f'<div class="body"><div class="name">{esc(p["name"])}</div>'
            f'<div class="meta">{esc(p["area"])} · {esc(p["category"].replace("_", " "))} · '
            f'{p["distance_km"]} km away{esc(extra)}</div>'
            f'<div class="bar"><span style="width:{width:.1f}%;background:{color}"></span></div></div>'
            f'<div class="pct">{p["probability"]:.1%}</div></div>')
