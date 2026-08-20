"""Presentation layer: design tokens, injected CSS and HTML renderers.

Reproduces the original Tailwind interface (slate/indigo base, amber treatment
for premium Home Stores) inside Streamlit. Colours are the literal Tailwind
values the React app used so the rebuild matches the original screen for screen.
"""

from __future__ import annotations

import html
import re

import streamlit as st

from .stores import Store

# --------------------------------------------------------------------------
# Category colour themes (ported from ProductModal.tsx and extended to cover
# the categories introduced by the new display sheet)
# --------------------------------------------------------------------------

_THEMES: dict[str, dict[str, str]] = {
    "emerald": {"border": "#a7f3d0", "head_bg": "#ecfdf5", "text": "#065f46", "pill_bg": "#d1fae5", "pill_text": "#047857"},
    "orange":  {"border": "#fed7aa", "head_bg": "#fff7ed", "text": "#9a3412", "pill_bg": "#ffedd5", "pill_text": "#c2410c"},
    "indigo":  {"border": "#c7d2fe", "head_bg": "#eef2ff", "text": "#3730a3", "pill_bg": "#e0e7ff", "pill_text": "#4338ca"},
    "purple":  {"border": "#e9d5ff", "head_bg": "#faf5ff", "text": "#6b21a8", "pill_bg": "#f3e8ff", "pill_text": "#7e22ce"},
    "amber":   {"border": "#fde68a", "head_bg": "#fffbeb", "text": "#92400e", "pill_bg": "#fef3c7", "pill_text": "#b45309"},
    "blue":    {"border": "#bfdbfe", "head_bg": "#eff6ff", "text": "#1e40af", "pill_bg": "#dbeafe", "pill_text": "#1d4ed8"},
    "rose":    {"border": "#fecdd3", "head_bg": "#fff1f2", "text": "#9f1239", "pill_bg": "#ffe4e6", "pill_text": "#be123c"},
    "teal":    {"border": "#99f6e4", "head_bg": "#f0fdfa", "text": "#115e59", "pill_bg": "#ccfbf1", "pill_text": "#0f766e"},
    "cyan":    {"border": "#a5f3fc", "head_bg": "#ecfeff", "text": "#155e75", "pill_bg": "#cffafe", "pill_text": "#0e7490"},
    "slate":   {"border": "#e2e8f0", "head_bg": "#f8fafc", "text": "#475569", "pill_bg": "#f1f5f9", "pill_text": "#475569"},
}

_CATEGORY_THEME: dict[str, str] = {
    "Mattress": "emerald",
    "Bed": "orange",
    "Elite Recliner Sofa": "indigo",
    "Luxe Recliner Sofa": "purple",
    "Chair": "amber",
    "Desk": "slate",
    "Luxe Massager": "blue",
    "Pillow": "rose",
    "Cushion": "teal",
    "Comforter": "cyan",
    "Fitted Sheet": "cyan",
    "Protector": "slate",
}

# Order categories the way the original modal did: sleep surfaces first.
_CATEGORY_ORDER = [
    "Mattress", "Bed", "Elite Recliner Sofa", "Luxe Recliner Sofa",
    "Chair", "Desk", "Luxe Massager", "Pillow", "Cushion",
    "Comforter", "Fitted Sheet", "Protector",
]


def theme_for(category: str) -> dict[str, str]:
    return _THEMES[_CATEGORY_THEME.get(category, "slate")]


def sort_categories(categories) -> list[str]:
    known = [c for c in _CATEGORY_ORDER if c in categories]
    extra = sorted(c for c in categories if c not in _CATEGORY_ORDER)
    return known + extra


# Display-only spelling corrections applied to names coming from the sheets.
# The underlying values are never rewritten: lookups, joins and the product
# catalog all keep the sheet's exact text, so a rename in the sheet still
# flows through untouched.
_SPELLING = (
    # "Ai Mattress Split Sheet" -> "AI ...". \b stops it touching Airia,
    # AeroPlus, Chair or any other word that merely contains these letters.
    (re.compile(r"\bAi\b", re.IGNORECASE), "AI"),
)


