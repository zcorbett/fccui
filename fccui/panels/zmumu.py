"""Z -> mu mu panel: run the analysis, fit the peak, keep a history."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from nicegui import ui

from fccui import plotting, theme
from fccui.analyses.zmumu import OUTPUT_DIR, ZmumuOptions, histmaker_script
from fccui.common import explain, guarded, page_title, remote, require_link, results_dir, settings, stat
from fccui.history import History
from fccui.plotstudio import PlotStudio

HISTS = ["zmumu_m", "zmumu_p", "muons_p", "muons_n"]


def zmumu_panel(ctx) -> None:
    opts = ZmumuOptions()
    page_title("Z → μμ", "Reconstruct the Z boson from muon pairs.")
    explain("What does this analysis do?", """
**Physics.** A Z boson decaying to μ⁺μ⁻: add up the two muons' four-momenta and
the invariant mass of the pair peaks at the Z mass, about 91.19 GeV.

**Software.** Pressing *Run* does what you would do by hand:

1. Writes a **histmaker** script (see *Analysis script*) and copies it to lxplus.
2. On lxplus: loads Key4hep and runs `fccanalysis run histmaker_zmumu.py`.
   FCCAnalyses finds the sample's EDM4hep files on EOS (CERN's disk storage),
   loops over the events with ROOT's RDataFrame, applies your selection and
   fills histograms.
3. Copies the output ROOT file back here and draws it with Python
   (`uproot` + `matplotlib`, no ROOT needed on your side).

**The fit.** The orange curve is a *Voigt* shape: a Breit-Wigner (the natural
line shape of an unstable particle, width Γ) smeared by a Gaussian (the
detector resolution σ). The fitted mass should land near 91.19 GeV and Γ near
2.5 GeV; photons radiated by the muons add a low-mass tail that nudges both.

