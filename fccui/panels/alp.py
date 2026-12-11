"""ALP search panel: 3-photon selection, mass scan, signal vs background, reach."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from nicegui import ui

from fccui import generation as gen
from fccui import plotting, theme
from fccui.analyses import alp
from fccui.common import explain, guarded, page_title, remote, require_link, results_dir, settings
from fccui.plotstudio import PlotStudio


def mass_key(m: float) -> str:
    return f"{m:g}".replace(".", "p")


def alp_panel(ctx) -> None:
    o = alp.AlpOptions()
    page_title("ALP search", "Axion-like particles in e⁺e⁻ → γ a, a → γγ (three photons).")
    explain("The search, step by step", (alp.__doc__ or "") + """

**How to use this panel**

1. Make samples in **Generate**: ALP signal at several masses, plus the γγγ background.
2. When they show *ready*, tick them below and press **Run analysis**. It runs on lxplus
   and copies one histogram file per sample back here.
3. Pick a mass to see signal (stacked on background) in the diphoton mass.
4. The **reach table** counts signal *s* and background *b* in a window around each
   mass, gives the expected significance Z, and the **coupling reach**: by how much the
   coupling you generated with could shrink and still be excluded at 95% CL (the signal
   rate goes as coupling², so 0.1 means a coupling 10× smaller is still visible).

