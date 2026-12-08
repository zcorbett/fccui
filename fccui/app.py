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
from fccui.history import History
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
        lab = theme.label(label)
        if any(ch in label for ch in "ΓσμΣ"):  # keep Greek letters lower-case
            lab.style("text-transform: none")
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
        with ui.tabs().props("vertical inline-label no-caps indicator-color=transparent").classes("w-full") as tabs:
            t_connect = ui.tab("Connect", icon="hub")
            t_term = ui.tab("Terminal", icon="terminal")
            t_samples = ui.tab("Samples", icon="blur_on")
            t_zmumu = ui.tab("Z → μμ", icon="insights")
            t_files = ui.tab("Files", icon="folder_open")
        ui.separator().classes("my-6 opacity-20")
        theme.label("Session").classes("px-6 mb-2")
        info = ui.html("").classes("side-info px-6")

        def update_info() -> None:
            info.set_content(
                f"user&nbsp;&nbsp;&nbsp;<b>{settings.username or '—'}</b><br>"
                f"host&nbsp;&nbsp;&nbsp;<b>{settings.host}</b><br>"
                f"stack&nbsp;&nbsp;<b>{settings.key4hep_release or 'latest'}</b><br>"
                f"prod&nbsp;&nbsp;&nbsp;<b>{settings.prod_tag.strip('/').split('/')[1] if settings.prod_tag.count('/') >= 2 else settings.prod_tag}</b><br>"
                f"work&nbsp;&nbsp;&nbsp;<b>~/{settings.remote_workdir}</b>")
        update_info()
        ui.timer(3.0, update_info)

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
        with ui.tab_panel(t_files):
            files_panel()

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

Start with a small **fraction** (0.001) so a run takes a minute or two.
""")
    results_dir = lambda: Path(settings.local_results).expanduser() / "zmumu"  # noqa: E731
    history = lambda: History(results_dir())  # noqa: E731
    current: dict[str, Path | None] = {"file": None}

    with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
        with theme.card().classes("shrink-0").style("width: 340px"):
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
                which = ui.select(["zmumu_m", "zmumu_p", "muons_p", "muons_n"], value="zmumu_m").classes("w-36")
                fit_sw = ui.switch("fit", value=True)
                logy = ui.switch("log y")
            with ui.row().classes("w-full gap-8 my-1"):
                s_entries = stat("Entries")
                s_mass = stat("m(Z) fit", "GeV")
                s_width = stat("Γ fit", "GeV")
                s_sigma = stat("σ resolution", "GeV")
            fit_detail = ui.label("").classes("mono text-xs text-[var(--muted)]")
            with theme.mpl_context():
                plot = ui.matplotlib(figsize=(8, 4.0)).classes("w-full")
            empty = ui.label("No result yet. Press Run on lxplus, or pick a past run below.") \
                .classes("text-[var(--muted)] self-center my-6")
            path_label = ui.label("").classes("mono text-xs text-[var(--muted)]")

    with theme.card().classes("mt-4"):
        theme.label("Run history")
        hist_table = ui.table(
            columns=[
                {"name": "time", "label": "When", "field": "time", "align": "left"},
                {"name": "sample", "label": "Sample", "field": "sample", "align": "left"},
                {"name": "fraction", "label": "Fraction", "field": "fraction"},
                {"name": "entries", "label": "Entries", "field": "entries"},
                {"name": "mass", "label": "m(Z) [GeV]", "field": "mass"},
                {"name": "secs", "label": "Run time", "field": "secs"},
            ],
            rows=[], row_key="file", pagination=5,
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
                         "mass": f"{r['mass']:.3f}" if r.get("mass") else "—", "secs": f"{r['secs']:.0f} s"})
        hist_table.rows = rows
        hist_table.update()

    def show(path: Path | None) -> None:
        current["file"] = path
        if path is None or not path.exists():
            plot.visible, empty.visible = False, True
            return
        try:
            h = plotting.read_hist(path, which.value)
        except KeyError:
            ui.notify(f"Histogram {which.value} not in {path.name}", type="warning")
            return
        fit = plotting.fit_peak(h) if (h.name == "zmumu_m" and fit_sw.value) else None
        with theme.mpl_context():
            fig = plot.figure
            fig.clear()
            fig.set_facecolor(theme.PANEL)
            ax = fig.add_subplot(111)
            plotting.draw(h, ax, logy=logy.value)
            if fit:
                plotting.draw_fit(fit, ax, color=theme.AMBER)
            fig.tight_layout()
            plot.update()
        plot.visible, empty.visible = True, False
        s_entries.text = f"{int(h.entries):,}"
        s_mass.text = f"{fit.mass:.3f}" if fit else "—"
        s_width.text = f"{fit.width:.2f}" if fit else "—"
        s_sigma.text = f"{fit.sigma:.2f}" if fit else "—"
        fit_detail.text = (f"fit {fit.window[0]:.0f}–{fit.window[1]:.0f} GeV · m = {fit.mass:.3f} ± {fit.mass_err:.3f}"
                           f" · Γ = {fit.width:.2f} ± {fit.width_err:.2f} · σ = {fit.sigma:.2f} ± {fit.sigma_err:.2f}"
                           f" · χ²/ndf = {fit.chi2_ndf:.2f}") if fit else ""
        path_label.text = str(path)

    def latest() -> Path | None:
        runs = history().load()
        return Path(runs[0]["file"]) if runs else None

    which.on_value_change(lambda: show(current["file"]))
    logy.on_value_change(lambda: show(current["file"]))
    fit_sw.on_value_change(lambda: show(current["file"]))
    hist_table.on("row-click", lambda e: show(Path(e.args[1]["file"])))

    async def run_analysis() -> None:
        if not await remote.is_connected():
            ui.notify("No lxplus link. Log in on the Connect panel first.", type="warning")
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
            local = results_dir() / "runs" / f"{stamp}_{opts.sample}.root"
            step("Retrieving results")
            if not await guarded(log, remote.download(f"{workdir}/{OUTPUT_DIR}/{opts.sample}.root", local)):
                return
            secs = time.time() - started
            h = plotting.read_hist(local, "zmumu_m")
            fit = plotting.fit_peak(h)
            history().add({"time": datetime.now().strftime("%d %b %H:%M"), "sample": opts.sample,
                           "fraction": opts.fraction, "entries": int(h.entries),
                           "mass": fit.mass if fit else None, "secs": secs, "file": str(local)})
            phase.text = f"Done in {secs:.0f} s."
            log.push(f"✔ complete in {secs:.0f} s → {local}")
            which.value = "zmumu_m"
            refresh_history()
            show(local)
            ui.notify("Analysis complete", type="positive")
        finally:
            ticker.cancel()
            run_btn.enable()
            progress.visible = False
    run_btn.on_click(run_analysis)

    refresh_history()
    show(latest())


# --------------------------------------------------------------------------
# Files
# --------------------------------------------------------------------------
TEXT_SUFFIXES = {".py", ".txt", ".log", ".json", ".yaml", ".yml", ".sh", ".h", ".cc", ".cpp", ".md", ".cfg"}


def files_panel() -> None:
    page_title("Files", "What the console has written on lxplus.")
    explain("What's in here?", """
