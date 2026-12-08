"""The web UI. Start it with `python main.py` and open http://localhost:8080.

NiceGUI turns Python calls like ui.button(...) into a web page, and runs the
Python functions you attach to buttons when they are clicked.
"""
from __future__ import annotations

import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from nicegui import ui

from fccui import plotting
from fccui.analyses.zmumu import OUTPUT_DIR, ZmumuOptions, histmaker_script
from fccui.config import Settings
from fccui.remote import Remote, RemoteError

settings = Settings.load()
remote = Remote(settings)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def explain(title: str, text: str) -> None:
    """A collapsible 'what is this?' box, so the UI teaches as you use it."""
    with ui.expansion(title, icon="school").classes("w-full bg-blue-50 rounded"):
        ui.markdown(text)


async def guarded(log: ui.log, coro) -> bool:
    try:
        await coro
        return True
    except RemoteError as e:
        log.push(f"ERROR: {e}")
        ui.notify("Command failed on lxplus. See the log.", type="negative")
        return False


# --------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------
@ui.page("/")
def index() -> None:
    with ui.header().classes("items-center bg-slate-800"):
        ui.label("FCC-ee analysis").classes("text-lg font-semibold")
        ui.space()
        status = ui.badge("checking…", color="grey")

    async def refresh_status() -> None:
        ok = await remote.is_connected()
        status.text = f"connected to {settings.host}" if ok else "not connected"
        status.props(f"color={'positive' if ok else 'negative'}")

    ui.timer(5.0, refresh_status)

    with ui.tabs().classes("w-full") as tabs:
        t_connect = ui.tab("1. Connect", icon="lan")
        t_samples = ui.tab("2. Samples", icon="inventory_2")
        t_zmumu = ui.tab("3. Z → μμ", icon="show_chart")
    with ui.tab_panels(tabs, value=t_connect).classes("w-full max-w-5xl mx-auto"):
        with ui.tab_panel(t_connect):
            connect_panel(refresh_status)
        with ui.tab_panel(t_samples):
            samples_panel()
        with ui.tab_panel(t_zmumu):
            zmumu_panel()


# --------------------------------------------------------------------------
# 1. Connect
# --------------------------------------------------------------------------
def connect_panel(refresh_status) -> None:
    explain("What happens here?", """
The heavy FCC software (Key4hep, ROOT, EDM4hep) lives on **lxplus**, CERN's
shared Linux login machines, where it is installed on **CVMFS**, a read-only
software filesystem mounted at `/cvmfs`. This app stays on your computer and
sends commands to lxplus over **SSH**.

You log in **once** in a WSL terminal with the command below. It asks for
your CERN password (and 2FA if your account needs it), then keeps the
connection open in the background for 10 hours. The app reuses it, so it
never sees or stores your password.
""")
    with ui.card().classes("w-full"):
        ui.label("Settings").classes("text-base font-semibold")
        with ui.row().classes("w-full"):
            ui.input("CERN username").bind_value(settings, "username").classes("w-48")
            ui.input("Host").bind_value(settings, "host").classes("w-48")
            ui.input("Key4hep release").bind_value(settings, "key4hep_release").classes("w-40") \
                .tooltip("Date-stamped Key4hep release. 2024-03-10 reads the winter2023 samples.")
            ui.input("Work folder on lxplus (under ~)").bind_value(settings, "remote_workdir").classes("w-56")
        with ui.row().classes("w-full"):
            ui.input("Production tag").bind_value(settings, "prod_tag").classes("w-64")
            ui.input("Process dictionary").bind_value(settings, "proc_dict").classes("w-80")
            ui.input("Results folder on this computer").bind_value(settings, "local_results").classes("w-80")

        def save() -> None:
            settings.save()
            login_code.set_content(remote.login_command())
            ui.notify("Settings saved")
        ui.button("Save settings", on_click=save, icon="save")

    with ui.card().classes("w-full"):
        ui.label("Log in to lxplus (run this once in your WSL terminal)").classes("font-semibold")
        login_code = ui.code(remote.login_command(), language="bash").classes("w-full")
        with ui.row():
            ui.button("I've logged in, check", on_click=refresh_status, icon="refresh")

            async def logout() -> None:
                await remote.disconnect()
                await refresh_status()
            ui.button("Disconnect", on_click=logout, icon="logout", color="grey")

    with ui.card().classes("w-full"):
        ui.label("Try a command on lxplus").classes("font-semibold")
        explain("Ideas to try", """
* `hostname`: which lxplus machine you landed on.
* `which fccanalysis k4run ddsim` with **Load Key4hep** on: shows the FCC tools
  exist once the stack is loaded. `fccanalysis` runs analyses, `k4run` runs
  processing jobs (Gaudi), `ddsim` runs the full Geant4 detector simulation.
* `echo $KEY4HEP_STACK`: which Key4hep build is loaded.
""")
        with ui.row().classes("w-full items-center"):
            cmd = ui.input("Command", value="hostname").classes("flex-grow")
            use_k4 = ui.switch("Load Key4hep", value=False)
            run_btn = ui.button("Run", icon="play_arrow")
        log = ui.log(max_lines=500).classes("w-full h-64 font-mono text-xs")

        async def run_cmd() -> None:
            run_btn.disable()
            log.push(f"$ {cmd.value}")
            code = await remote.stream(cmd.value, log.push, key4hep=use_k4.value)
            log.push(f"[exit code {code}]")
            run_btn.enable()
        run_btn.on_click(run_cmd)


