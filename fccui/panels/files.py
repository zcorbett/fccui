"""Files panel: browse the lxplus work folder, preview text, plot ROOT histograms."""
from __future__ import annotations

from pathlib import Path

from nicegui import ui

from fccui import plotting, theme
from fccui.common import explain, page_title, remote, results_dir, settings
from fccui.plotstudio import PlotStudio
from fccui.remote import RemoteError

TEXT_SUFFIXES = {".py", ".txt", ".log", ".json", ".yaml", ".yml", ".sh", ".h", ".cc", ".cpp",
                 ".md", ".cfg", ".out", ".err", ".sub", ".csv"}


def human(n: float) -> str:
    for unit in ("B", "kB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def files_panel(ctx) -> None:
    page_title("Files", "What the console has written on lxplus.")
    explain("What's in here?", """
Everything the console runs on lxplus happens inside your work folder
(`~/fccui-work` unless you changed it). Each analysis gets a sub-folder with its
generated script and an `outputs/` folder with the ROOT files FCCAnalyses wrote;
batch jobs live under `jobs/`.

Click a file to preview it. Text files open right here. ROOT files are copied
to this computer and you can draw any histogram inside them, with all the plot
controls and CSV/image downloads.
""")
    with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
        with theme.card().classes("shrink-0").style("width: 48%"):
            with ui.row().classes("w-full items-center"):
                theme.label("Work folder")
                ui.space()
                search = ui.input(placeholder="filter").props("dense clearable").classes("w-40")
                refresh_btn = theme.button("Refresh", "refresh", primary=False)
            table = ui.table(
                columns=[
                    {"name": "path", "label": "File", "field": "path", "align": "left", "sortable": True},
                    {"name": "size", "label": "Size", "field": "size_h"},
                    {"name": "modified", "label": "Modified", "field": "modified", "sortable": True},
                ],
                rows=[], row_key="path", pagination=14,
            ).props("dark flat dense").classes("w-full mono hud-table clickable")
            table.bind_filter_from(search, "value")
        with theme.card().classes("flex-grow min-w-0"):
            with ui.row().classes("w-full items-center"):
                title = ui.label("Select a file").classes("hud-label min-w-0").style("overflow-wrap: anywhere")
                ui.space()
                hist_pick = ui.select([], label="Histogram").classes("w-48")
                hist_pick.visible = False
                dl_btn = theme.button("Save copy", "download", primary=False)
                dl_btn.visible = False
            text_view = ui.code("", language="python").classes("w-full")
            text_view.visible = False
            studio = PlotStudio("file")
            where = ui.label("").classes("mono text-xs text-[var(--muted)]")

    state: dict = {"remote": None, "local": None}

    async def refresh() -> None:
        refresh_btn.props("loading")
        try:
            rows = await remote.list_files(settings.remote_workdir)
            table.rows = [{**r, "size_h": human(r["size"])} for r in rows]
            table.update()
            if not rows:
                ui.notify("Nothing there yet. Run an analysis first.", type="info")
        except RemoteError as e:
            ui.notify(f"Could not list files: {e}", type="negative", multi_line=True)
        finally:
            refresh_btn.props(remove="loading")
    refresh_btn.on_click(refresh)

    def draw(name: str) -> None:
        if name and state["local"]:
            studio.s.fit = name == "zmumu_m"
            studio.allow_fit = name == "zmumu_m"
            studio.set_items([(Path(state["local"]).stem, plotting.read_hist(Path(state["local"]), name))])
    hist_pick.on_value_change(lambda e: draw(e.value))

    async def open_file(row: dict) -> None:
        rel = row["path"]
        remote_path = f"{settings.remote_workdir}/{rel}"
        state["remote"] = remote_path
        title.text = rel
        text_view.visible = hist_pick.visible = dl_btn.visible = False
        studio.set_items([])
        suffix = Path(rel).suffix.lower()
        try:
            if suffix in TEXT_SUFFIXES:
                text_view.set_content(await remote.read_text(remote_path))
                text_view.props(f"language={'python' if suffix == '.py' else 'text'}")
                text_view.visible = dl_btn.visible = True
                where.text = f"lxplus:~/{remote_path}"
            elif suffix == ".root":
                if row["size"] > 300 * 1024 * 1024:
                    ui.notify("That file is over 300 MB; open it in the Inspector instead.", type="warning")
                    return
                local = results_dir("files", rel)
                await remote.download(remote_path, local)
                state["local"] = local
                names = plotting.list_hists(local)
                where.text = f"copied to {local}"
                if names:
                    first = "zmumu_m" if "zmumu_m" in names else names[0]
                    hist_pick.options = names
                    hist_pick.visible = True
                    hist_pick.value = first
                    hist_pick.update()
                    draw(first)
                else:
                    ui.notify("No 1D histograms in this file (it may hold event trees: try the Inspector).",
                              type="info")
            else:
                dl_btn.visible = True
                where.text = f"lxplus:~/{remote_path}"
        except RemoteError as e:
            ui.notify(f"Could not open {rel}: {e}", type="negative", multi_line=True)

    async def save_copy() -> None:
        if not state["remote"]:
            return
        rel = str(state["remote"]).split("/", 1)[-1]
        local = results_dir("files", rel)
        try:
            await remote.download(str(state["remote"]), local)
            where.text = f"copied to {local}"
            ui.notify("Saved", type="positive")
        except RemoteError as e:
            ui.notify(str(e), type="negative", multi_line=True)
    dl_btn.on_click(save_copy)

    table.on("row-click", lambda e: open_file(e.args[1]))