Everything the console runs on lxplus happens inside your work folder
(`~/fccui-work` unless you changed it). Each analysis gets a sub-folder with its
generated script and an `outputs/` folder with the ROOT files FCCAnalyses wrote.

Click a file to preview it. Text files open right here. ROOT files are copied
to this computer and you can draw any histogram inside them.
""")
    with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
        with theme.card().classes("shrink-0").style("width: 56%"):
            with ui.row().classes("w-full items-center"):
                theme.label("Work folder")
                ui.space()
                refresh_btn = theme.button("Refresh", "refresh", primary=False)
            table = ui.table(
                columns=[
                    {"name": "path", "label": "File", "field": "path", "align": "left", "sortable": True},
                    {"name": "size", "label": "Size", "field": "size_h"},
                    {"name": "modified", "label": "Modified", "field": "modified", "sortable": True},
                ],
                rows=[], row_key="path", pagination=12,
            ).props("dark flat dense").classes("w-full mono hud-table clickable")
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
            with theme.mpl_context():
                plot = ui.matplotlib(figsize=(7, 3.8)).classes("w-full")
            plot.visible = False
            where = ui.label("").classes("mono text-xs text-[var(--muted)]")

    state: dict[str, Path | str | None] = {"remote": None, "local": None}

    def human(n: int) -> str:
        for unit in ("B", "kB", "MB", "GB"):
            if n < 1024:
                return f"{n:.0f} {unit}"
            n /= 1024
        return f"{n:.1f} TB"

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
        if not name or not state["local"]:
            return
        h = plotting.read_hist(Path(state["local"]), name)
        with theme.mpl_context():
            fig = plot.figure
            fig.clear()
            fig.set_facecolor(theme.PANEL)
            plotting.draw(h, fig.add_subplot(111))
            fig.tight_layout()
            plot.update()
        plot.visible = True
    hist_pick.on_value_change(lambda e: draw(e.value))

    async def open_file(row: dict) -> None:
        rel = row["path"]
        remote_path = f"{settings.remote_workdir}/{rel}"
        state["remote"] = remote_path
        title.text = rel
        text_view.visible = plot.visible = hist_pick.visible = dl_btn.visible = False
        suffix = Path(rel).suffix.lower()
        try:
            if suffix in TEXT_SUFFIXES:
                text_view.set_content(await remote.read_text(remote_path))
                text_view.props(f"language={'python' if suffix == '.py' else 'text'}")
                text_view.visible = dl_btn.visible = True
                where.text = f"lxplus:~/{remote_path}"
            elif suffix == ".root":
                local = Path(settings.local_results).expanduser() / "files" / rel
                await remote.download(remote_path, local)
                state["local"] = local
                names = plotting.list_hists(local)
                where.text = f"copied to {local}"
                if names:
                    hist_pick.options = names
                    hist_pick.visible = True
                    first = "zmumu_m" if "zmumu_m" in names else names[0]
                    hist_pick.value = first
                    hist_pick.update()
                    draw(first)
                else:
                    ui.notify("No 1D histograms in this file (it may be an event tree).", type="info")
            else:
                dl_btn.visible = True
                where.text = f"lxplus:~/{remote_path}"
        except RemoteError as e:
            ui.notify(f"Could not open {rel}: {e}", type="negative", multi_line=True)

    async def save_copy() -> None:
        if not state["remote"]:
            return
        rel = str(state["remote"]).split("/", 1)[-1]
        local = Path(settings.local_results).expanduser() / "files" / rel
        await guarded_notify(remote.download(str(state["remote"]), local))
        where.text = f"copied to {local}"
    dl_btn.on_click(save_copy)

    table.on("row-click", lambda e: open_file(e.args[1]))


async def guarded_notify(coro) -> None:
    try:
        await coro
        ui.notify("Saved", type="positive")
    except RemoteError as e:
        ui.notify(str(e), type="negative", multi_line=True)


def main() -> None:
    ui.run(title="FCC-ee Analysis Console", port=8080, reload=False, show=False, dark=True)
