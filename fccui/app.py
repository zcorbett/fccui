"""The web UI. Start it with `python main.py` and open http://localhost:8080.

NiceGUI turns Python calls like ui.button(...) into a web page, and runs the
Python functions you attach to buttons when they are clicked.
"""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from nicegui import ui

from fccui import plotting, theme
from fccui.analyses.zmumu import OUTPUT_DIR, ZmumuOptions, histmaker_script
from fccui.config import Settings
from fccui.remote import Remote, RemoteError
from fccui.terminal import PtySession, local_argv, lxplus_argv

settings = Settings.load()
remote = Remote(settings)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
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
        theme.label(label)
        with ui.row().classes("items-baseline gap-0"):
            value = ui.label("—").classes("stat-value")
            ui.label(unit).classes("stat-unit")
    return value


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
    theme.apply()

    with ui.header().classes("hud-header items-center px-6 py-3 gap-4"):
        ring = ui.element("div").classes("ring wait")
        with ui.column().classes("gap-0"):
            ui.label("FCC-ee · Analysis Console").classes("hud-title text-base text-[var(--cyan)]")
            status = ui.label("establishing link…").classes("mono text-xs text-[var(--muted)]")
        ui.space()
        clock = ui.label().classes("mono text-sm text-[var(--muted)]")

    async def refresh_status() -> None:
        ok = await remote.is_connected()
        ring.classes(replace="ring " + ("ok" if ok else "off"))
        status.text = (f"LINK ACTIVE · {settings.target}" if ok
                       else "NO LINK · log in on the Connect panel")

    ui.timer(5.0, refresh_status)
    ui.timer(1.0, lambda: clock.set_text(datetime.now().strftime("%a %d %b · %H:%M:%S")))

    with ui.left_drawer(value=True, fixed=True).classes("hud-drawer pt-6").props("width=230"):
        theme.label("Modules").classes("px-6 mb-2")
        with ui.tabs().props("vertical dense no-caps").classes("w-full") as tabs:
            t_connect = ui.tab("Connect", icon="hub")
            t_term = ui.tab("Terminal", icon="terminal")
            t_samples = ui.tab("Samples", icon="blur_on")
            t_zmumu = ui.tab("Z → μμ", icon="insights")

    with ui.tab_panels(tabs, value=t_connect).props("animated transition-prev=fade transition-next=fade") \
            .classes("w-full max-w-6xl mx-auto"):
        with ui.tab_panel(t_connect):
            connect_panel(refresh_status)
        with ui.tab_panel(t_term):
            open_terminal = terminal_panel()
        with ui.tab_panel(t_samples):
            samples_panel()
        with ui.tab_panel(t_zmumu):
            zmumu_panel()

    # The terminal starts the first time its panel is shown (xterm.js needs to be visible).
    tabs.on_value_change(lambda e: open_terminal() if e.value == "Terminal" else None)


# --------------------------------------------------------------------------
# Connect
# --------------------------------------------------------------------------
def connect_panel(refresh_status) -> None:
    page_title("Connect", "Link this console to lxplus, where the FCC software runs.")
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
    with theme.card():
        theme.label("Configuration")
        with ui.grid(columns=4).classes("w-full gap-3"):
            ui.input("CERN username").bind_value(settings, "username")
            ui.input("Host").bind_value(settings, "host")
            ui.input("Key4hep release").bind_value(settings, "key4hep_release") \
                .tooltip("Date-stamped Key4hep release. 2024-03-10 reads the winter2023 samples.")
            ui.input("Work folder on lxplus (under ~)").bind_value(settings, "remote_workdir")
            ui.input("Production tag").bind_value(settings, "prod_tag")
            ui.input("Process dictionary").bind_value(settings, "proc_dict").classes("col-span-2")
            ui.input("Results folder here").bind_value(settings, "local_results")

        def save() -> None:
            settings.save()
            login_code.set_content(remote.login_command())
            ui.notify("Configuration saved", type="positive")
        theme.button("Save", "save", save)

    with theme.card():
        theme.label("Authenticate · run once in your WSL terminal")
        login_code = ui.code(remote.login_command(), language="bash").classes("w-full")
        with ui.row():
            theme.button("Check link", "radar", refresh_status)

            async def logout() -> None:
                await remote.disconnect()
                await refresh_status()
            theme.button("Disconnect", "link_off", logout, primary=False)

    with theme.card():
        theme.label("Quick command")
        with ui.row().classes("w-full items-center"):
            cmd = ui.input("Command", value="hostname").classes("flex-grow mono")
            use_k4 = ui.switch("Load Key4hep", value=False)
            run_btn = theme.button("Execute", "bolt")
        log = ui.log(max_lines=500).classes("w-full h-48 hud-log")
        ui.label("For anything interactive (cd, vim, root, …) use the Terminal panel.") \
            .classes("text-xs text-[var(--muted)]")

        async def run_cmd() -> None:
            run_btn.disable()
            log.push(f"$ {cmd.value}")
            code = await remote.stream(cmd.value, log.push, key4hep=use_k4.value)
            log.push(f"[exit code {code}]")
            run_btn.enable()
        run_btn.on_click(run_cmd)
        cmd.on("keydown.enter", run_cmd)


