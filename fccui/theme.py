"""Look and feel: a dark, glowing heads-up-display style.

All styling lives here so app.py stays about behaviour. Colours are CSS
variables at the top of CSS, so the palette is easy to change.
"""
from __future__ import annotations

import matplotlib as mpl
from nicegui import ui

CYAN = "#3ee8ff"
AMBER = "#ffb547"
RED = "#ff4d6d"
GREEN = "#38f9a5"
BG = "#05080f"
PANEL = "#0b1220"
TEXT = "#cfe9f5"
MUTED = "#6b8aa3"

CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700&family=Rajdhani:wght@400;500;600&family=JetBrains+Mono&display=swap');
:root {{
  --cyan: {CYAN}; --amber: {AMBER}; --red: {RED}; --green: {GREEN};
  --bg: {BG}; --panel: {PANEL}; --text: {TEXT}; --muted: {MUTED};
}}
body, .q-page, .nicegui-content {{
  background: var(--bg) !important; color: var(--text);
  font-family: 'Rajdhani', 'Segoe UI', sans-serif; font-size: 15px; letter-spacing: .02em;
}}
/* faint grid + radial glow behind everything */
body::before {{
  content: ''; position: fixed; inset: 0; z-index: -1; pointer-events: none;
  background:
    radial-gradient(ellipse at 70% -10%, rgba(62,232,255,.12), transparent 55%),
    radial-gradient(ellipse at 0% 110%, rgba(62,232,255,.07), transparent 50%),
    linear-gradient(rgba(62,232,255,.02) 1px, transparent 1px) 0 0/48px 48px,
    linear-gradient(90deg, rgba(62,232,255,.02) 1px, transparent 1px) 0 0/40px 40px;
}}
.hud-title {{ font-family: 'Orbitron', sans-serif; letter-spacing: .18em; text-transform: uppercase; }}
.hud-label {{ font-family: 'Orbitron', sans-serif; font-size: 11px; letter-spacing: .22em;
             text-transform: uppercase; color: var(--cyan); opacity: .85; }}
