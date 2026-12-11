"""Generate panel: make your own EDM4hep samples (MadGraph -> Pythia8 -> Delphes IDEA)."""
from __future__ import annotations

from nicegui import ui

from fccui import generation as gen
from fccui import jobs, theme
from fccui.common import explain, page_title, remote, require_link, results_dir, settings
from fccui.remote import RemoteError

STATUS_COLOURS = "{queued:'grey',idle:'amber',running:'cyan',completed:'teal',ready:'positive',held:'negative'}"


def generate_panel(ctx) -> None:
    o = gen.GenOptions()
    page_title("Generate", "Make your own simulated samples: MadGraph → Pythia8 → Delphes (IDEA) → EDM4hep.")
    explain("How generation works", gen.__doc__ or "")
    registry = lambda: gen.Registry(results_dir())  # noqa: E731

    with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
        with theme.card().classes("shrink-0").style("width: 380px"):
            theme.label("1 · Tools (once)")
            ui.label("Installs or finds MadGraph, downloads the ALP model and the winter2023 IDEA "
                     "detector cards into ~/fccui-work/tools on lxplus.").classes("text-xs text-[var(--muted)]")
            tools_btn = theme.button("Prepare tools", "build", primary=False).classes("w-full")
            ui.separator().classes("my-3 opacity-20")
            theme.label("2 · What to generate")
            ui.select(gen.PROCESSES, label="Process").bind_value(o, "process").classes("w-full")
            with ui.grid(columns=2).classes("w-full gap-3"):
                ui.number("√s [GeV]", format="%.3f").bind_value(o, "ecm")
                ui.number("Events per sample", min=100, step=1000, format="%d").bind_value(o, "events")
                ui.number("Min photon E [GeV]", min=0).bind_value(o, "min_photon_e")
                ui.number("Max photon |η|", min=0).bind_value(o, "max_photon_eta")
            ui.input("ALP masses [GeV]").bind_value(o, "masses").classes("w-full mono") \
                .bind_visibility_from(o, "process", lambda p: p == "alp") \
                .tooltip("Comma-separated; one sample per mass. Z pole: up to about 85 GeV.")
            with ui.expansion("Advanced", icon="tune").classes("w-full hud-explain"):
                with ui.grid(columns=2).classes("w-full gap-3 p-2"):
                    ui.input("ALP name in model").bind_value(o, "alp_name")
                    ui.input("Model").bind_value(o, "model")
                    ui.number("Random seed", format="%d").bind_value(o, "seed")
                    ui.input("Name tag (optional)").bind_value(o, "tag")
            with ui.row().classes("w-full items-center no-wrap mt-2"):
                ui.select(jobs.FLAVOURS, label="Batch time limit").bind_value(o, "flavour").classes("flex-grow")
            batch_btn = theme.button("Generate on batch", "dns").classes("w-full")
            here_btn = theme.button("Quick test here (first sample)", "science", primary=False).classes("w-full")
            names = ui.label("").classes("mono text-xs text-[var(--muted)]")

        with theme.card().classes("flex-grow min-w-0"):
            with ui.row().classes("w-full items-center"):
                theme.label("Your generated samples")
                ui.space()
                check_btn = theme.button("Check status", "sync", primary=False)
            table = ui.table(
                columns=[
                    {"name": "name", "label": "Sample", "field": "name", "align": "left", "sortable": True},
                    {"name": "mass", "label": "m_a [GeV]", "field": "mass_s", "sortable": True},
                    {"name": "events", "label": "Events", "field": "events"},
                    {"name": "xsec", "label": "σ [pb]", "field": "xsec_s"},
                    {"name": "mode", "label": "Where", "field": "mode"},
                    {"name": "status", "label": "Status", "field": "status"},
                ],
                rows=[], row_key="name", selection="multiple", pagination=12,
            ).props("dark flat dense").classes("w-full mono hud-table")
            table.add_slot("body-cell-status", f"""
                <q-td :props="props"><q-badge :color="({STATUS_COLOURS})[props.value] || 'grey'"
                  :label="props.value" text-color="black" /></q-td>""")
            with ui.row().classes("gap-2"):
                inspect_btn = theme.button("Inspect", "biotech", primary=False)
                logs_btn = theme.button("Show logs", "article", primary=False)
                forget_btn = theme.button("Remove from list", "delete_sweep", primary=False)
            log = ui.log(max_lines=4000).classes("w-full h-80 hud-log mt-2")

    def render() -> None:
        rows = []
        for r in registry().load():
            rows.append({**r, "mass_s": f"{r['mass']:g}" if r.get("mass") is not None else "—",
                         "xsec_s": f"{r['xsec_pb']:.4g}" if r.get("xsec_pb") else "—"})
        table.rows = rows
        table.update()
        names.text = "Will create: " + ", ".join(n for n, _ in o.sample_names()[:4]) + \
            (" …" if len(o.sample_names()) > 4 else "")
    ui.timer(2.0, lambda: names.set_text("Will create: " + ", ".join(n for n, _ in o.sample_names()[:4]) +
                                         (" …" if len(o.sample_names()) > 4 else "")))

    async def prepare_tools() -> None:
        if not await require_link():
            return
        tools_btn.props("loading")
        log.clear()
        script = gen.setup_tools_script(f"$HOME/{settings.remote_workdir}/tools")
        await remote.upload_text(f"{settings.remote_workdir}/tools/setup_tools.sh", script)
        code = await remote.stream(f"bash {settings.remote_workdir}/tools/setup_tools.sh", log.push, key4hep=True)
        tools_btn.props(remove="loading")
        ui.notify("Tools ready" if code == 0 else "Tool setup failed: see the log", type="positive" if code == 0 else "negative")
    tools_btn.on_click(prepare_tools)

    async def launch(on_batch: bool) -> None:
        if not await require_link():
            return
        btn = batch_btn if on_batch else here_btn
        btn.props("loading")
        log.clear()
        try:
            samples = o.sample_names() if on_batch else o.sample_names()[:1]
            store = jobs.JobStore(results_dir())
            for k, (name, mass) in enumerate(samples):
                seed = int(o.seed) * 1000 + k
                folder = await gen.prepare_sample(remote, o, name, mass, seed)
                rec = gen.new_record(o, name, mass, folder, "batch" if on_batch else "here")
                registry().upsert(rec)
                render()
                if on_batch:
                    job = await jobs.submit_folder(remote, folder, name, flavour=o.flavour, cpus=1)
                    job.update({"what": f"generate {name}", "kind": "gen", "samples": [name]})
                    store.add(job)
                    registry().update(name, status="idle", cluster=job["cluster"])
                    log.push(f"▸ {name}: queued as HTCondor cluster {job['cluster']}")
                else:
                    registry().update(name, status="running")
                    render()
                    log.push(f"▸ {name}: running MadGraph + Delphes on lxplus (a few minutes)…")
                    code = await remote.stream(f"bash {folder}/run.sh", log.push)
                    xs = await gen.read_xsec(remote, folder)
                    registry().update(name, status="ready" if code == 0 else "failed", xsec_pb=xs)
            render()
            ui.notify("Submitted. Watch progress here or in the Jobs panel." if on_batch else "Done",
                      type="positive")
        except RemoteError as e:
            log.push(f"ERROR: {e}")
            ui.notify("Something failed on lxplus: see the log.", type="negative")
        finally:
            btn.props(remove="loading")
    batch_btn.on_click(lambda: launch(True))
    here_btn.on_click(lambda: launch(False))

    async def check() -> None:
        if not await require_link():
            return
        check_btn.props("loading")
        try:
            for r in registry().load():
                if r["status"] in ("ready", "failed"):
                    continue
                st = r["status"]
                if r.get("cluster"):
                    st = await jobs.status(remote, r["cluster"])
                if st in ("completed", "unknown") or r["mode"] == "here":
                    ready = await gen.sample_ready(remote, r["folder"])
                    st = "ready" if ready else ("failed" if st == "completed" else st)
                xs = await gen.read_xsec(remote, r["folder"]) if st == "ready" else None
                registry().update(r["name"], status=st, **({"xsec_pb": xs} if xs else {}))
        except RemoteError as e:
            ui.notify(str(e)[:300], type="negative")
        finally:
            check_btn.props(remove="loading")
            render()
    check_btn.on_click(check)

    def first_selected() -> dict | None:
        if not table.selected:
            ui.notify("Tick a sample first.", type="info")
            return None
        return table.selected[0]

    def to_inspector() -> None:
        r = first_selected()
        if r and ctx.inspect_file:
            ctx.inspect_file(f"{r['folder']}/events_edm4hep.root")  # relative to your lxplus home
            ctx.tabs.value = "Inspector"
    inspect_btn.on_click(to_inspector)

    async def show_logs() -> None:
        r = first_selected()
        if not r:
            return
        log.clear()
        try:
            text = await remote.run(f"cd {r['folder']} && for f in job.out job.err madgraph.log delphes.log; do "
                                    "[ -f $f ] && echo \"===== $f\" && tail -n 60 $f; done; true")
            for line in text.splitlines():
                log.push(line)
        except RemoteError as e:
            log.push(str(e))
    logs_btn.on_click(show_logs)

    def forget() -> None:
        names_sel = {r["name"] for r in table.selected}
        registry().save([r for r in registry().load() if r["name"] not in names_sel])
        render()
    forget_btn.on_click(forget)

    ctx.refresh_generated = render
    render()
