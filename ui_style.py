"""Syncromove look and feel: a dark, violet "night city" theme with glass cards,
hover lifts and pop-in animations. All artwork is original inline SVG/CSS."""
from __future__ import annotations

import html
import re

BRAND = "Syncromove"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@500;600;700;800&family=Inter:wght@400;500;600;700&display=swap');

:root {
  --sm-bg: #07051a; --sm-ink: #f4f1ff; --sm-dim: #b7afd6; --sm-faint: #8b83b3;
  --sm-violet: #a78bfa; --sm-violet-2: #7c3aed; --sm-pink: #f472b6; --sm-cyan: #22d3ee;
  --sm-glass: rgba(255,255,255,.055); --sm-glass-2: rgba(255,255,255,.09); --sm-line: rgba(255,255,255,.11);
  --sm-radius: 22px;
}

/* ---------- page background: nebula + stars ---------- */
.stApp {
  background:
    radial-gradient(900px 520px at 8% -10%, rgba(124,58,237,.45), transparent 60%),
    radial-gradient(700px 480px at 95% 5%, rgba(244,114,182,.22), transparent 60%),
    radial-gradient(900px 600px at 70% 110%, rgba(34,211,238,.13), transparent 60%),
    linear-gradient(180deg, #0b0722 0%, #07051a 55%, #050414 100%) fixed;
  color: var(--sm-ink);
}
.stApp::before {  /* star field */
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0; opacity: .55;
  background-image:
    radial-gradient(1px 1px at 20px 30px, #fff 50%, transparent 51%),
    radial-gradient(1px 1px at 120px 80px, #d9ccff 50%, transparent 51%),
    radial-gradient(1.5px 1.5px at 200px 160px, #fff 50%, transparent 51%),
    radial-gradient(1px 1px at 280px 40px, #fbcfe8 50%, transparent 51%),
    radial-gradient(1px 1px at 340px 220px, #fff 50%, transparent 51%);
  background-size: 380px 260px;
  animation: smTwinkle 6s ease-in-out infinite alternate;
}
@keyframes smTwinkle { from { opacity: .35 } to { opacity: .7 } }

html, body, [class*="css"], .stMarkdown, p, li, label, input, textarea, button, select {
  font-family: 'Inter', system-ui, sans-serif !important; }
h1, h2, h3, .sm-display { font-family: 'Sora', 'Inter', sans-serif !important; letter-spacing: -.02em; }
.block-container { padding-top: 1.4rem; padding-bottom: 4rem; max-width: 1280px; position: relative; z-index: 1; }
[data-testid="stHeader"] { background: transparent; }
a { color: var(--sm-violet) !important; }

/* ---------- animations ---------- */
@keyframes smFadeUp { from { opacity: 0; transform: translateY(18px) } to { opacity: 1; transform: none } }
@keyframes smPop { 0% { opacity: 0; transform: scale(.9) translateY(10px) }
                   70% { opacity: 1; transform: scale(1.02) } 100% { transform: scale(1) } }
@keyframes smGlow { 0%,100% { box-shadow: 0 0 0 0 rgba(167,139,250,.0) } 50% { box-shadow: 0 0 28px 2px rgba(167,139,250,.35) } }
@keyframes smDash { to { stroke-dashoffset: 0 } }
@keyframes smPulse { 0% { r: 4; opacity: 1 } 100% { r: 18; opacity: 0 } }
@keyframes smFloat { 0%,100% { transform: translateY(0) } 50% { transform: translateY(-6px) } }

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] { background: linear-gradient(180deg, rgba(21,13,52,.92), rgba(9,6,28,.96));
  border-right: 1px solid var(--sm-line); backdrop-filter: blur(16px); }
[data-testid="stSidebar"] * { color: var(--sm-ink) !important; }
[data-testid="stSidebar"] [role="radiogroup"] label { padding: 8px 10px; border-radius: 12px; transition: background .2s, transform .2s; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: var(--sm-glass-2); transform: translateX(3px); }
.sm-brand { display:flex; align-items:center; gap:10px; font: 800 1.35rem 'Sora', sans-serif; margin: .2rem 0 1.2rem; }
.sm-logo { width: 30px; height: 30px; border-radius: 10px; display:grid; place-items:center;
  background: conic-gradient(from 210deg, #7c3aed, #f472b6, #22d3ee, #7c3aed); box-shadow: 0 0 18px rgba(167,139,250,.55); }
.sm-logo svg { width: 18px; height: 18px; }
.sm-user { background: var(--sm-glass); border: 1px solid var(--sm-line); border-radius: 16px; padding: 12px 14px;
  margin-bottom: 1rem; font-size: .88rem; }
.sm-user b { font-size: 1rem; }

/* ---------- hero ---------- */
.sm-hero { position: relative; overflow: hidden; border-radius: 28px; padding: 38px 40px 34px;
  background: linear-gradient(120deg, rgba(124,58,237,.35), rgba(15,10,45,.6) 55%, rgba(34,211,238,.12));
  border: 1px solid var(--sm-line); box-shadow: 0 30px 80px rgba(8,4,30,.6), inset 0 1px 0 rgba(255,255,255,.08);
  margin-bottom: 1.4rem; animation: smFadeUp .6s ease both; min-height: 230px; }
.sm-hero .art { position: absolute; right: -10px; bottom: -6px; width: 56%; max-width: 640px; opacity: .95; pointer-events: none;
  -webkit-mask-image: linear-gradient(to right, transparent 0%, #000 38%); mask-image: linear-gradient(to right, transparent 0%, #000 38%); }
.sm-hero .txt p { text-shadow: 0 2px 12px rgba(7,5,26,.9); }
.sm-hero .txt { position: relative; max-width: 560px; }
.sm-eyebrow { display:inline-flex; align-items:center; gap:8px; background: #fff; color: #0b0722; font-weight: 700;
  font-size: .72rem; letter-spacing: .04em; padding: 6px 12px; border-radius: 999px; text-transform: uppercase; }
.sm-hero h1 { font: 800 2.6rem/1.08 'Sora', sans-serif; margin: 14px 0 10px; padding: 0; color: #fff; }
.sm-hero h1 span { background: linear-gradient(90deg, #c4b5fd, #f9a8d4 60%, #67e8f9);
  -webkit-background-clip: text; background-clip: text; color: transparent; }
.sm-hero p { color: var(--sm-dim); margin: 0; font-size: 1.02rem; }
.sm-chips { display:flex; gap:10px; flex-wrap:wrap; margin-top: 18px; }
.sm-chip { background: var(--sm-glass-2); border: 1px solid var(--sm-line); padding: 7px 14px; border-radius: 999px;
  font-size: .82rem; color: var(--sm-ink); backdrop-filter: blur(8px); transition: transform .2s, background .2s; }
.sm-chip:hover { transform: translateY(-2px); background: rgba(167,139,250,.22); }

/* ---------- section header (thin rule + title, like an editorial page) ---------- */
.sm-section { margin: 1.2rem 0 .8rem; animation: smFadeUp .5s ease both; }
.sm-section .rule { width: 46px; height: 2px; background: linear-gradient(90deg, #fff, rgba(255,255,255,0)); margin-bottom: 10px; }
.sm-section .t { font: 700 1.35rem 'Sora', sans-serif; color: #fff; display:flex; align-items:center; gap:10px; }
.sm-section .d { color: var(--sm-faint); font-size: .9rem; margin-top: 4px; font-weight: 300; }
.sm-live { font: 700 .66rem 'Inter', sans-serif; color: #6ee7b7; background: rgba(16,185,129,.15); border: 1px solid rgba(110,231,183,.3);
  padding: 3px 9px; border-radius: 999px; letter-spacing: .06em; }
.sm-live::before { content: "●"; margin-right: 5px; animation: smTwinkle 1s ease-in-out infinite alternate; }

/* ---------- open stat strip (no boxes) ---------- */
.sm-stats { display:flex; flex-wrap:wrap; margin: .4rem 0 1.6rem; border-top: 1px solid var(--sm-line); }
.sm-stat { flex: 1 1 150px; position: relative; padding: 18px 22px 6px 0; margin-right: 22px;
  animation: smFadeUp .6s ease both; cursor: default; }
.sm-stat + .sm-stat { padding-left: 22px; border-left: 1px solid var(--sm-line); }
.sm-stat::before { content:""; position:absolute; top:-1px; left:0; height:2px; width:28px;
  background: linear-gradient(90deg, #fff, rgba(255,255,255,0)); transition: width .45s ease; }
.sm-stat + .sm-stat::before { left: 22px; }
.sm-stat:hover::before { width: calc(100% - 22px); background: linear-gradient(90deg, #c4b5fd, #f9a8d4, #67e8f9); }
.sm-stat .v { font: 800 2.3rem/1.05 'Sora', sans-serif; letter-spacing: -.03em;
  background: linear-gradient(180deg, #fff 30%, #c4b5fd); -webkit-background-clip: text; background-clip: text; color: transparent;
  transition: transform .3s ease; display: inline-block; }
.sm-stat:hover .v { transform: translateY(-3px); }
.sm-stat .k { color: var(--sm-dim); font-size: .78rem; font-weight: 600; text-transform: uppercase; letter-spacing: .12em; margin-top: 8px; }
.sm-stat .s { color: var(--sm-faint); font-size: .8rem; margin-top: 2px; font-weight: 300; }

/* ---------- journey line: top places as stops on a glowing route ---------- */
.sm-journey { position: relative; margin: .4rem 0 2rem; padding: 0 8px; animation: smFadeUp .6s ease both; }
.sm-journey svg { width: 100%; height: 150px; display:block; overflow: visible; }
.sm-journey .stop { cursor: default; }
.sm-journey .stop circle.n { transition: r .25s ease; }
.sm-journey .stop:hover circle.n { r: 13; }
.sm-journey .stop text { fill: #fff; font: 600 13px 'Inter', sans-serif; }
.sm-journey .stop text.c { fill: var(--sm-faint); font: 400 12px 'Inter', sans-serif; }
.sm-journey .stop:hover text { fill: #f9a8d4; }

/* ---------- predictions: open ranked list (no boxes) ---------- */
.sm-rank { border-top: 1px solid var(--sm-line); }
.sm-pred { display:grid; grid-template-columns: 64px 1fr auto; align-items:center; gap: 6px 14px; position: relative;
  padding: 18px 6px 18px 0; border-bottom: 1px solid var(--sm-line); cursor: default;
  transition: padding .3s ease, background .3s ease; animation: smFadeUp .55s ease both; }
.sm-pred::after { content:""; position:absolute; left:0; bottom:-1px; height:1px; width:0; transition: width .5s ease;
  background: linear-gradient(90deg, var(--c), transparent); }
.sm-pred:hover { padding-left: 12px; background: linear-gradient(90deg, rgba(167,139,250,.08), transparent 70%); }
.sm-pred:hover::after { width: 100%; }
.sm-pred .rank { font: 800 2.2rem/1 'Sora', sans-serif; color: transparent; -webkit-text-stroke: 1.4px var(--c);
  transition: color .3s ease, text-shadow .3s ease; }
.sm-pred:hover .rank { color: var(--c); text-shadow: 0 0 24px var(--c); }
.sm-pred .name { font: 700 1.12rem 'Sora', sans-serif; color:#fff; }
.sm-pred .meta { color: var(--sm-dim); font-size: .8rem; margin-top: 3px; font-weight: 300; }
.sm-pred .bar { height: 2px; background: rgba(255,255,255,.08); margin-top: 10px; overflow: hidden; }
.sm-pred .bar span { display:block; height: 100%; transform-origin: left; animation: smGrow 1.1s ease both .25s;
  box-shadow: 0 0 10px var(--c); }
@keyframes smGrow { from { transform: scaleX(0) } to { transform: scaleX(1) } }
.sm-pred .pct { font: 800 1.9rem 'Sora', sans-serif; color:#fff; white-space: nowrap; letter-spacing: -.03em; }
.sm-pred .pct small { font-size: .9rem; color: var(--sm-dim); font-weight: 600; }
.sm-empty { border: 1.5px dashed rgba(167,139,250,.35); border-radius: 20px; padding: 34px 24px; text-align:center;
  color: var(--sm-dim); background: rgba(124,58,237,.06); animation: smFadeUp .5s ease both; }
.sm-empty .icon { font-size: 2rem; display:block; margin-bottom: 6px; animation: smFloat 3s ease-in-out infinite; }

/* ---------- Streamlit widgets ---------- */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) { border-radius: var(--sm-radius) !important; }
div[data-testid="stVerticalBlockBorderWrapper"][style*="border"] , .stForm {
  background: var(--sm-glass) !important; border: 1px solid var(--sm-line) !important; border-radius: var(--sm-radius) !important;
  backdrop-filter: blur(14px); transition: border-color .25s, box-shadow .25s; animation: smFadeUp .5s ease both; }
div[data-testid="stVerticalBlockBorderWrapper"][style*="border"]:hover, .stForm:hover {
  border-color: rgba(167,139,250,.45) !important; box-shadow: 0 16px 50px rgba(8,4,30,.5); }
.stButton button, .stFormSubmitButton button, .stLinkButton a {
  border-radius: 999px !important; padding: .55rem 1.3rem !important; font-weight: 600 !important;
  border: 1px solid var(--sm-line) !important; background: var(--sm-glass-2) !important; color: #fff !important;
  transition: transform .2s ease, box-shadow .25s, background .25s !important; }
.stButton button:hover, .stFormSubmitButton button:hover, .stLinkButton a:hover {
  transform: translateY(-2px); box-shadow: 0 10px 28px rgba(124,58,237,.35); background: rgba(167,139,250,.2) !important; }
.stButton button[kind="primary"], .stFormSubmitButton button[kind="primary"], .stFormSubmitButton button {
  background: #fff !important; color: #0b0722 !important; border: 0 !important; }
.stButton button[kind="primary"]:hover, .stFormSubmitButton button:hover {
  background: #fff !important; box-shadow: 0 0 0 4px rgba(167,139,250,.35), 0 12px 32px rgba(167,139,250,.45); }
.stTextInput input, .stDateInput input, .stTimeInput input, [data-baseweb="select"] > div {
  background: rgba(255,255,255,.06) !important; border-radius: 14px !important; border-color: var(--sm-line) !important; }
[data-baseweb="tab-list"] { gap: 6px; background: var(--sm-glass); padding: 6px; border-radius: 999px; border: 1px solid var(--sm-line); width: fit-content; }
[data-baseweb="tab"] { border-radius: 999px !important; padding: 6px 16px !important; transition: background .2s; }
[data-baseweb="tab"]:hover { background: var(--sm-glass-2); }
[data-baseweb="tab"][aria-selected="true"] { background: #fff !important; }
[data-baseweb="tab"][aria-selected="true"] p { color: #0b0722 !important; font-weight: 700; }
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"] { display: none; }
[data-testid="stDataFrame"] { border: 1px solid var(--sm-line); border-radius: 18px; overflow: hidden;
  animation: smFadeUp .5s ease both; transition: box-shadow .25s, border-color .25s; }
[data-testid="stDataFrame"]:hover { border-color: rgba(167,139,250,.45); box-shadow: 0 16px 50px rgba(8,4,30,.55); }
[data-testid="stExpander"] { background: var(--sm-glass); border: 1px solid var(--sm-line) !important; border-radius: 16px; }
[data-testid="stToast"] { background: rgba(21,13,52,.92) !important; border: 1px solid rgba(167,139,250,.45);
  backdrop-filter: blur(14px); border-radius: 16px !important; }
[data-testid="stAlert"] { border-radius: 16px; }
iframe[title="streamlit_folium.st_folium"] { border-radius: 24px; border: 1px solid var(--sm-line);
  box-shadow: 0 24px 70px rgba(8,4,30,.65), 0 0 0 1px rgba(167,139,250,.15); animation: smFadeUp .6s ease both; }

/* ---------- GitHub save status ---------- */
.sm-gh { display:flex; gap:14px; align-items:flex-start; padding: 14px 0 16px; border-top: 1px solid var(--sm-line);
  border-bottom: 1px solid var(--sm-line); animation: smFadeUp .45s ease both; }
.sm-gh .dot { flex: 0 0 12px; height: 12px; border-radius: 50%; margin-top: 5px; }
.sm-gh.ok .dot { background:#34d399; box-shadow: 0 0 0 4px rgba(52,211,153,.18), 0 0 14px #34d399; }
.sm-gh.sync .dot { background:#fbbf24; animation: smTwinkle .6s ease-in-out infinite alternate; box-shadow: 0 0 14px #fbbf24; }
.sm-gh.err .dot { background:#f87171; box-shadow: 0 0 14px #f87171; }
.sm-gh.off .dot { background: transparent; border: 2px solid var(--sm-faint); }
.sm-gh b { color:#fff; font: 600 .98rem 'Sora', sans-serif; }
.sm-gh .d { color: var(--sm-dim); font-size: .82rem; margin-top: 2px; }
.sm-gh .links { display:flex; flex-wrap:wrap; gap: 8px; margin-top: 10px; }
.sm-gh .links a { font-size: .8rem; color: #fff !important; text-decoration: none; padding: 5px 12px; border-radius: 999px;
  border: 1px solid var(--sm-line); background: var(--sm-glass); transition: background .2s, transform .2s; }
.sm-gh .links a:hover { background: rgba(167,139,250,.25); transform: translateY(-2px); }
.sm-gh .links a:first-child { background: #fff; color: #0b0722 !important; border-color: #fff; }

/* ---------- auth page ---------- */
.sm-auth { position: relative; overflow: hidden; border-radius: 30px; padding: 46px 44px; min-height: 520px;
  background: linear-gradient(150deg, rgba(124,58,237,.42), rgba(12,8,40,.7) 60%);
  border: 1px solid var(--sm-line); box-shadow: 0 30px 80px rgba(8,4,30,.6); animation: smFadeUp .6s ease both; }
.sm-auth h1 { font: 800 3rem/1.04 'Sora', sans-serif; color: #fff; margin: 18px 0 12px; padding: 0; }
.sm-auth p { color: var(--sm-dim); max-width: 440px; }
.sm-auth .art { position: absolute; right: -20px; bottom: -10px; width: 88%; opacity: .9; pointer-events: none; }
.sm-feature { display:flex; gap:10px; align-items:center; color: var(--sm-ink); margin: 8px 0; font-size: .92rem; }
.sm-feature i { font-style: normal; width: 28px; height: 28px; border-radius: 9px; display:grid; place-items:center;
  background: var(--sm-glass-2); border: 1px solid var(--sm-line); }
</style>
"""

RANK_COLORS = ["#8b5cf6", "#ec4899", "#06b6d4"]  # violet, pink, cyan

LOGO = ('<span class="sm-logo"><svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.4" '
        'stroke-linecap="round"><path d="M5 17c4 0 4-10 8-10s4 10 8 10"/><circle cx="5" cy="17" r="1.6" fill="#fff"/>'
        '<circle cx="21" cy="17" r="1.6" fill="#fff"/></svg></span>')


def skyline_svg() -> str:
    """Original artwork: a night skyline with lit windows, a planet glow and an animated neon route
    connecting three pins (drawn with stroke-dashoffset)."""
    buildings = [(0, 120, 46), (50, 80, 38), (92, 140, 30), (126, 60, 44), (174, 110, 34), (212, 30, 52),
                 (268, 95, 36), (308, 50, 48), (360, 130, 30), (394, 70, 42), (440, 20, 56), (500, 100, 34),
                 (538, 65, 46), (588, 125, 32)]
    rects, windows = [], []
    for i, (x, top, w) in enumerate(buildings):
        rects.append(f'<rect x="{x}" y="{top}" width="{w}" height="{240 - top}" rx="3" fill="url(#bld)"/>')
        for wy in range(top + 10, 232, 14):
            for wx in range(x + 6, x + w - 6, 9):
                if (wx * 7 + wy * 3 + i) % 5 == 0:
                    windows.append(f'<rect x="{wx}" y="{wy}" width="4" height="5" rx="1" fill="#fde68a" opacity=".75"/>')
                elif (wx + wy + i) % 11 == 0:
                    windows.append(f'<rect x="{wx}" y="{wy}" width="4" height="5" rx="1" fill="#c4b5fd" opacity=".6"/>')
    route = "M 30 210 C 120 150, 170 200, 240 140 S 380 90, 430 120 S 560 60, 600 40"
    pins = [(30, 210, "#22d3ee"), (240, 140, "#f472b6"), (430, 120, "#a78bfa"), (600, 40, "#ffffff")]
    pin_svg = "".join(
        f'<circle cx="{x}" cy="{y}" r="4" fill="none" stroke="{c}" stroke-width="2">'
        f'<animate attributeName="r" from="4" to="18" dur="2.2s" begin="{i * .4}s" repeatCount="indefinite"/>'
        f'<animate attributeName="opacity" from="1" to="0" dur="2.2s" begin="{i * .4}s" repeatCount="indefinite"/></circle>'
        f'<circle cx="{x}" cy="{y}" r="5" fill="{c}"/>' for i, (x, y, c) in enumerate(pins))
    return f'''<svg viewBox="0 0 640 240" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMaxYMax meet">
  <defs>
    <linearGradient id="bld" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a1d63"/><stop offset="1" stop-color="#0d0826"/></linearGradient>
    <linearGradient id="rt" x1="0" x2="1"><stop offset="0" stop-color="#22d3ee"/><stop offset=".5" stop-color="#f472b6"/><stop offset="1" stop-color="#fff"/></linearGradient>
    <radialGradient id="planet" cx=".4" cy=".35" r=".7"><stop offset="0" stop-color="#e9d5ff"/><stop offset=".55" stop-color="#8b5cf6"/><stop offset="1" stop-color="#3b0764" stop-opacity="0"/></radialGradient>
    <filter id="glow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <circle cx="540" cy="46" r="40" fill="url(#planet)" opacity=".55"/>
  {"".join(rects)}{"".join(windows)}
  <path d="{route}" fill="none" stroke="url(#rt)" stroke-width="3" stroke-linecap="round" filter="url(#glow)"
        stroke-dasharray="900" stroke-dashoffset="900" style="animation: smDash 3s ease forwards .3s"/>
  {pin_svg}
</svg>'''


def esc(s) -> str:
    return html.escape(str(s))


def hero(title: str, subtitle: str, chips: list[str] | None = None, eyebrow: str = "Live prediction",
         accent: str | None = None) -> str:
    """accent: a word or phrase inside title rendered with the gradient."""
    t = esc(title)
    if accent and accent in title:
        t = t.replace(esc(accent), f"<span>{esc(accent)}</span>", 1)
    chip_html = "".join(f'<span class="sm-chip">{esc(c)}</span>' for c in chips or [])
    return (f'<div class="sm-hero"><div class="art">{skyline_svg()}</div><div class="txt">'
            f'<span class="sm-eyebrow">✦ {esc(eyebrow)}</span><h1>{t}</h1><p>{esc(subtitle)}</p>'
            f'{f"<div class=sm-chips>{chip_html}</div>" if chip_html else ""}</div></div>')


def tiles(items: list[tuple[str, str, str]]) -> str:
    """items: (label, value, sub). An open stat strip: big numbers, thin dividers, no boxes."""
    inner = "".join(f'<div class="sm-stat" style="animation-delay:{i * 80}ms"><div class="v">{esc(v)}</div>'
                    f'<div class="k">{esc(k)}</div><div class="s">{esc(s)}</div></div>'
                    for i, (k, v, s) in enumerate(items))
    return f'<div class="sm-stats">{inner}</div>'


def journey(stops: list[tuple[str, int]]) -> str:
    """Top places as stops on an animated glowing route; node size follows visit count."""
    if not stops:
        return ""
    n, w = len(stops), 1000
    top = max(c for _, c in stops)
    xs = [40 + i * (w - 80) / max(n - 1, 1) for i in range(n)]
    ys = [62 + (18 if i % 2 else -10) for i in range(n)]
    d = f"M {xs[0]:.0f} {ys[0]}" + "".join(
        f" C {(xs[i - 1] + xs[i]) / 2:.0f} {ys[i - 1]}, {(xs[i - 1] + xs[i]) / 2:.0f} {ys[i]}, {xs[i]:.0f} {ys[i]}"
        for i in range(1, n))
    colors = ["#ffffff", "#f472b6", "#a78bfa", "#22d3ee", "#818cf8", "#fbcfe8"]
    parts = []
    for i, ((name, c), x, y) in enumerate(zip(stops, xs, ys)):
        r = 5 + 6 * (c / top) ** .5
        col = colors[i % len(colors)]
        acr = re.search(r"\(([A-Z]{2,})\)", name)  # "BMS College of Engineering (BMSCE)" -> "BMSCE"
        short = name if len(name) <= 24 else acr.group(1) if acr else name[:22] + "…"
        anchor = "start" if i == 0 else "end" if i == n - 1 else "middle"
        parts.append(
            f'<g class="stop" style="animation: smFadeUp .5s ease both {0.4 + i * 0.25:.2f}s">'
            f'<title>{esc(name)}: {c} visits</title>'
            f'<circle cx="{x:.0f}" cy="{y}" r="{r + 6:.1f}" fill="{col}" opacity=".15">'
            f'<animate attributeName="r" values="{r + 2:.1f};{r + 12:.1f};{r + 2:.1f}" dur="3s" begin="{i * .3:.1f}s" repeatCount="indefinite"/></circle>'
            f'<circle class="n" cx="{x:.0f}" cy="{y}" r="{r:.1f}" fill="{col}" style="filter:drop-shadow(0 0 8px {col})"/>'
            f'<text x="{x:.0f}" y="{y + r + 24:.0f}" text-anchor="{anchor}">{esc(short)}</text>'
            f'<text class="c" x="{x:.0f}" y="{y + r + 42:.0f}" text-anchor="{anchor}">#{i + 1} · {c} visits</text></g>')
    return (f'<div class="sm-journey"><svg viewBox="0 0 {w} 150" preserveAspectRatio="none">'
            f'<defs><linearGradient id="jr" x1="0" x2="1"><stop offset="0" stop-color="#ffffff"/>'
            f'<stop offset=".45" stop-color="#f472b6"/><stop offset="1" stop-color="#22d3ee"/></linearGradient></defs>'
            f'<path d="{d}" fill="none" stroke="url(#jr)" stroke-width="2.5" stroke-linecap="round" opacity=".9" '
            f'style="filter:drop-shadow(0 0 6px #f472b6)" stroke-dasharray="2400" stroke-dashoffset="2400" '
            f'pathLength="2400"><animate attributeName="stroke-dashoffset" from="2400" to="0" dur="2.2s" fill="freeze"/></path>'
            f'{"".join(parts)}</svg></div>')


def section(title: str, desc: str = "", live: bool = False) -> str:
    return (f'<div class="sm-section"><div class="rule"></div><div class="t">{esc(title)}'
            f'{" <span class=sm-live>LIVE</span>" if live else ""}</div>'
            f'{f"<div class=d>{esc(desc)}</div>" if desc else ""}</div>')


def prediction_card(rank: int, p: dict) -> str:
    color = RANK_COLORS[rank - 1]
    extra = f" · gone here {p['visits_from_here']}× from this spot" if p.get("visits_from_here") else ""
    width = max(2.0, p["probability"] * 100)
    pct = p["probability"] * 100
    return (f'<div class="sm-pred" style="--c:{color};animation-delay:{(rank - 1) * 140}ms">'
            f'<div class="rank">0{rank}</div>'
            f'<div class="body"><div class="name">{esc(p["name"])}</div>'
            f'<div class="meta">{esc(p["area"])} · {esc(p["category"].replace("_", " "))} · '
            f'{p["distance_km"]} km away{esc(extra)}</div>'
            f'<div class="bar"><span style="width:{width:.1f}%;background:linear-gradient(90deg,{color},#fff)"></span></div></div>'
            f'<div class="pct">{pct:.1f}<small>%</small></div></div>')


def predictions(preds: list[dict]) -> str:
    return '<div class="sm-rank">' + "".join(prediction_card(i, p) for i, p in enumerate(preds, 1)) + "</div>"


def gh_card(state: str, title: str, text: str, links: list[tuple[str, str]]) -> str:
    """state: ok | sync | err | off. Links open GitHub in a new tab."""
    ls = "".join(f'<a href="{esc(u)}" target="_blank" rel="noopener">{esc(t)} ↗</a>' for t, u in links)
    return (f'<div class="sm-gh {state}"><span class="dot"></span><div><b>{esc(title)}</b>'
            f'<div class="d">{esc(text)}</div><div class="links">{ls}</div></div></div>')


def empty(icon: str, title: str, text: str) -> str:
    return f'<div class="sm-empty"><span class="icon">{icon}</span><b>{esc(title)}</b><br>{esc(text)}</div>'