This is a simple cut-and-count estimate; the published studies add a BDT and a full
likelihood fit, so expect them to reach somewhat further.
""")
    registry = lambda: gen.Registry(results_dir())  # noqa: E731
    state: dict = {"files": {}, "masses": []}

    with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
        with theme.card().classes("shrink-0").style("width: 360px"):
            theme.label("Selection")
            with ui.grid(columns=2).classes("w-full gap-3"):
                ui.number("√s [GeV]", format="%.3f").bind_value(o, "ecm")
                ui.number("Luminosity [ab⁻¹]", min=0).bind_value(o, "lumi_ab")
                ui.number("Min photon E [GeV]", min=0).bind_value(o, "min_photon_e")
                ui.number("Max photon |η|", min=0).bind_value(o, "max_photon_eta")
                ui.number("|m(γγγ) − √s| < [GeV]", min=0).bind_value(o, "m3_window")
                ui.number("Max |cosθ| recoil γ", min=0, max=1, step=0.01).bind_value(o, "max_cos_recoil")
                ui.number("Max cos(pair angle)", min=0, max=1, step=0.0001, format="%.4f").bind_value(o, "max_cos_open")
                ui.number("CPU cores", min=1, max=8, format="%d").bind_value(o, "n_cpus")
            theme.label("Samples").classes("mt-3")
            sample_sel = ui.select([], multiple=True, label="Ready samples").props("use-chips dense") \
                .classes("w-full mono")
            reload_btn = theme.button("Reload list", "refresh", primary=False).classes("w-full")
            run_btn = theme.button("Run analysis", "rocket_launch").classes("w-full mt-2")
            progress = ui.linear_progress(show_value=False).props("indeterminate color=cyan rounded").classes("w-full")
            progress.visible = False
            phase = ui.label("Ready.").classes("mono text-xs text-[var(--muted)]")

        with theme.card().classes("flex-grow min-w-0"):
            with ui.row().classes("w-full items-center"):
                theme.label("Diphoton mass")
                ui.space()
                mass_pick = ui.select([], label="Mass hypothesis [GeV]").classes("w-44")
                hist_pick = ui.select({"mgg": "m(γγ) best pair", "erecoil": "E recoil γ", "cosrecoil": "cosθ recoil γ",
                                       "mgg_all": "all m(γγ)", "m3": "m(γγγ)", "n_photons": "N photons",
                                       "e_photons": "photon E"}, value="mgg", label="Show").classes("w-44")
            studio = PlotStudio("alp")
            studio.s.logy = True
            empty = ui.label("Run the analysis to see signal and background here.") \
                .classes("text-[var(--muted)] self-center my-6")

    with theme.card().classes("mt-4"):
        with ui.row().classes("w-full items-center"):
            theme.label("Expected reach")
            ui.space()
            ui.button(icon="download", on_click=lambda: ui.download.content(reach_csv(), "alp_reach.csv")) \
                .props("flat round color=cyan").tooltip("Reach table as CSV")
        reach = ui.table(columns=[
            {"name": "mass", "label": "m_a [GeV]", "field": "mass"},
            {"name": "window", "label": "Window [GeV]", "field": "window"},
            {"name": "s", "label": "Signal s", "field": "s"},
            {"name": "b", "label": "Background b", "field": "b"},
            {"name": "z", "label": "Z (generated coupling)", "field": "z"},
            {"name": "c", "label": "Coupling reach (×generated)", "field": "c"},
        ], rows=[], row_key="mass").props("dark flat dense").classes("w-full mono hud-table")
        with theme.mpl_context():
            reach_plot = ui.matplotlib(figsize=(9, 3.6)).classes("w-full")
        reach_plot.visible = False

    with ui.expansion("Analysis script", icon="code").classes("w-full hud-explain mt-4") as script_box:
        script_view = ui.code("", language="python").classes("w-full")
    with ui.expansion("Run log", icon="receipt_long").classes("w-full hud-explain mt-2") as log_box:
        log = ui.log(max_lines=4000).classes("w-full h-72 hud-log")

    def reload() -> None:
        rows = [r for r in registry().load() if r.get("status") == "ready"]
        sample_sel.options = [r["name"] for r in rows]
        sample_sel.value = [r["name"] for r in rows] if not sample_sel.value else \
            [v for v in sample_sel.value if v in sample_sel.options]
        sample_sel.update()
    reload_btn.on_click(reload)

    def chosen() -> tuple[dict, list[float], dict]:
        rows = {r["name"]: r for r in registry().load()}
        picked = {n: rows[n].get("mass") for n in (sample_sel.value or []) if n in rows}
        masses = sorted({m for m in picked.values() if m is not None})
        xsecs = {n: rows[n].get("xsec_pb") for n in picked}
        return picked, masses, xsecs

    def script_text() -> str:
        picked, masses, xsecs = chosen()
        o.n_cpus = int(o.n_cpus)
        return alp.histmaker_script(o, picked, masses, xsecs, f"~/{settings.remote_workdir}/gen", settings.proc_dict)
    script_box.on_value_change(lambda e: e.value and script_view.set_content(script_text()))

    def is_signal(name: str) -> bool:
        return "_alp_" in name

    def draw() -> None:
        files = state["files"]
        if not files:
            empty.visible = True
            return
        key = hist_pick.value
        m = mass_pick.value
        hname = key if key in ("mgg_all", "m3", "n_photons", "e_photons") else f"{key}_m{mass_key(m)}"
        items = []
        for name, path in sorted(files.items(), key=lambda kv: is_signal(kv[0])):
            mass = state["sample_mass"].get(name)
            if is_signal(name) and key not in ("mgg_all", "m3", "n_photons", "e_photons") and mass != m:
                continue  # only the signal sample for this mass hypothesis
            try:
                items.append((("ALP m=%g" % mass) if is_signal(name) else "γγγ background",
                              plotting.read_hist(Path(path), hname)))
            except KeyError:
                pass
        empty.visible = not items
        if key == "mgg" and items:
            studio.s.xmin, studio.s.xmax = max(0.0, m - max(0.3 * m, 5)), min(o.ecm, m + max(0.3 * m, 5))
        else:
            studio.s.xmin = studio.s.xmax = None
        studio.set_items(items)
    mass_pick.on_value_change(lambda: draw())
    hist_pick.on_value_change(lambda: draw())

    def compute_reach() -> None:
        files = state["files"]
        sig, bkg = {}, {}
        bkg_file = next((p for n, p in files.items() if not is_signal(n)), None)
        for name, path in files.items():
            mass = state["sample_mass"].get(name)
            if not is_signal(name) or mass is None:
                continue
            try:
                h = plotting.read_hist(Path(path), f"mgg_m{mass_key(mass)}")
                sig[mass] = (h.centers, h.counts)
                if bkg_file:
                    hb = plotting.read_hist(Path(bkg_file), f"mgg_m{mass_key(mass)}")
                    bkg[mass] = (hb.centers, hb.counts)
            except KeyError:
                continue
        rows = alp.reach_table(sig, bkg or None)
        state["reach"] = rows
        reach.rows = [{"mass": f"{r['mass']:g}", "window": f"{r['window'][0]:.2f}–{r['window'][1]:.2f}",
                       "s": f"{r['s']:.4g}", "b": f"{r['b']:.4g}", "z": f"{r['z']:.3g}",
                       "c": f"{r['coupling_ratio']:.3g}"} for r in rows]
        reach.update()
        if rows:
            with theme.mpl_context():
                fig = reach_plot.figure
                fig.clear()
                fig.set_facecolor(theme.PANEL)
                ax = fig.add_subplot(111)
                ms = [r["mass"] for r in rows]
                cs = [r["coupling_ratio"] for r in rows]
                ax.plot(ms, cs, "-o", color=theme.CYAN, linewidth=1.6, markersize=5)
                ax.fill_between(ms, cs, max(cs) * 3, color=theme.CYAN, alpha=0.08)
                ax.set_yscale("log")
                ax.set_xlabel("$m_a$ [GeV]")
                ax.set_ylabel("$C_{\\gamma\\gamma}\\,/\\,C_{gen}$ reach (95% CL)")
                ax.set_title("Expected exclusion reach (shaded: excluded)", loc="left", fontsize=11)
                fig.tight_layout()
                reach_plot.update()
            reach_plot.visible = True

    def reach_csv() -> str:
        lines = ["mass_gev,window_lo,window_hi,signal,background,z_generated,coupling_reach_ratio"]
        for r in state.get("reach", []):
            lines.append(f"{r['mass']},{r['window'][0]:.4f},{r['window'][1]:.4f},{r['s']:.6g},{r['b']:.6g},"
                         f"{r['z']:.6g},{r['coupling_ratio']:.6g}")
        return "\n".join(lines) + "\n"

    async def run() -> None:
        picked, masses, _ = chosen()
        if not picked:
            ui.notify("Pick samples first (they must be ready in the Generate panel).", type="warning")
            return
        if not await require_link():
            return
        run_btn.disable()
        progress.visible = True
        log.clear()
        log_box.open()
        workdir = f"{settings.remote_workdir}/alp"
        started = time.time()
        try:
            phase.text = "Uploading script"
            if not await guarded(log, remote.upload_text(f"{workdir}/histmaker_alp.py", script_text())):
                return
            phase.text = "Running fccanalysis on lxplus"
            code = await remote.stream("fccanalysis run histmaker_alp.py", log.push, key4hep=True, cwd=workdir)
            if code != 0:
                phase.text = f"fccanalysis failed (exit {code}). See the run log."
                return
            phase.text = "Retrieving results"
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            files = {}
            for name in picked:
                local = results_dir("alp", stamp, f"{name}.root")
                if await guarded(log, remote.download(f"{workdir}/{alp.OUTPUT_DIR}/{name}.root", local)):
                    files[name] = str(local)
            state["files"], state["sample_mass"] = files, picked
            mass_pick.options = masses
            mass_pick.value = masses[0] if masses else None
            mass_pick.update()
            draw()
            compute_reach()
            phase.text = f"Done in {time.time() - started:.0f} s."
            ui.notify("ALP analysis complete", type="positive")
        finally:
            run_btn.enable()
            progress.visible = False
    run_btn.on_click(run)

    state["sample_mass"] = {}
    ctx.reload_alp = reload
    reload()