# --------------------------------------------------------------------------
# Terminal
# --------------------------------------------------------------------------
def terminal_panel():
    page_title("Terminal", "A full shell: everything you'd type in WSL, inside the console.")
    explain("Handy first commands on lxplus", """
* `source /cvmfs/sw.hsf.org/key4hep/setup.sh -r 2024-03-10` loads the FCC software
  (Key4hep). After that `fccanalysis`, `k4run`, `ddsim` and `root` all work.
  The **Load Key4hep** button types it for you.
* `ls ~/fccui-work/zmumu` shows the scripts and outputs this app made.
* `ls /eos/experiment/fcc/ee/` is where the central FCC-ee samples live.
* Copy with Ctrl+Shift+C, paste with Ctrl+Shift+V. `exit` closes the session.
""")
    with ui.row().classes("items-center w-full"):
        where = ui.toggle({"lxplus": "lxplus", "local": "This computer (WSL)"}, value="lxplus") \
            .props("color=dark text-color=cyan toggle-color=cyan toggle-text-color=black")
        ui.space()
        reconnect = theme.button("Reconnect", "restart_alt")
        k4 = theme.button("Load Key4hep", "rocket", primary=False)

    term = ui.xterm({
        "cursorBlink": True, "fontFamily": "'JetBrains Mono', monospace", "fontSize": 13,
        "theme": {"background": "#02050a", "foreground": "#cfe9f5", "cursor": theme.CYAN,
                  "selectionBackground": "#1c7c9966", "cyan": theme.CYAN, "brightCyan": "#9ff4ff"},
    }).classes("w-full hud-term").style("height: 62vh")

    session: dict[str, PtySession | None] = {"s": None}

    async def start() -> None:
        if session["s"]:
            session["s"].close()
            session["s"] = None
        if where.value == "lxplus" and not await remote.is_connected():
            term.writeln("\x1b[31mNo lxplus link. Log in on the Connect panel, then press Reconnect.\x1b[0m")
            return
        argv = lxplus_argv(remote) if where.value == "lxplus" else local_argv()
        s = PtySession(term, argv)
        try:
            await term.fit()
            rows, cols = await term.get_rows(), await term.get_columns()
        except TimeoutError:
            rows, cols = 30, 120
        s.start(rows=rows or 30, cols=cols or 120)
        session["s"] = s
        term.writeln(f"\x1b[36m▸ session opened: {where.value}\x1b[0m")

    def send(data: str) -> None:
        if session["s"]:
            session["s"].send(data)

    def resize(rows: int, cols: int) -> None:
        if session["s"]:
            session["s"].resize(rows, cols)

    term.on_data(lambda e: send(e.data))
    term.on_resize(lambda e: resize(e.rows, e.cols))
    reconnect.on_click(start)
    where.on_value_change(start)
    k4.on_click(lambda: send(remote.key4hep_prefix().replace(" > /dev/null", "") + "\n"))
    ui.context.client.on_disconnect(lambda: session["s"] and session["s"].close())

    async def open_if_needed() -> None:
        if session["s"] is None:
            await start()
    return open_if_needed


