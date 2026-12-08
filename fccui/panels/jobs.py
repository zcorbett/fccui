"""Jobs panel: follow HTCondor batch jobs and collect their results."""
from __future__ import annotations

from datetime import datetime

from nicegui import ui

from fccui import jobs, theme
from fccui.common import explain, page_title, remote, results_dir
from fccui.history import History
from fccui.remote import RemoteError


def jobs_panel(ctx) -> None:
    page_title("Jobs", "Batch jobs on CERN's HTCondor cluster.")
    explain("How batch jobs work", jobs.__doc__ or "")
    store = jobs.JobStore(results_dir())

    with theme.card():
        with ui.row().classes("w-full items-center"):
            theme.label("Your jobs")
            ui.space()
            auto = ui.switch("auto-refresh every 60 s", value=True)
            refresh_btn = theme.button("Refresh status", "sync", primary=False)
        table = ui.table(
            columns=[
                {"name": "submitted", "label": "Submitted", "field": "submitted", "align": "left"},
                {"name": "what", "label": "Analysis", "field": "what", "align": "left"},
                {"name": "samples", "label": "Samples", "field": "samples_s", "align": "left"},
                {"name": "cluster", "label": "Cluster", "field": "cluster"},
                {"name": "flavour", "label": "Limit", "field": "flavour"},
                {"name": "status", "label": "Status", "field": "status"},
            ],
            rows=[], row_key="id", selection="single", pagination=10,
        ).props("dark flat dense").classes("w-full mono hud-table")
        table.add_slot("body-cell-status", """
            <q-td :props="props">
              <q-badge :color="{idle:'amber',running:'cyan',completed:'positive',held:'negative',fetched:'teal'}[props.value] || 'grey'"
                       :label="props.value" text-color="black" />
            </q-td>""")
        with ui.row().classes("w-full gap-2"):
            fetch_btn = theme.button("Fetch results", "download")
            log_btn = theme.button("Show job output", "article", primary=False)
            cancel_btn = theme.button("Cancel job", "cancel", primary=False)
            forget_btn = theme.button("Remove from list", "delete_sweep", primary=False)
    with theme.card().classes("mt-4"):
        theme.label("Job output")
        out_view = ui.code("Select a job and press Show job output.", language="text").classes("w-full") \
            .style("max-height: 50vh; overflow: auto")

    def render() -> None:
        rows = []
        for j in store.load():
            rows.append({**j, "samples_s": ", ".join(j.get("samples", []))})
        table.rows = rows
        table.update()

    async def refresh() -> None:
        if not await remote.is_connected():
            render()
            return
        refresh_btn.props("loading")
        try:
            for j in store.load():
                if j.get("status") in ("completed", "removed", "fetched") or str(j.get("status", "")).startswith("failed"):
                    continue
                try:
                    store.update(j["id"], status=await jobs.status(remote, j["cluster"]))
                except RemoteError:
                    pass
        finally:
            refresh_btn.props(remove="loading")
            render()
    refresh_btn.on_click(refresh)
    ctx.refresh_jobs = refresh
    ui.timer(60, lambda: auto.value and refresh())

    def selected() -> dict | None:
        if not table.selected:
            ui.notify("Select a job first.", type="info")
            return None
        return table.selected[0]

    async def fetch() -> None:
        j = selected()
        if not j:
            return
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        files = {}
        for sample, rel in zip(j.get("samples", []), j["outputs"]):
            local = results_dir("builder", "runs", stamp, f"{sample}.root")
            try:
                await remote.download(f"{j['dir']}/{rel}", local)
                files[sample] = str(local)
            except RemoteError as e:
                ui.notify(f"{sample}: {str(e)[:200]}", type="warning", multi_line=True)
        if not files:
            return
        rec = {"time": datetime.now().strftime("%d %b %H:%M"), "what": f"{j.get('what', j['name'])} (batch)",
               "hist": j.get("hist", ""), "files": files, "scaled": j.get("scaled", False), "secs": 0}
        History(results_dir("builder")).add(rec)
        store.update(j["id"], status="fetched")
        render()
        ui.notify("Results copied. Showing them in the Builder.", type="positive")
        if ctx.show_build and ctx.tabs:
            ctx.show_build(rec)
            ctx.tabs.value = "Builder"
    fetch_btn.on_click(fetch)

    async def show_log() -> None:
        j = selected()
        if not j:
            return
        try:
            text = await remote.run(f"cd {j['dir']} && for f in job.err job.out; do echo \"===== $f\"; "
                                    "tail -n 200 $f 2>/dev/null; done")
            out_view.set_content(text)
        except RemoteError as e:
            out_view.set_content(str(e))
    log_btn.on_click(show_log)

    async def cancel() -> None:
        j = selected()
        if not j:
            return
        try:
            await jobs.cancel(remote, j["cluster"])
            store.update(j["id"], status="removed")
            render()
        except RemoteError as e:
            ui.notify(str(e)[:300], type="negative")
    cancel_btn.on_click(cancel)

    def forget() -> None:
        j = selected()
        if j:
            store.save([x for x in store.load() if x["id"] != j["id"]])
            render()
    forget_btn.on_click(forget)

    render()
