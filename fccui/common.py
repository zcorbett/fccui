"""Things every panel shares: the settings, the lxplus connection, small UI helpers."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from nicegui import ui

from fccui import theme
from fccui.config import Settings
from fccui.remote import Remote, RemoteError

settings = Settings.load()
remote = Remote(settings)


def results_dir(*parts: str) -> Path:
    return Path(settings.local_results).expanduser().joinpath(*parts)


def new_context() -> SimpleNamespace:
    """Per-browser-tab links between panels (e.g. 'open this sample in the builder')."""
    return SimpleNamespace(tabs=None, samples=[], inspect_file=None, use_in_builder=None,
                           use_in_zmumu=None, show_build=None, refresh_jobs=None,
                           refresh_generated=None, reload_alp=None)


def explain(title: str, text: str) -> None:
    """A collapsible 'what is this?' box, so the UI teaches as you use it."""
    with ui.expansion(title, icon="school").classes("w-full hud-explain"):
        ui.markdown(text)


def page_title(title: str, subtitle: str) -> None:
    with ui.column().classes("gap-0 mb-2"):
        t = ui.label(title).classes("hud-title text-xl text-[var(--cyan)]")
        if "μ" in title:  # uppercase would turn μ into Greek capital M
            t.style("text-transform: none")
        ui.label(subtitle).classes("text-[var(--muted)]")


def stat(label: str, unit: str = ""):
    with ui.column().classes("gap-0"):
        lab = theme.label(label)
        if any(ch in label for ch in "ΓσμΣ"):
            lab.style("text-transform: none")
        with ui.row().classes("items-baseline gap-0"):
            value = ui.label("—").classes("stat-value")
            ui.label(unit).classes("stat-unit")
    return value


async def guarded(log, coro) -> bool:
    try:
        await coro
        return True
    except RemoteError as e:
        if log is not None:
            log.push(f"ERROR: {e}")
        ui.notify(f"Command failed on lxplus: {str(e)[:300]}", type="negative", multi_line=True)
        return False


async def require_link() -> bool:
    if await remote.is_connected():
        return True
    ui.notify("No lxplus link. Log in on the Connect panel first.", type="warning")
    return False