# --------------------------------------------------------------------------
# Samples
# --------------------------------------------------------------------------
def samples_panel() -> None:
    page_title("Samples", "Centrally produced FCC-ee event samples.")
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
centre-of-mass energy of 91 GeV.
""")
    with theme.card():
        with ui.row().classes("w-full items-center"):
            search = ui.input("Filter", placeholder="e.g. Zmumu or ecm240").classes("w-72")
            btn = theme.button("Scan catalogue", "travel_explore")
            ui.space()
            count = ui.label("").classes("stat-value text-base")
        table = ui.table(columns=[{"name": "s", "label": "Sample", "field": "s", "align": "left"}],
                         rows=[], pagination=15).props("dark flat").classes("w-full mono")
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
# Z -> mu mu
# --------------------------------------------------------------------------
def zmumu_panel() -> None:
    opts = ZmumuOptions()
    page_title("Z → μμ", "Reconstruct the Z boson from muon pairs.")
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
    with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
        with theme.card().classes("shrink-0").style("width: 360px"):
            theme.label("Parameters")
            ui.input("Sample").bind_value(opts, "sample").classes("w-full mono")
            with ui.grid(columns=2).classes("w-full gap-3"):
                ui.number("Fraction", min=1e-5, max=1, step=0.001, format="%.4f").bind_value(opts, "fraction")
                ui.number("Min muon p [GeV]", min=0, step=1).bind_value(opts, "min_muon_p")
                ui.number("Mass min [GeV]").bind_value(opts, "mass_min")
                ui.number("Mass max [GeV]").bind_value(opts, "mass_max")
                ui.number("Bins", format="%d").bind_value(opts, "mass_bins")
                ui.number("CPU cores", min=1, max=8, step=1, format="%d").bind_value(opts, "n_cpus")
            run_btn = theme.button("Run on lxplus", "rocket_launch").classes("w-full mt-2")
            with ui.row().classes("w-full"):
                load_btn = theme.button("Last result", "history", primary=False).classes("flex-grow")
                preview_btn = theme.button("Script", "code", primary=False).classes("flex-grow")
            progress = ui.linear_progress(show_value=False).props("indeterminate color=cyan").classes("w-full")
            progress.visible = False

        with theme.card().classes("flex-grow"):
            with ui.row().classes("w-full items-center"):
                theme.label("Result")
                ui.space()
                which = ui.select(["zmumu_m", "zmumu_p", "muons_p", "muons_n"], value="zmumu_m").classes("w-40")
                logy = ui.switch("log y")
            with ui.row().classes("w-full gap-10 my-2"):
                s_pairs = stat("Entries")
                s_peak = stat("Peak", "GeV")
                s_mean = stat("Mean 86–96", "GeV")
                s_rms = stat("RMS 86–96", "GeV")
            with theme.mpl_context():
                plot = ui.matplotlib(figsize=(8, 4.2)).classes("w-full")
            path_label = ui.label("").classes("mono text-xs text-[var(--muted)]")

    with ui.expansion("Analysis script", icon="code").classes("w-full hud-explain mt-4") as script_box:
        script_view = ui.code("", language="python").classes("w-full")
    theme.label("Run log").classes("mt-4")
    log = ui.log(max_lines=2000).classes("w-full h-56 hud-log")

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
        with theme.mpl_context():
            fig = plot.figure
            fig.clear()
            fig.set_facecolor(theme.PANEL)
            ax = fig.add_subplot(111)
            plotting.draw(h, ax, logy=logy.value)
            fig.tight_layout()
            plot.update()
        s = plotting.peak_summary(h)
        s_pairs.text = f"{int(s['entries']):,}"
        is_mass = h.name == "zmumu_m" and "peak" in s
        s_peak.text = f"{s['peak']:.2f}" if is_mass else "—"
        s_mean.text = f"{s['mean_in_window']:.2f}" if is_mass else "—"
        s_rms.text = f"{s['rms_in_window']:.2f}" if is_mass else "—"
        path_label.text = str(path)

    which.on_value_change(lambda: show(local_file()))
    logy.on_value_change(lambda: show(local_file()))
    load_btn.on_click(lambda: show(local_file()))

    async def run_analysis() -> None:
        if not await remote.is_connected():
            ui.notify("No lxplus link. Log in on the Connect panel first.", type="warning")
            return
        run_btn.disable()
        progress.visible = True
        log.clear()
        workdir = f"{settings.remote_workdir}/zmumu"
        text = script_text()
        script_view.set_content(text)
        started = time.time()
        try:
            log.push(f"▸ uploading histmaker_zmumu.py → lxplus:~/{workdir}/")
            if not await guarded(log, remote.upload_text(f"{workdir}/histmaker_zmumu.py", text)):
                return
            log.push(f"▸ loading Key4hep {settings.key4hep_release}, running fccanalysis…")
            code = await remote.stream("fccanalysis run histmaker_zmumu.py", log.push,
                                       key4hep=True, cwd=workdir)
            if code != 0:
                log.push(f"✖ fccanalysis failed (exit code {code}).")
                ui.notify("The analysis failed on lxplus. The end of the log says why.", type="negative")
                return
            remote_out = f"{workdir}/{OUTPUT_DIR}/{opts.sample}.root"
            log.push(f"▸ retrieving {remote_out}")
            if not await guarded(log, remote.download(remote_out, local_file())):
                return
            log.push(f"✔ complete in {time.time() - started:.0f} s → {local_file()}")
            which.value = "zmumu_m"
            show(local_file())
            ui.notify("Analysis complete", type="positive")
        finally:
            run_btn.enable()
            progress.visible = False
    run_btn.on_click(run_analysis)


def main() -> None:
    ui.run(title="FCC-ee Analysis Console", port=8080, reload=False, show=False, dark=True)