def pretty(text) -> str:
    """Human-facing form of a sheet-supplied name."""
    out = str(text or "")
    for pattern, replacement in _SPELLING:
        out = pattern.sub(replacement, out)
    return out


def esc(value) -> str:
    """HTML-escape a value for interpolation into markup."""
    return html.escape(str(value or ""))


def esc_pretty(value) -> str:
    """Apply display spelling, then escape. Use for any sheet-derived name."""
    return html.escape(pretty(value))


def flatten(markup: str) -> str:
    """Collapse HTML to a single line before handing it to st.markdown.

    Streamlit renders Markdown first, so any line indented by four or more
    spaces becomes a code block instead of markup. Stripping the indentation
    and joining with single spaces keeps the HTML intact -- whitespace between
    tags is insignificant in HTML -- while defeating that rule.
    """
    return " ".join(line.strip() for line in markup.strip().splitlines() if line.strip())


def md(markup: str) -> None:
    """Render raw HTML safely past Streamlit's Markdown pre-processing."""
    st.markdown(flatten(markup), unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Global stylesheet
# --------------------------------------------------------------------------

CSS = """
<style>
  /* ---- shell ---- */
  #MainMenu, footer, header[data-testid="stHeader"] {visibility: hidden; height: 0;}
  .stApp {background: #f8fafc;}
  .block-container {padding: 0 1rem 3rem 1rem !important; max-width: 60rem !important;}
  html, body, [class*="css"] {
    font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    color: #1e293b;
  }
  .tsc-wide .block-container {max-width: 80rem !important;}

  /* ---- top bar ---- */
  .tsc-header {
    background: #fff; border-bottom: 1px solid #e2e8f0;
    display: flex; align-items: center; justify-content: space-between;
    padding: 0 1.25rem; height: 4rem; margin: 0 -1rem 0 -1rem;
  }
  .tsc-header .left {display: flex; align-items: center; gap: .75rem;}
  .tsc-logo {
    width: 2.5rem; height: 2rem; background: #4f46e5; border-radius: .125rem;
    display: flex; align-items: center; justify-content: center;
    color: #fff; font-weight: 700; font-size: .75rem; letter-spacing: .02em;
  }
  .tsc-header h1 {font-size: 1.25rem; font-weight: 600; color: #1e293b; margin: 0; letter-spacing: -.01em;}
  .tsc-header .right {display: flex; align-items: center; gap: 1rem;}
  .tsc-tag {font-size: .7rem; font-weight: 500; color: #94a3b8; text-transform: uppercase; letter-spacing: .15em;}
  .tsc-divider {height: 1rem; width: 1px; background: #e2e8f0;}
  .tsc-live {display: flex; align-items: center; gap: .5rem; font-size: .82rem; color: #475569;}
  .tsc-dot {width: .5rem; height: .5rem; border-radius: 9999px; background: #22c55e; animation: tscpulse 2s infinite;}
  .tsc-dot.warn {background: #f59e0b;}
  @keyframes tscpulse {0%,100%{opacity:1} 50%{opacity:.4}}

  /* ---- section headings ---- */
  .tsc-hero {text-align: center; margin: 2.25rem 0 1.75rem;}
  .tsc-hero h2 {font-size: 1.85rem; font-weight: 700; letter-spacing: -.02em; color: #1e293b; margin: 0 0 .4rem;}
  .tsc-hero p {color: #64748b; font-size: 1rem; margin: 0;}
  .tsc-sec {
    font-size: .8rem; text-transform: uppercase; letter-spacing: .08em;
    font-weight: 700; color: #64748b; margin: 0 0 .75rem .25rem;
  }

  /* ---- store card ---- */
  .tsc-card {
    background: #fff; border: 1px solid #e2e8f0; border-radius: .75rem;
    padding: 1.25rem; box-shadow: 0 1px 2px rgba(0,0,0,.05);
    position: relative; overflow: hidden; height: 100%;
    transition: box-shadow .2s, transform .2s;
  }
  .tsc-card:hover {box-shadow: 0 12px 20px -3px rgba(0,0,0,.08); transform: translateY(-2px);}
  .tsc-card.nearest {background: rgba(238,242,255,.35); border-left: 4px solid #4f46e5;}
  .tsc-card.home {
    background: linear-gradient(to bottom right, rgba(255,251,235,.5), #fff 55%, rgba(255,251,235,.25));
    border: 1px solid rgba(253,230,138,.9);
  }
  .tsc-card.home.nearest {border-left: 4px solid #f59e0b;}
  .tsc-card .glow {
    position: absolute; top: 0; right: 0; width: 6rem; height: 6rem;
    background: radial-gradient(circle at top right, rgba(251,191,36,.14), transparent 70%);
    margin: -2rem -2rem 0 0; border-radius: 9999px; pointer-events: none;
  }
  .tsc-card-top {display: flex; justify-content: space-between; align-items: flex-start; gap: .5rem;}
  .tsc-badge-premium {
    display: inline-flex; align-items: center; gap: .25rem; width: fit-content;
    font-size: .58rem; font-weight: 800; text-transform: uppercase; letter-spacing: .12em;
    color: #b45309; background: rgba(254,243,199,.85); border: 1px solid rgba(253,230,138,.5);
    padding: .1rem .45rem; border-radius: .25rem; margin-bottom: .35rem;
  }
  .tsc-card h3 {font-size: .95rem; font-weight: 700; color: #1e293b; margin: 0; line-height: 1.35;}
  .tsc-card.home h3 {color: #451a03; font-weight: 800; letter-spacing: -.01em;}
  .tsc-pills {display: flex; align-items: center; gap: .4rem; flex-shrink: 0;}
  .tsc-pill-nearest {
    background: #4f46e5; color: #fff; font-size: .62rem; font-weight: 700;
    padding: .12rem .45rem; border-radius: .25rem;
  }
  .tsc-card.home .tsc-pill-nearest {background: linear-gradient(to right, #f59e0b, #d97706);}
  .tsc-pill-dist {
    font-size: .62rem; font-weight: 700; padding: .12rem .45rem; border-radius: .25rem;
    background: #f1f5f9; color: #64748b; white-space: nowrap;
  }
  .tsc-card.nearest .tsc-pill-dist {background: #e0e7ff; color: #4338ca;}
  .tsc-card.home .tsc-pill-dist {
    background: rgba(245,158,11,.1); color: #92400e; border: 1px solid rgba(245,158,11,.25);
  }
  .tsc-addr {font-size: .77rem; color: #64748b; margin: .4rem 0 0; line-height: 1.6;}
  .tsc-grid {
    display: grid; grid-template-columns: repeat(3, minmax(0,1fr));
    gap: .9rem .5rem; border-top: 1px solid #f1f5f9; margin-top: 1rem; padding-top: .75rem;
  }
  .tsc-card.home .tsc-grid, .tsc-card.home .tsc-foot {border-top-color: rgba(254,243,199,.7);}
  .tsc-grid .k {
    font-size: .6rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: .06em; color: #94a3b8; margin: 0 0 .1rem;
  }
  .tsc-card.home .tsc-grid .k {color: rgba(180,83,9,.75);}
  .tsc-grid .v {
    font-size: .76rem; font-weight: 500; color: #334155; margin: 0;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .tsc-card.home .tsc-grid .v {color: #451a03; font-weight: 600;}
  .tsc-grid .wide {grid-column: span 2 / span 2;}
  .tsc-foot {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: .5rem; border-top: 1px solid #f1f5f9; margin-top: 1rem; padding-top: .75rem;
  }
  .tsc-foot .active {font-size: .62rem; color: #16a34a; font-weight: 500; text-transform: uppercase; letter-spacing: .06em;}
  .tsc-card.home .tsc-foot .active {
    color: #d97706; font-weight: 800; letter-spacing: .12em;
    background: rgba(254,243,199,.45); padding: .1rem .4rem; border-radius: .25rem;
  }
  .tsc-foot .pin {font-size: .68rem; color: #94a3b8; white-space: nowrap;}
  .tsc-card.home .tsc-foot .pin {color: rgba(146,64,14,.8); font-weight: 500;}

  /* ---- product modal ---- */
  .tsc-modal-head {
    display: flex; align-items: center; gap: .75rem; flex-wrap: wrap; margin-bottom: 1rem;
  }
  .tsc-chip {
    background: #4f46e5; color: #fff; font-size: .62rem; font-weight: 700;
    padding: .2rem .5rem; border-radius: .25rem; text-transform: uppercase; letter-spacing: .04em;
  }
  .tsc-chip.home {background: linear-gradient(to right, #f59e0b, #d97706); font-weight: 800; letter-spacing: .1em;}
  .tsc-psection {border: 1px solid; border-radius: .75rem; overflow: hidden; margin-bottom: 1rem; background: #fff;}
  .tsc-psection .head {
    padding: .7rem .9rem; border-bottom: 1px solid;
    display: flex; justify-content: space-between; align-items: center;
  }
  .tsc-psection .head .t {font-size: .72rem; font-weight: 700; text-transform: uppercase; letter-spacing: -.01em;}
  .tsc-psection .head .n {font-size: .6rem; padding: .1rem .35rem; border-radius: .25rem; font-weight: 700;}
  .tsc-psection .body {padding: .75rem; display: flex; flex-direction: column; gap: .5rem;}
  .tsc-prow {
    display: flex; justify-content: space-between; align-items: center; gap: .5rem;
    padding: .55rem .7rem; border-radius: .5rem; border: 1px solid;
  }
  .tsc-prow .pn {font-size: .78rem; font-weight: 700; color: #0f172a; line-height: 1.35;}
  .tsc-prow .pu {
    font-size: .6rem; font-weight: 700; padding: .12rem .45rem; border-radius: .375rem;
    text-transform: uppercase; letter-spacing: .04em; white-space: nowrap; border: 1px solid transparent;
  }

  /* ---- misc panels ---- */
  .tsc-note {border-radius: .75rem; padding: 1.25rem; margin-top: 1.5rem;}
  .tsc-note h4 {font-size: .68rem; font-weight: 700; text-transform: uppercase; margin: 0 0 .4rem;}
  .tsc-note p {font-size: .7rem; line-height: 1.65; margin: 0;}
  .tsc-note.blue {background: #eff6ff; border: 1px solid #dbeafe;}
  .tsc-note.blue h4 {color: #1e40af;} .tsc-note.blue p {color: #1d4ed8;}
  .tsc-note.amber {background: #fffbeb; border: 1px solid #fef3c7;}
  .tsc-note.amber h4 {color: #92400e;} .tsc-note.amber p {color: #b45309;}
  .tsc-empty {
    text-align: center; padding: 3.5rem 1rem; background: #fff;
    border: 1px dashed #cbd5e1; border-radius: .75rem;
  }
  .tsc-empty h3 {font-size: 1.05rem; font-weight: 500; color: #334155; margin: 0 0 .25rem;}
  .tsc-empty p {color: #64748b; margin: 0; font-size: .88rem;}
  .tsc-divider-block {border-top: 1px solid #e2e8f0; margin-top: 1.5rem; padding-top: 2rem;}
  .tsc-kicker {
    display: inline-block; padding: .2rem .6rem; background: #f1f5f9; border-radius: 9999px;
    font-size: .6rem; font-weight: 700; color: #64748b; text-transform: uppercase;
    letter-spacing: .12em; margin-bottom: .5rem;
  }

  /* ---- result banners ---- */
  .tsc-result {border-radius: .75rem; padding: 1.35rem; display: flex; align-items: center; gap: 1rem;}
  .tsc-result.ok {background: #f0fdf4; border: 1px solid #dcfce7;}
  .tsc-result.no {background: #fff1f2; border: 1px solid #ffe4e6;}
  .tsc-result .ic {font-size: 1.5rem; line-height: 1;}
  .tsc-result h3 {margin: 0; font-size: .95rem; font-weight: 700;}
  .tsc-result p {margin: .15rem 0 0; font-size: .82rem; font-weight: 500;}
  .tsc-result.ok h3 {color: #14532d;} .tsc-result.ok p {color: #15803d;}
  .tsc-result.no h3 {color: #881337;} .tsc-result.no p {color: #be123c;}

  /* ---- stat tiles (calculators) ---- */
  .tsc-stats {display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 1rem;}
  .tsc-stat {
    background: #fff; border: 1px solid #e2e8f0; border-radius: .75rem;
    padding: 1.15rem; text-align: center;
  }
  .tsc-stat .k {
    font-size: .6rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: .12em; color: #94a3b8; margin: 0 0 .35rem;
  }
  .tsc-stat .v {font-size: 1.5rem; font-weight: 800; color: #4f46e5; margin: 0; letter-spacing: -.02em;}
  .tsc-stat.accent .v {color: #059669;}
  .tsc-stat .s {font-size: .65rem; color: #94a3b8; margin: .2rem 0 0;}

  /* ---- footer ---- */
  .tsc-footer {
    background: #1e293b; color: #94a3b8; height: 3rem; display: flex;
    align-items: center; justify-content: space-between; padding: 0 1.25rem;
    font-size: .6rem; text-transform: uppercase; letter-spacing: .2em;
    margin: 2.5rem -1rem 0 -1rem;
  }
  .tsc-footer .grp {display: flex; gap: 1.5rem; align-items: center;}
  .tsc-footer .ok {display: flex; align-items: center; gap: .4rem;}
  .tsc-footer .ok .d {width: .375rem; height: .375rem; border-radius: 9999px; background: #4ade80;}
  .tsc-footer .ok .d.warn {background: #fbbf24;}

  /* ---- theme hardening -------------------------------------------------
     The app is deliberately light-only. Streamlit resolves its own theme from
     config.toml / the viewer's OS preference, so every widget surface is
     pinned here as well: if config.toml is missing or a dark base is chosen,
     the interface must not end up as dark widgets on a light page.        */
  :root, .stApp {color-scheme: light;}
  html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    background: #f8fafc !important; color: #1e293b;
  }
  [data-testid="stHeader"] {background: transparent;}

  /* ---- tabs (data-testid="stTab" since 1.59; data-baseweb before that) ---- */
  div:has(> [data-testid="stTab"]),
  .stTabs [data-baseweb="tab-list"] {
    background: #fff; border-bottom: 1px solid #e2e8f0;
    margin: 0 -1rem; padding: 0 1rem;
  }
  /* Wrap rather than scroll, so every tab stays reachable at any width.
     The tab strip is an unlabelled div, so it is matched by :has() on its
     children. Do NOT substitute a positional selector such as
     `[data-testid="stTabs"] > div > div` -- that also matches containers
     inside the tab panel and forces flex layout onto page content. */
  div:has(> [data-testid="stTab"]),
  .stTabs [data-baseweb="tab-list"] {
    display: flex !important; flex-wrap: wrap !important;
    overflow-x: visible !important; gap: 0 !important;
  }
  [data-testid="stTab"], .stTabs [data-baseweb="tab"] {
    height: auto !important; padding: .9rem .85rem !important;
    background: transparent !important; border-radius: 0 !important;
    border-bottom: 2px solid transparent !important;
    font-size: .68rem !important; font-weight: 700 !important;
    text-transform: uppercase !important; letter-spacing: .11em !important;
    color: #94a3b8 !important; white-space: nowrap;
  }
  [data-testid="stTab"] p, .stTabs [data-baseweb="tab"] p {
    font-size: .68rem !important; font-weight: 700 !important;
    text-transform: uppercase !important; letter-spacing: .11em !important;
    color: inherit !important; margin: 0 !important;
  }
  [data-testid="stTab"]:hover, .stTabs [data-baseweb="tab"]:hover {color: #475569 !important;}
  [data-testid="stTab"][aria-selected="true"],
  .stTabs [aria-selected="true"] {
    color: #4f46e5 !important; border-bottom-color: #4f46e5 !important;
  }
  [data-baseweb="tab-highlight"], [data-baseweb="tab-border"] {display: none !important;}

  /* ---- text inputs / selects ----
     The tinted surface lives on the *RootElement / *Container wrapper, not on
     the <input>, so under a dark base only the wrapper turns dark. Pin both. */
  [data-testid="stTextInputRootElement"],
  [data-testid="stNumberInputContainer"],
  [data-testid="stTextInputField"],
  [data-testid="stNumberInputField"],
  div[data-testid="stTextInput"] input,
  div[data-testid="stNumberInput"] input,
  div[data-testid="stSelectbox"] > div > div,
  div[data-baseweb="input"], div[data-baseweb="select"] > div,
  div[data-baseweb="base-input"] {
    background: #fff !important; color: #1e293b !important;
    border-radius: .5rem !important; border-color: #cbd5e1 !important;
    font-size: .88rem !important;
  }
  div[data-testid="stTextInput"] input::placeholder {color: #94a3b8 !important; opacity: 1;}
  div[data-testid="stTextInput"] input:focus {
    border-color: #4f46e5 !important; box-shadow: 0 0 0 2px rgba(79,70,229,.18) !important;
  }
  [data-baseweb="popover"] li, [data-baseweb="menu"] li {
    background: #fff !important; color: #1e293b !important;
  }

  /* ---- radio (search-method toggle) ---- */
  [data-testid="stRadioGroup"] {gap: .5rem !important;}
  [data-testid="stRadioOption"] {color: #475569 !important; font-size: .82rem !important;}
  [data-testid="stRadioOption"] p {
    color: #475569 !important; font-size: .82rem !important;
    font-weight: 600 !important; margin: 0 !important;
  }
  [data-testid="stRadioOption"][data-selected="true"] p {color: #4f46e5 !important;}
  [data-testid="stWidgetLabel"] p {color: #64748b !important; font-size: .78rem !important;}

  /* ---- buttons (kind is primaryFormSubmit / secondary since 1.59) ---- */
  .stButton > button, .stFormSubmitButton > button,
  button[data-testid="stBaseButton-secondary"] {
    border-radius: .5rem !important; font-size: .82rem !important;
    font-weight: 600 !important; border: 1px solid #cbd5e1 !important;
    background: #fff !important; color: #475569 !important; transition: all .15s;
  }
  .stButton > button:hover, button[data-testid="stBaseButton-secondary"]:hover {
    border-color: #4f46e5 !important; color: #4f46e5 !important; background: #fff !important;
  }
  button[kind="primary"], button[kind="primaryFormSubmit"],
  button[data-testid="stBaseButton-primary"],
  button[data-testid="stBaseButton-primaryFormSubmit"] {
    background: #4f46e5 !important; border: 1px solid #4f46e5 !important;
    color: #fff !important;
  }
  button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover,
  button[data-testid="stBaseButton-primary"]:hover,
  button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
    background: #4338ca !important; border-color: #4338ca !important; color: #fff !important;
  }
  .stForm, [data-testid="stForm"] {border: none !important; padding: 0 !important;}

  /* ---- alerts: explicit contrast, never theme-inherited ---- */
  [data-testid="stAlert"], [data-testid="stNotification"], .stAlert {
    border-radius: .75rem !important; border: 1px solid #fde68a !important;
    background: #fffbeb !important;
  }
  [data-testid="stAlert"] *, [data-testid="stNotification"] *, .stAlert * {
    color: #92400e !important;
  }
  [data-testid="stAlert"] code {background: rgba(146,64,14,.1) !important;}

  /* ---- misc ---- */
  [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
    color: #94a3b8 !important; font-size: .75rem !important;
  }
  [data-testid="stMetricValue"] {font-size: 1.4rem; font-weight: 800; color: #4f46e5;}
  [data-testid="stExpander"] {background: #fff; border-radius: .75rem;}
  [data-testid="stSpinner"] * {color: #4f46e5 !important;}
  hr {margin: 1.25rem 0; border-color: #e2e8f0;}
</style>
"""


def inject_css() -> None:
    md(CSS)


# --------------------------------------------------------------------------
# Chrome
# --------------------------------------------------------------------------

def header(live: bool, sheet_updated: str = "") -> None:
    dot = "tsc-dot" if live else "tsc-dot warn"
    label = "Live Hub Sync Active" if live else "Offline Snapshot"
    stamp = f" &middot; sheet {esc(sheet_updated)}" if sheet_updated else ""
    md(f"""
        <div class="tsc-header">
          <div class="left">
            <div class="tsc-logo">TSC</div>
            <h1>Store Locator &amp; Display Products Master</h1>
          </div>
          <div class="right">
            <span class="tsc-tag">Master Record{stamp}</span>
            <div class="tsc-divider"></div>
            <div class="tsc-live"><span class="{dot}"></span>{label}</div>
          </div>
        </div>
        """)


def footer(status: dict) -> None:
    live = status.get("live")
    count = status.get("count", 0)
    updated = esc(status.get("sheet_updated", "")) or "unknown"
    warn = "" if live else " warn"
    source = "Live sheet + API" if live else "Baked snapshot"
    md(f"""
        <div class="tsc-footer">
          <div>Display sheet: {updated}</div>
          <div class="grp">
            <span class="ok"><span class="d{warn}"></span>{count} active stores</span>
            <span>{source}</span>
          </div>
        </div>
        """)


def hero(title: str, subtitle: str) -> None:
    md(f'<div class="tsc-hero"><h2>{esc(title)}</h2><p>{esc(subtitle)}</p></div>')


def section_label(text: str) -> None:
    md(f'<p class="tsc-sec">{esc(text)}</p>')


def note(kind: str, title: str, body: str) -> None:
    md(f'<div class="tsc-note {kind}"><h4>{esc(title)}</h4><p>{body}</p></div>')


def empty_state(title: str, body: str, icon: str = "📍") -> None:
    md(f'<div class="tsc-empty"><div style="font-size:2rem;opacity:.35">{icon}</div>'
        f"<h3>{esc(title)}</h3><p>{esc(body)}</p></div>")


# --------------------------------------------------------------------------
# Store card
# --------------------------------------------------------------------------

def _distance_label(store: Store) -> str:
    # A store in the searched pincode is labelled EXACT even when the measured
    # distance is non-zero: several stores can share one postal area, and the
    # origin is their centroid rather than any one of them.
    if getattr(store, "exact_pincode", False):
        return "EXACT"
    if store.distance is None:
        return "N/A"
    if store.distance < 0.05:
        return "EXACT"
    return f"{store.distance:.1f} KM"


def store_card_html(store: Store, is_nearest: bool = False) -> str:
    classes = "tsc-card"
    if is_nearest:
        classes += " nearest"
    if store.is_home_store:
        classes += " home"

    premium = (
        '<div class="tsc-badge-premium">&#128081; Premium Home Experience</div>'
        if store.is_home_store else ""
    )
    glow = '<div class="glow"></div>' if store.is_home_store else ""
    nearest_pill = '<span class="tsc-pill-nearest">NEAREST</span>' if is_nearest else ""
    active_label = "&#9670; Active Premium" if store.is_home_store else "Active"

    return f"""
    <div class="{classes}">
      {glow}
      <div class="tsc-card-top">
        <div style="max-width:70%">
          {premium}
          <h3>{esc_pretty(store.display_name)}</h3>
        </div>
        <div class="tsc-pills">
          {nearest_pill}
          <span class="tsc-pill-dist">{esc(_distance_label(store))}</span>
        </div>
      </div>
      <p class="tsc-addr">{esc(store.address)}</p>
      <div class="tsc-grid">
        <div><p class="k">City</p><p class="v">{esc(store.city) or 'N/A'}</p></div>
        <div><p class="k">Contact</p><p class="v">{esc(store.phone) or 'N/A'}</p></div>
        <div><p class="k">Floor</p><p class="v">{esc(store.floor) or 'N/A'}</p></div>
        <div><p class="k">Zone</p><p class="v">{esc(store.zone) or 'N/A'}</p></div>
        <div class="wide"><p class="k">Email</p><p class="v">{esc(store.email) or 'N/A'}</p></div>
      </div>
      <div class="tsc-foot">
        <div style="display:flex;align-items:center;gap:.75rem">
          <span class="active">{active_label}</span>
          <span class="pin">Pincode: {esc(store.pincode)}</span>
        </div>
      </div>
    </div>
    """


def render_store_card(store: Store, is_nearest: bool = False, key: str = "") -> None:
    """Render a card plus its real Streamlit button for the products modal."""
    md(store_card_html(store, is_nearest))
    label = "Explore Display Units" if store.is_home_store else "Display Products"
    count = len(store.available_products())
    if st.button(f"{label}  ({count})", key=f"prod_{key or store.store_id}",
                 use_container_width=True):
        show_products(store)


# --------------------------------------------------------------------------
# Product modal
# --------------------------------------------------------------------------

def product_sections_html(store: Store) -> str:
    grouped = store.products_by_category()
    if not grouped:
        return (
            '<div class="tsc-empty"><h3>No products on display</h3>'
            "<p>This store has no display units recorded in the current sheet.</p></div>"
        )

    blocks: list[str] = []
    for category in sort_categories(grouped.keys()):
        items = grouped[category]
        t = theme_for(category)
        rows = "".join(
            f"""<div class="tsc-prow" style="background:{t['head_bg']};border-color:{t['border']}">
                  <span class="pn">{esc_pretty(name)}</span>
                  <span class="pu" style="background:{t['pill_bg']};color:{t['pill_text']};border-color:{t['border']}">
                    {units} unit{'s' if units != 1 else ''}</span>
                </div>"""
            for name, units in items
        )
        blocks.append(
            f"""<div class="tsc-psection" style="border-color:{t['border']}">
                  <div class="head" style="background:{t['head_bg']};border-bottom-color:{t['border']}">
                    <span class="t" style="color:{t['text']}">{esc_pretty(category)}</span>
                    <span class="n" style="background:{t['pill_bg']};color:{t['pill_text']}">{len(items)} item{'s' if len(items) != 1 else ''}</span>
                  </div>
                  <div class="body">{rows}</div>
                </div>"""
        )
    return "".join(blocks)


@st.dialog("Display Products", width="large")
def show_products(store: Store) -> None:
    chip_class = "tsc-chip home" if store.is_home_store else "tsc-chip"
    chip_text = "Premium Experience Display" if store.is_home_store else "Display Products"
    total = len(store.available_products())
    units = sum(store.available_products().values())

    md(f"""
        <div class="tsc-modal-head">
          <span class="{chip_class}">{chip_text}</span>
          <strong style="font-size:1rem;color:#1e293b">{esc_pretty(store.display_name)}</strong>
        </div>
        <p style="font-size:.75rem;color:#64748b;margin:-.5rem 0 1rem">
          {total} products on display &middot; {units} total units &middot;
          {esc(store.city)} &middot; Pincode {esc(store.pincode)}
        </p>
        """)

    grouped = store.products_by_category()
    ordered = sort_categories(grouped.keys())
    columns = st.columns(2)
    for i, category in enumerate(ordered):
        items = grouped[category]
        t = theme_for(category)
        rows = "".join(
            f"""<div class="tsc-prow" style="background:{t['head_bg']};border-color:{t['border']}">
                  <span class="pn">{esc_pretty(name)}</span>
                  <span class="pu" style="background:{t['pill_bg']};color:{t['pill_text']};border-color:{t['border']}">
                    {units_n} unit{'s' if units_n != 1 else ''}</span>
                </div>"""
            for name, units_n in items
        )
        with columns[i % 2]:
            md(f"""<div class="tsc-psection" style="border-color:{t['border']}">
                      <div class="head" style="background:{t['head_bg']};border-bottom-color:{t['border']}">
                        <span class="t" style="color:{t['text']}">{esc_pretty(category)}</span>
                        <span class="n" style="background:{t['pill_bg']};color:{t['pill_text']}">{len(items)} item{'s' if len(items) != 1 else ''}</span>
                      </div>
                      <div class="body">{rows}</div>
                    </div>""")
