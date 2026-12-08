"""Analysis builder panel: any object, any variable, one or more samples."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from nicegui import ui

from fccui import jobs, plotting, theme
from fccui.analyses.builder import OBJECTS, OUTPUT_DIR, VARIABLES, BuilderOptions, histmaker_script
from fccui.common import explain, guarded, page_title, remote, require_link, results_dir, settings
from fccui.history import History
from fccui.plotstudio import PlotStudio
from fccui.remote import RemoteError

DEFAULT_RANGES = {
    "p": (100, 0, 100), "pt": (100, 0, 100), "e": (100, 0, 100), "theta": (64, 0, 3.2),
    "eta": (60, -3, 3), "phi": (64, -3.2, 3.2), "mass": (100, 0, 2), "charge": (5, -2.5, 2.5),
    "n": (20, 0, 20), "pair mass": (120, 60, 120),
}


def builder_panel(ctx) -> None:
    o = BuilderOptions()
    page_title("Builder", "Histogram any variable, from any samples, with your own cuts.")
    explain("How to use the builder", """
1. **Samples**: type or pick one or more (from the Samples panel too). Each
   sample gives its own histogram, so you can compare signal and background.
2. **Object** and **variable**: e.g. *Muon* + *p* is the muon momentum;
   *Jet* + *n* is the number of jets; *Muon* + *pair mass* rebuilds a
   resonance from two muons.
3. **Cuts**: a minimum momentum for each object, *leading only* to keep just the
   highest-momentum one, and an optional event cut written in C++ like
   `n_obj >= 2` (`n_obj` is the number of selected objects).
4. **Scale to luminosity** multiplies each sample by cross-section × luminosity,
   so the *Stack* view shows expected event counts. Leave it off to compare shapes.