**Plot controls.** Rebin, change style, add error bars, set ranges and labels
with the ⚙ button, and download the plot as an image or the bins as CSV with ⬇.
Tick several runs in the history to compare them on one plot.
""")
    history = lambda: History(results_dir("zmumu"))  # noqa: E731
    state: dict = {"files": []}  # list of (label, path)

    with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
        with theme.card().classes("shrink-0").style("width: 330px"):
            theme.label("Parameters")
            ui.input("Sample").bind_value(opts, "sample").classes("w-full mono")
            with ui.grid(columns=2).classes("w-full gap-3"):
                ui.number("Fraction", min=1e-5, max=1, step=0.001, format="%.4f").bind_value(opts, "fraction") \
                    .tooltip("Share of the sample's events to process. 0.001 is a quick test.")
                ui.number("Min muon p [GeV]", min=0, step=1).bind_value(opts, "min_muon_p")
                ui.number("Mass min [GeV]").bind_value(opts, "mass_min")
                ui.number("Mass max [GeV]").bind_value(opts, "mass_max")
                ui.number("Bins", format="%d").bind_value(opts, "mass_bins")
                ui.number("CPU cores", min=1, max=8, step=1, format="%d").bind_value(opts, "n_cpus")
            run_btn = theme.button("Run on lxplus", "rocket_launch").classes("w-full mt-3")
            with ui.row().classes("w-full items-center gap-2 mt-1"):
                progress = ui.linear_progress(show_value=False).props("indeterminate color=cyan rounded") \
                    .classes("flex-grow")
                elapsed = ui.label("").classes("mono text-xs text-[var(--muted)]")
            progress.visible = False
            phase = ui.label("Ready.").classes("mono text-xs text-[var(--muted)]")

        with theme.card().classes("flex-grow min-w-0"):
            with ui.row().classes("w-full items-center"):
                theme.label("Result")
                ui.space()
                which = ui.select(HISTS, value="zmumu_m", label="Histogram").classes("w-40")
            with ui.row().classes("w-full gap-8 my-1"):
                s_entries = stat("Entries")
                s_mass = stat("m(Z) fit", "GeV")
                s_width = stat("Γ fit", "GeV")
                s_sigma = stat("σ resolution", "GeV")
            fit_detail = ui.label("").classes("mono text-xs text-[var(--muted)]")

            def on_fit(fit) -> None:
                s_mass.text = f"{fit.mass:.3f}" if fit else "—"
                s_width.text = f"{fit.width:.2f}" if fit else "—"
                s_sigma.text = f"{fit.sigma:.2f}" if fit else "—"
                fit_detail.text = (
                    f"fit {fit.window[0]:.0f}–{fit.window[1]:.0f} GeV · m = {fit.mass:.3f} ± {fit.mass_err:.3f}"
                    f" · Γ = {fit.width:.2f} ± {fit.width_err:.2f} · σ = {fit.sigma:.2f} ± {fit.sigma_err:.2f}"
                    f" · χ²/ndf = {fit.chi2_ndf:.2f}") if fit else ""

            studio = PlotStudio("zmumu", allow_fit=True, on_fit=on_fit)
            empty = ui.label("No result yet. Press Run on lxplus, or pick a past run below.") \
                .classes("text-[var(--muted)] self-center my-6")

    with theme.card().classes("mt-4"):
        with ui.row().classes("w-full items-center"):
            theme.label("Run history")
            ui.space()
            ui.label("Click a row to show it · tick rows to compare").classes("text-xs text-[var(--muted)]")
            compare_btn = theme.button("Compare ticked", "stacked_line_chart", primary=False)
        hist_table = ui.table(
            columns=[
                {"name": "time", "label": "When", "field": "time", "align": "left", "sortable": True},
                {"name": "sample", "label": "Sample", "field": "sample", "align": "left"},
                {"name": "fraction", "label": "Fraction", "field": "fraction"},
                {"name": "minp", "label": "μ p cut", "field": "minp"},
                {"name": "entries", "label": "Entries", "field": "entries"},
                {"name": "mass", "label": "m(Z) [GeV]", "field": "mass", "sortable": True},
                {"name": "secs", "label": "Run time", "field": "secs"},
            ],
            rows=[], row_key="file", selection="multiple", pagination=6,
        ).props("dark flat dense").classes("w-full mono hud-table clickable")

    with ui.expansion("Analysis script", icon="code").classes("w-full hud-explain mt-4") as script_box:
        script_view = ui.code("", language="python").classes("w-full")
    with ui.expansion("Run log", icon="receipt_long").classes("w-full hud-explain mt-2") as log_box:
        log = ui.log(max_lines=3000).classes("w-full h-72 hud-log")

    def script_text() -> str:
        opts.mass_bins, opts.n_cpus = int(opts.mass_bins), int(opts.n_cpus)
        return histmaker_script(opts, settings.prod_tag, settings.proc_dict)

    script_box.on_value_change(lambda e: e.value and script_view.set_content(script_text()))

    def refresh_history() -> None:
        rows = []
        for r in history().load():
            rows.append({**r, "fraction": f"{r['fraction']:g}", "entries": f"{r['entries']:,}",
                         "minp": f"{r.get('min_p', 20):g}",
                         "mass": f"{r['mass']:.3f}" if r.get("mass") else "—", "secs": f"{r['secs']:.0f} s"})
        hist_table.rows = rows
        hist_table.update()

    def show(files: list[tuple[str, Path]]) -> None:
        files = [(lab, p) for lab, p in files if p and p.exists()]
        state["files"] = files
        if not files:
            empty.visible = True
            studio.set_items([])
            return
        items = []
        for lab, p in files:
            try:
                items.append((lab, plotting.read_hist(p, which.value)))
            except KeyError:
                ui.notify(f"{which.value} not in {p.name}", type="warning")
        empty.visible = not items
        s_entries.text = f"{int(items[0][1].entries):,}" if items else "—"
        studio.s.fit = studio.s.fit and which.value == "zmumu_m"
        studio.set_items(items)

    def label_for(r: dict) -> str:
        return f"{r['time']} · {r['sample']}"

    def latest() -> list[tuple[str, Path]]:
        runs = history().load()
        return [(label_for(runs[0]), Path(runs[0]["file"]))] if runs else []

    which.on_value_change(lambda: show(state["files"]))
    hist_table.on("row-click", lambda e: show([(label_for(e.args[1]), Path(e.args[1]["file"]))]))
    compare_btn.on_click(lambda: show([(label_for(r), Path(r["file"])) for r in hist_table.selected])
                         if hist_table.selected else ui.notify("Tick two or more runs first.", type="info"))

    async def run_analysis() -> None:
        if not await require_link():
            return
        run_btn.disable()
        progress.visible = True
        log.clear()
        log_box.open()
        workdir = f"{settings.remote_workdir}/zmumu"
        text = script_text()
        started = time.time()
        ticker = ui.timer(1.0, lambda: elapsed.set_text(f"{time.time() - started:.0f} s"))

        def step(msg: str) -> None:
            phase.text = msg
            log.push(f"▸ {msg}")
        try:
            step(f"Uploading script to ~/{workdir}/")
            if not await guarded(log, remote.upload_text(f"{workdir}/histmaker_zmumu.py", text)):
                return
            step(f"Running fccanalysis (Key4hep {settings.key4hep_release})")
            code = await remote.stream("fccanalysis run histmaker_zmumu.py", log.push,
                                       key4hep=True, cwd=workdir)
            if code != 0:
                phase.text = f"fccanalysis failed (exit code {code}). See the run log."
                ui.notify("The analysis failed on lxplus. The end of the run log says why.", type="negative")
                return
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            local = results_dir("zmumu", "runs", f"{stamp}_{opts.sample}.root")
            step("Retrieving results")
            if not await guarded(log, remote.download(f"{workdir}/{OUTPUT_DIR}/{opts.sample}.root", local)):
                return
            secs = time.time() - started
            h = plotting.read_hist(local, "zmumu_m")
            fit = plotting.fit_peak(h)
            rec = {"time": datetime.now().strftime("%d %b %H:%M"), "sample": opts.sample,
                   "fraction": opts.fraction, "min_p": opts.min_muon_p, "entries": int(h.entries),
                   "mass": fit.mass if fit else None, "secs": secs, "file": str(local)}
            history().add(rec)
            phase.text = f"Done in {secs:.0f} s."
            log.push(f"✔ complete in {secs:.0f} s → {local}")
            which.value = "zmumu_m"
            refresh_history()
            show([(label_for(rec), local)])
            ui.notify("Analysis complete", type="positive")
        finally:
            ticker.cancel()
            run_btn.enable()
            progress.visible = False
    run_btn.on_click(run_analysis)

    def use_sample(name: str) -> None:
        opts.sample = name
    ctx.use_in_zmumu = use_sample

    refresh_history()
    show(latest())