# --------------------------------------------------------------------------
# 2. Samples
# --------------------------------------------------------------------------
def samples_panel() -> None:
    explain("Where do events come from?", """
FCC-ee physics events are produced centrally in **campaigns** (for example
`winter2023`) for a given **detector concept** (for example `IDEA`).

* An event generator (Pythia8 `p8_…`, Whizard `wzp6_…`, …) makes the
  particles from the e⁺e⁻ collision.
* **Delphes** then fakes the detector response quickly with resolutions and
  efficiencies. (**ddsim** would do the full, slow Geant4 simulation instead.)
* The result is stored as **EDM4hep**, the common event data format: ROOT
  files with collections such as `ReconstructedParticles`, `Muon`, `Jet`.

Sample names read like `p8_ee_Zmumu_ecm91` = Pythia8, e⁺e⁻ → Z → μμ, at a
centre-of-mass energy of 91 GeV. This list comes from FCCAnalyses' catalogue
for the production tag set on the Connect tab.
""")
    with ui.row().classes("w-full items-center"):
        search = ui.input("Filter", placeholder="e.g. Zmumu or ecm240").classes("w-64")
        btn = ui.button("Load sample list", icon="download")
        count = ui.label("")
    table = ui.table(columns=[{"name": "s", "label": "Sample", "field": "s", "align": "left"}],
                     rows=[], pagination=20).classes("w-full")
    table.bind_filter_from(search, "value")

    async def load() -> None:
        btn.props("loading")
        try:
            names = await remote.list_samples()
            table.rows = [{"s": n} for n in names]
            table.update()
            count.text = f"{len(names)} samples"
        except RemoteError as e:
            ui.notify(f"Could not list samples: {e}", type="negative", multi_line=True)
        btn.props(remove="loading")
    btn.on_click(load)


