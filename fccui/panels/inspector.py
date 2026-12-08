"""EDM4hep inspector: look inside an event file with podio-dump."""
from __future__ import annotations

import re
import shlex

from nicegui import ui

from fccui import theme
from fccui.common import explain, page_title, remote, require_link
from fccui.remote import RemoteError

ROW = re.compile(r"^\s*(\S+)\s+(\S*edm4hep::\S+|\S*podio::\S+)\s+(\d+)\s+(\S+)?")


def inspector_panel(ctx) -> None:
    page_title("Inspector", "Look inside an EDM4hep event file.")
    explain("What is an EDM4hep file?", """
Every simulated event is stored as a set of **collections**: lists of objects
of one type. For example `ReconstructedParticles` (type
`edm4hep::ReconstructedParticle`, one per particle-flow candidate), `Muon` (links
into that list), `Jet`, `MissingET`, and `Particle` (the generator truth).

This panel runs **`podio-dump`** on lxplus, the Key4hep tool that prints what
is in a file. *Collections* lists them with their type and how many objects
the chosen event holds. *Dump events* prints the objects themselves (momentum,
energy, charge, …); tick *detailed* for every field.

Get a file from the **Samples** panel (*Inspect*), or paste any EOS path.
""")
    with theme.card():
        with ui.row().classes("w-full items-center gap-3"):
            path = ui.input("EDM4hep file on lxplus/EOS").classes("flex-grow mono")
            sample = ui.input("…or a sample name").classes("w-64 mono")
            pick_btn = theme.button("First file", "file_open", primary=False)
        with ui.row().classes("w-full items-center gap-3"):
            entries = ui.input("Events", value="0").classes("w-40 mono").tooltip("e.g. 0  or  0,3,5-7")
            detailed = ui.switch("detailed")
            list_btn = theme.button("Collections", "list")
            dump_btn = theme.button("Dump events", "data_object", primary=False)
            ui.space()
            busy = ui.spinner(color="cyan")
            busy.visible = False

    with theme.card().classes("mt-4"):
        theme.label("Collections in this event")
        coll_table = ui.table(
            columns=[
                {"name": "name", "label": "Collection", "field": "name", "align": "left", "sortable": True},
                {"name": "type", "label": "Type", "field": "type", "align": "left", "sortable": True},
                {"name": "size", "label": "Objects", "field": "size", "sortable": True},
            ],
            rows=[], row_key="name", pagination=12,
        ).props("dark flat dense").classes("w-full mono hud-table")
    with theme.card().classes("mt-4"):
        with ui.row().classes("w-full items-center"):
            theme.label("podio-dump output")
            ui.space()
            ui.button(icon="download", on_click=lambda: ui.download.content(output.content or "", "podio-dump.txt")) \
                .props("flat round color=cyan").tooltip("Download as text")
        output = ui.code("", language="text").classes("w-full").style("max-height: 60vh; overflow: auto")

    async def first_file() -> None:
        if not sample.value or not await require_link():
            return
        busy.visible = True
        try:
            info = await remote.sample_info(sample.value.strip())
            if not info["files"]:
                ui.notify("No files found for that sample in the catalogue.", type="warning")
            else:
                path.value = info["files"][0]
        except RemoteError as e:
            ui.notify(str(e)[:400], type="negative", multi_line=True)
        finally:
            busy.visible = False
    pick_btn.on_click(first_file)

    async def dump(list_only: bool) -> None:
        if not path.value or not await require_link():
            ui.notify("Give a file path first.", type="info") if not path.value else None
            return
        busy.visible = True
        flags = f"-e {shlex.quote(entries.value.strip() or '0')}"
        if detailed.value and not list_only:
            flags += " -d"
        cmd = f"podio-dump {flags} {shlex.quote(path.value.strip())} 2>&1 | head -c 400000"
        try:
            text = await remote.run(cmd, key4hep=True)
            output.set_content(text)
            rows = []
            for line in text.splitlines():
                m = ROW.match(line)
                if m:
                    rows.append({"name": m.group(1), "type": m.group(2), "size": int(m.group(3))})
            if rows:
                coll_table.rows = rows
                coll_table.update()
        except RemoteError as e:
            output.set_content(str(e))
        finally:
            busy.visible = False
    list_btn.on_click(lambda: dump(True))
    dump_btn.on_click(lambda: dump(False))

    def inspect(file_path: str) -> None:
        path.value = file_path
    ctx.inspect_file = inspect