**Run now** runs on lxplus while you wait (best with a small fraction).
**Send to batch** queues the job on CERN's HTCondor cluster for full samples;
follow it in the Jobs panel.
""")
    with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
        with theme.card().classes("shrink-0").style("width: 360px"):
            theme.label("Analysis")
            samples = ui.select(options=list(dict.fromkeys(o.samples + (ctx.samples or []))), multiple=True,
                                value=list(o.samples), label="Samples", new_value_mode="add-unique") \
                .props("use-chips use-input dense").classes("w-full mono")
            with ui.grid(columns=2).classes("w-full gap-3"):
                obj = ui.select({k: k for k in OBJECTS}, label="Object").bind_value(o, "obj")
                var = ui.select(list(VARIABLES), label="Variable").bind_value(o, "variable")
                ui.number("Min object p [GeV]", min=0).bind_value(o, "min_p")
                ui.number("Fraction", min=1e-5, max=1, step=0.001, format="%.4f").bind_value(o, "fraction")
                ui.number("Bins", format="%d").bind_value(o, "bins")
                ui.number("Pair target [GeV]").bind_value(o, "pair_target_mass") \
                    .bind_visibility_from(o, "variable", lambda v: v == "pair mass")
                ui.number("x from").bind_value(o, "xmin")
                ui.number("x to").bind_value(o, "xmax")
            ui.switch("Leading object only").bind_value(o, "leading_only")
            ui.input("Event cut (C++)", placeholder="e.g. n_obj >= 2").bind_value(o, "event_cut").classes("w-full mono")
            with ui.row().classes("w-full items-center"):
                ui.switch("Scale to luminosity").bind_value(o, "scale_to_lumi")
                ui.number("ab⁻¹", min=0).bind_value(o, "lumi_ab").classes("w-24") \
                    .bind_visibility_from(o, "scale_to_lumi")
            ui.number("CPU cores", min=1, max=8, format="%d").bind_value(o, "n_cpus").classes("w-28")
            run_btn = theme.button("Run now", "rocket_launch").classes("w-full mt-2")
            with ui.row().classes("w-full items-center no-wrap"):
                flavour = ui.select(jobs.FLAVOURS, value="longlunch", label="Batch time limit").classes("flex-grow")
                batch_btn = theme.button("Send to batch", "dns", primary=False)
            progress = ui.linear_progress(show_value=False).props("indeterminate color=cyan rounded").classes("w-full")
            progress.visible = False
            phase = ui.label("Ready.").classes("mono text-xs text-[var(--muted)]")

        with theme.card().classes("flex-grow min-w-0"):
            with ui.row().classes("w-full items-center"):
                theme.label("Result")
                ui.space()
                recent = ui.select([], label="Recent builds").classes("w-72 mono")
            studio = PlotStudio("builder", allow_fit=True)
            studio.s.fit = False
            empty = ui.label("Build something: pick samples, an object and a variable, then Run now.") \
                .classes("text-[var(--muted)] self-center my-6")

    with ui.expansion("Analysis script", icon="code").classes("w-full hud-explain mt-4") as script_box:
        script_view = ui.code("", language="python").classes("w-full")
    with ui.expansion("Run log", icon="receipt_long").classes("w-full hud-explain mt-2") as log_box:
        log = ui.log(max_lines=3000).classes("w-full h-72 hud-log")

    def apply_defaults() -> None:
        o.bins, o.xmin, o.xmax = DEFAULT_RANGES.get(o.variable, (100, 0, 100))
        if o.variable == "mass" and o.obj == "Jet":
            o.xmin, o.xmax = 0, 50
    var.on_value_change(apply_defaults)
    obj.on_value_change(apply_defaults)

    def script_text() -> str:
        o.samples = list(samples.value or [])
        o.bins, o.n_cpus = int(o.bins), int(o.n_cpus)
        return histmaker_script(o, settings.prod_tag, settings.proc_dict)
    script_box.on_value_change(lambda e: e.value and script_view.set_content(script_text()))

    history = lambda: History(results_dir("builder"))  # noqa: E731

    def refresh_recent() -> None:
        runs = history().load()
        recent.options = {i: f"{r['time']} · {r['what']}" for i, r in enumerate(runs)}
        recent.update()

    def show_record(rec: dict) -> None:
        items = []
        for sample, f in rec["files"].items():
            p = Path(f)
            if p.exists():
                try:
                    items.append((sample, plotting.read_hist(p, rec["hist"])))
                except KeyError:
                    pass
        empty.visible = not items
        studio.s.mode = "stack" if rec.get("scaled") and len(items) > 1 else studio.s.mode
        studio.set_items(items)
    recent.on_value_change(lambda e: e.value is not None and show_record(history().load()[e.value]))

    async def run_now() -> None:
        if not samples.value:
            ui.notify("Pick at least one sample.", type="warning")
            return
        if not await require_link():
            return
        run_btn.disable()
        progress.visible = True
        log.clear()
        log_box.open()
        text = script_text()
        workdir = f"{settings.remote_workdir}/builder"
        started = time.time()
        try:
            phase.text = "Uploading script"
            if not await guarded(log, remote.upload_text(f"{workdir}/histmaker_builder.py", text)):
                return
            phase.text = "Running fccanalysis on lxplus"
            code = await remote.stream("fccanalysis run histmaker_builder.py", log.push, key4hep=True, cwd=workdir)
            if code != 0:
                phase.text = f"fccanalysis failed (exit {code}). See the run log."
                ui.notify("The analysis failed on lxplus. The end of the run log says why.", type="negative")
                return
            phase.text = "Retrieving results"
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            files = {}
            for s in o.samples:
                local = results_dir("builder", "runs", stamp, f"{s}.root")
                if await guarded(log, remote.download(f"{workdir}/{OUTPUT_DIR}/{s}.root", local)):
                    files[s] = str(local)
            rec = {"time": datetime.now().strftime("%d %b %H:%M"), "what": f"{o.obj} {o.variable}",
                   "hist": o.hist_name, "files": files, "scaled": o.scale_to_lumi, "secs": time.time() - started}
            history().add(rec)
            refresh_recent()
            show_record(rec)
            phase.text = f"Done in {rec['secs']:.0f} s."
            ui.notify("Build complete", type="positive")
        finally:
            run_btn.enable()
            progress.visible = False
    run_btn.on_click(run_now)

    async def send_to_batch() -> None:
        if not samples.value:
            ui.notify("Pick at least one sample.", type="warning")
            return
        if not await require_link():
            return
        batch_btn.props("loading")
        try:
            text = script_text()
            job = await jobs.submit(remote, f"{o.obj}_{o.variable}", text,
                                    outputs=[f"{OUTPUT_DIR}/{s}.root" for s in o.samples],
                                    flavour=flavour.value, cpus=o.n_cpus)
            job.update({"hist": o.hist_name, "samples": o.samples, "scaled": o.scale_to_lumi,
                        "what": f"{o.obj} {o.variable}"})
            jobs.JobStore(results_dir()).add(job)
            ui.notify(f"Submitted: HTCondor cluster {job['cluster']}. Follow it in the Jobs panel.", type="positive")
            if ctx.refresh_jobs:
                await ctx.refresh_jobs()
        except RemoteError as e:
            ui.notify(f"Submission failed: {str(e)[:400]}", type="negative", multi_line=True)
        finally:
            batch_btn.props(remove="loading")
    batch_btn.on_click(send_to_batch)

    def use_sample(name: str) -> None:
        opts = list(samples.options) if isinstance(samples.options, list) else list(samples.options)
        if name not in opts:
            samples.options = opts + [name]
        samples.value = list(dict.fromkeys((samples.value or []) + [name]))
        samples.update()
    ctx.use_in_builder = use_sample
    ctx.show_build = show_record

    refresh_recent()
    runs = history().load()
    if runs:
        show_record(runs[0])