.mono {{ font-family: 'JetBrains Mono', monospace; }}
.hud-header {{
  background: linear-gradient(180deg, rgba(11,18,32,.95), rgba(11,18,32,.75)) !important;
  border-bottom: 1px solid rgba(62,232,255,.25); backdrop-filter: blur(8px);
  box-shadow: 0 0 24px rgba(62,232,255,.08);
}}
.hud-drawer {{ background: rgba(8,13,24,.92) !important; border-right: 1px solid rgba(62,232,255,.15) !important; }}
.hud-card {{
  position: relative; background: linear-gradient(160deg, rgba(16,28,48,.78), rgba(8,13,24,.78)) !important;
  border: 1px solid rgba(62,232,255,.22); border-radius: 14px !important; color: var(--text);
  box-shadow: 0 0 0 1px rgba(62,232,255,.04) inset, 0 8px 30px rgba(0,0,0,.45);
  backdrop-filter: blur(6px); padding: 18px 20px !important;
}}
/* corner brackets */
.hud-card::before, .hud-card::after {{
  content: ''; position: absolute; width: 14px; height: 14px; border: 2px solid var(--cyan); opacity: .7;
}}
.hud-card::before {{ top: -1px; left: -1px; border-right: none; border-bottom: none; border-top-left-radius: 14px; }}
.hud-card::after  {{ bottom: -1px; right: -1px; border-left: none; border-top: none; border-bottom-right-radius: 14px; }}
.hud-explain {{ background: rgba(62,232,255,.05) !important; border: 1px solid rgba(62,232,255,.15); border-radius: 10px; }}
.hud-explain .q-item {{ color: var(--cyan); font-family: 'Orbitron'; font-size: 12px; letter-spacing: .12em; }}
.hud-explain .nicegui-markdown {{ color: var(--text); }}
.nicegui-markdown code, .q-markdown code {{ background: rgba(62,232,255,.1); color: var(--cyan); padding: 1px 5px; border-radius: 4px; }}
.q-btn {{ letter-spacing: .12em; font-family: 'Orbitron'; font-size: 11px; border-radius: 8px; }}
.hud-btn {{ box-shadow: 0 0 14px rgba(62,232,255,.35); }}
.hud-btn:hover {{ box-shadow: 0 0 26px rgba(62,232,255,.65); }}
.q-tab {{ justify-content: flex-start; border-radius: 10px; margin: 2px 10px; padding: 0 14px; min-height: 44px; color: var(--muted); }}
.q-tab .q-tab__content {{ justify-content: flex-start; gap: 12px; }}
.q-tab:hover {{ color: var(--text); background: rgba(62,232,255,.04); }}
.q-tab--active {{ color: var(--cyan) !important; background: rgba(62,232,255,.08); box-shadow: inset 3px 0 0 var(--cyan); }}
.q-tab__label {{ font-family: 'Orbitron'; font-size: 11px; letter-spacing: .16em; text-transform: none; }}
.q-tab-panels, .q-tab-panel {{ background: transparent !important; }}
.hud-log {{ background: rgba(0,0,0,.55) !important; border: 1px solid rgba(62,232,255,.18); border-radius: 10px;
           color: #9feaff; font-family: 'JetBrains Mono', monospace; font-size: 12px; }}
.hud-term {{ border: 1px solid rgba(62,232,255,.25); border-radius: 12px; padding: 8px; background: #02050a;
            box-shadow: 0 0 30px rgba(62,232,255,.08); }}
.q-table {{ background: transparent !important; color: var(--text) !important; }}
.q-table th {{ font-family: 'Orbitron'; font-size: 11px; letter-spacing: .16em; color: var(--cyan) !important; }}
.q-table tbody tr:hover {{ background: rgba(62,232,255,.06) !important; }}
.q-linear-progress {{ color: var(--cyan) !important; }}
pre, .nicegui-code {{ background: rgba(0,0,0,.5) !important; border: 1px solid rgba(62,232,255,.15); border-radius: 10px; }}
.stat-value {{ font-family: 'Orbitron'; font-size: 26px; color: var(--cyan); text-shadow: 0 0 12px rgba(62,232,255,.6); }}
.side-info {{ font-family: 'JetBrains Mono', monospace; font-size: 11px; color: var(--muted); line-height: 1.7; }}
.side-info b {{ color: var(--text); font-weight: 500; }}
.hud-table .q-table__bottom, .hud-table thead tr {{ border-color: rgba(62,232,255,.15) !important; }}
.hud-table tbody td {{ border-color: rgba(62,232,255,.07) !important; }}
.clickable tbody tr {{ cursor: pointer; }}
.q-btn-toggle .q-btn {{ padding: 4px 12px; }}
.q-btn-toggle {{ border: 1px solid rgba(62,232,255,.3); border-radius: 8px; }}
.stat-unit {{ font-size: 12px; color: var(--muted); margin-left: 4px; }}

/* the arc-reactor style status ring */
.ring {{ width: 34px; height: 34px; border-radius: 50%; position: relative; }}
.ring::before, .ring::after {{ content: ''; position: absolute; border-radius: 50%; }}
.ring::before {{ inset: 0; border: 2px solid currentColor; border-top-color: transparent; animation: spin 8s linear infinite; opacity: .8; }}
.ring::after  {{ inset: 9px; background: currentColor; box-shadow: 0 0 10px currentColor; }}
.ring.ok {{ color: var(--cyan); }} .ring.off {{ color: var(--red); }} .ring.wait {{ color: var(--amber); }}
@keyframes spin {{ to {{ transform: rotate(360deg); }} }}
"""

# Quasar component defaults so every input/select looks the same.
FIELD_PROPS = "dark outlined dense color=cyan label-color=cyan"


def apply() -> None:
    """Call once per page."""
    ui.dark_mode(True)
    ui.colors(primary=CYAN, secondary="#1c7c99", accent=AMBER, dark=BG, dark_page=BG,
              positive=GREEN, negative=RED, warning=AMBER, info=CYAN)
    ui.add_css(CSS)
    ui.input.default_props(FIELD_PROPS)
    ui.number.default_props(FIELD_PROPS)
    ui.select.default_props(FIELD_PROPS + " popup-content-class=bg-[#0b1220]")
    ui.switch.default_props("color=cyan dark")


def card():
    return ui.card().classes("hud-card w-full")


def label(text: str):
    return ui.label(text).classes("hud-label")


def button(text: str, icon: str, on_click=None, primary: bool = True):
    b = ui.button(text, icon=icon, on_click=on_click)
    if primary:
        b.props("unelevated color=cyan text-color=black").classes("hud-btn")
    else:
        b.props("outline color=cyan")
    return b


# Matplotlib style matching the UI.
MPL_STYLE = {
    "figure.facecolor": PANEL, "axes.facecolor": "#070c16", "savefig.facecolor": PANEL,
    "axes.edgecolor": "#1d4a5e", "axes.labelcolor": TEXT, "axes.titlecolor": CYAN,
    "xtick.color": MUTED, "ytick.color": MUTED, "text.color": TEXT,
    "axes.grid": True, "grid.color": "#11314a", "grid.linestyle": "-", "grid.linewidth": .6,
    "font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
}


def mpl_context():
    return mpl.rc_context(MPL_STYLE)