# --------------------------------------------------------------------------
# 3. Z -> mu mu
# --------------------------------------------------------------------------
def zmumu_panel() -> None:
    opts = ZmumuOptions()
    explain("What does this analysis do?", """
**Physics.** A Z boson decaying to μ⁺μ⁻: add up the two muons' four-momenta and
the invariant mass of the pair peaks at the Z mass, about 91.2 GeV.

**Software.** Pressing *Run* does what you would do by hand:

1. Writes a **histmaker** script (preview below) and copies it to lxplus.
2. On lxplus: loads Key4hep and runs `fccanalysis run histmaker_zmumu.py`.
   FCCAnalyses finds the sample's EDM4hep files on EOS (CERN's disk storage),
   loops over the events with ROOT's RDataFrame, applies your selection and
   fills histograms.
3. Copies the output ROOT file back here and draws it with Python
   (`uproot` + `matplotlib`, no ROOT needed on your side).

Start with a small **fraction** (0.001) so a run takes a minute or two.
""")
    with ui.card().classes("w-full"):
        with ui.row().classes("w-full"):
            ui.input("Sample").bind_value(opts, "sample").classes("w-64")
            ui.number("Fraction of events", min=1e-5, max=1, step=0.001, format="%.4f") \
                .bind_value(opts, "fraction").classes("w-40")
            ui.number("Min muon p [GeV]", min=0, step=1).bind_value(opts, "min_muon_p").classes("w-40")
            ui.number("CPU cores", min=1, max=8, step=1, format="%d").bind_value(opts, "n_cpus").classes("w-28")
        with ui.row().classes("w-full"):
            ui.number("Mass min [GeV]").bind_value(opts, "mass_min").classes("w-32")
            ui.number("Mass max [GeV]").bind_value(opts, "mass_max").classes("w-32")
            ui.number("Bins", format="%d").bind_value(opts, "mass_bins").classes("w-28")
        with ui.row():
            run_btn = ui.button("Run on lxplus", icon="rocket_launch")
            load_btn = ui.button("Show last result", icon="history", color="grey")
            preview_btn = ui.button("Preview script", icon="description", color="grey")
        progress = ui.linear_progress(show_value=False).props("indeterminate").classes("w-full")
        progress.visible = False

    with ui.expansion("Analysis script", icon="code").classes("w-full") as script_box:
        script_view = ui.code("", language="python").classes("w-full")

    log = ui.log(max_lines=2000).classes("w-full h-64 font-mono text-xs")

    with ui.card().classes("w-full"):
        with ui.row().classes("w-full items-center"):
            ui.label("Result").classes("font-semibold")
            ui.space()
            which = ui.select(["zmumu_m", "zmumu_p", "muons_p", "muons_n"], value="zmumu_m").classes("w-40")
            logy = ui.switch("log y")
        summary = ui.markdown("")
        plot = ui.matplotlib(figsize=(8, 4.5)).classes("w-full")

    def script_text() -> str:
        opts.mass_bins, opts.n_cpus = int(opts.mass_bins), int(opts.n_cpus)
        return histmaker_script(opts, settings.prod_tag, settings.proc_dict)

    def preview() -> None:
        script_view.set_content(script_text())
        script_box.open()
    preview_btn.on_click(preview)

    def local_file() -> Path:
        return Path(settings.local_results).expanduser() / "zmumu" / f"{opts.sample}.root"

    def show(path: Path) -> None:
        if not path.exists():
            ui.notify(f"No result yet at {path}", type="warning")
            return
        try:
            h = plotting.read_hist(path, which.value)
        except KeyError:
            ui.notify(f"Histogram {which.value} not in {path.name}", type="warning")
            return
        fig = plot.figure
        fig.clear()
        ax = fig.add_subplot(111)
        plotting.draw(h, ax, logy=logy.value)
        fig.tight_layout()
        plot.update()
        s = plotting.peak_summary(h)
        if h.name == "zmumu_m" and "peak" in s:
            summary.set_content(
                f"**{int(s['entries']):,}** muon pairs · peak at **{s['peak']:.2f} GeV** · "
                f"mean {s['mean_in_window']:.2f} GeV, RMS {s['rms_in_window']:.2f} GeV "
                f"(between {s['window'][0]:.0f} and {s['window'][1]:.0f} GeV) · file `{path}`")
        else:
            summary.set_content(f"**{int(s['entries']):,}** entries · file `{path}`")

    which.on_value_change(lambda: show(local_file()))
    logy.on_value_change(lambda: show(local_file()))
    load_btn.on_click(lambda: show(local_file()))

    async def run_analysis() -> None:
        if not await remote.is_connected():
            ui.notify("Not connected to lxplus. Log in on the Connect tab first.", type="warning")
            return
        run_btn.disable()
        progress.visible = True
        log.clear()
        workdir = f"{settings.remote_workdir}/zmumu"
        text = script_text()
        script_view.set_content(text)
        started = time.time()
        try:
            log.push(f"Copying histmaker_zmumu.py to lxplus:~/{workdir}/")
            if not await guarded(log, remote.upload_text(f"{workdir}/histmaker_zmumu.py", text)):
                return
            log.push(f"Loading Key4hep {settings.key4hep_release} and running fccanalysis…")
            code = await remote.stream("fccanalysis run histmaker_zmumu.py", log.push,
                                       key4hep=True, cwd=workdir)
            if code != 0:
                log.push(f"fccanalysis failed (exit code {code}).")
                ui.notify("The analysis failed on lxplus. The end of the log says why.", type="negative")
                return
            remote_out = f"{workdir}/{OUTPUT_DIR}/{opts.sample}.root"
            log.push(f"Copying {remote_out} back…")
            if not await guarded(log, remote.download(remote_out, local_file())):
                return
            log.push(f"Done in {time.time() - started:.0f} s. Saved to {local_file()}")
            which.value = "zmumu_m"
            show(local_file())
        finally:
            run_btn.enable()
            progress.visible = False
    run_btn.on_click(run_analysis)


def main() -> None:
    ui.run(title="FCC-ee analysis", port=8080, reload=False, show=False)

