"""The web UI. Start it with `./run.sh` (or `python main.py`) and open http://localhost:8080.

NiceGUI turns Python calls like ui.button(...) into a web page, and runs the
Python functions you attach to buttons when they are clicked. Each panel lives
in fccui/panels/; shared pieces are in fccui/common.py.
"""
from __future__ import annotations

from datetime import datetime

import matplotlib
matplotlib.use("Agg")
from nicegui import ui

from fccui import __version__, theme
from fccui.common import explain, new_context, page_title, remote, require_link, settings
from fccui.panels.alp import alp_panel
from fccui.panels.builder import builder_panel
from fccui.panels.files import files_panel
from fccui.panels.generate import generate_panel
from fccui.panels.inspector import inspector_panel
from fccui.panels.jobs import jobs_panel
from fccui.panels.zmumu import zmumu_panel
from fccui.remote import RemoteError
from fccui.terminal import PtySession, local_argv, lxplus_argv

PANELS = [
    ("Connect", "hub"), ("Terminal", "terminal"), ("Samples", "blur_on"), ("Inspector", "biotech"),
    ("Z → μμ", "insights"), ("Builder", "construction"), ("Generate", "science"), ("ALP search", "flare"),
    ("Jobs", "dns"), ("Files", "folder_open"),
]


@ui.page("/")
def index() -> None:
    theme.apply()
    ctx = new_context()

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
            for name, icon in PANELS:
                ui.tab(name, icon=icon)
        ctx.tabs = tabs
        ui.separator().classes("my-6 opacity-20")
        theme.label("Session").classes("px-6 mb-2")
        info = ui.html("").classes("side-info px-6")

        def update_info() -> None:
            prod = settings.prod_tag.strip("/").split("/")
            info.set_content(
                f"user&nbsp;&nbsp;&nbsp;<b>{settings.username or '—'}</b><br>"
                f"host&nbsp;&nbsp;&nbsp;<b>{settings.host}</b><br>"
                f"stack&nbsp;&nbsp;<b>{settings.key4hep_release or 'latest'}</b><br>"
                f"prod&nbsp;&nbsp;&nbsp;<b>{prod[1] if len(prod) > 1 else settings.prod_tag}</b><br>"
                f"work&nbsp;&nbsp;&nbsp;<b>~/{settings.remote_workdir}</b><br><br>"
                f"console <b>v{__version__}</b>")
        update_info()
        ui.timer(3.0, update_info)

    with ui.tab_panels(tabs, value="Connect").props("animated transition-prev=fade transition-next=fade") \
            .classes("w-full max-w-7xl mx-auto"):
        with ui.tab_panel("Connect"):
            connect_panel(refresh_status)
        with ui.tab_panel("Terminal"):
            open_terminal = terminal_panel()
        with ui.tab_panel("Samples"):
            samples_panel(ctx)
        with ui.tab_panel("Inspector"):
            inspector_panel(ctx)
        with ui.tab_panel("Z → μμ"):
            zmumu_panel(ctx)
        with ui.tab_panel("Builder"):
            builder_panel(ctx)
        with ui.tab_panel("Generate"):
            generate_panel(ctx)
        with ui.tab_panel("ALP search"):
            alp_panel(ctx)
        with ui.tab_panel("Jobs"):
            jobs_panel(ctx)
        with ui.tab_panel("Files"):
            files_panel(ctx)

    # The terminal starts the first time its panel is shown (xterm.js needs to be visible).
    def on_tab(e) -> None:
        if e.value == "Terminal":
            return open_terminal()
        if e.value == "ALP search" and ctx.reload_alp:
            ctx.reload_alp()
    tabs.on_value_change(on_tab)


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
def samples_panel(ctx) -> None:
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
centre-of-mass energy of 91 GeV. Click a sample for its size and cross-section,
and to send it to the Inspector, the Z → μμ analysis or the Builder.
""")
    with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
        with theme.card().classes("shrink-0").style("width: 50%"):
            with ui.row().classes("w-full items-center"):
                search = ui.input("Filter", placeholder="e.g. Zmumu or ecm240").props("clearable").classes("w-56")
                energy = ui.select({"": "any energy", "ecm91": "91 GeV (Z pole)", "ecm160": "160 GeV (WW)",
                                    "ecm240": "240 GeV (ZH)", "ecm365": "365 GeV (tt̄)"}, value="",
                                   label="Energy").classes("w-40")
                btn = theme.button("Scan", "travel_explore")
                ui.space()
                count = ui.label("").classes("stat-value text-base")
            table = ui.table(columns=[{"name": "s", "label": "Sample", "field": "s", "align": "left", "sortable": True}],
                             rows=[], row_key="s", pagination=15).props("dark flat dense") \
                .classes("w-full mono hud-table clickable")
        with theme.card().classes("flex-grow min-w-0"):
            theme.label("Sample details")
            title = ui.label("Pick a sample on the left.").classes("mono text-lg text-[var(--cyan)]") \
                .style("overflow-wrap: anywhere")
            with ui.row().classes("w-full gap-8 my-2"):
                from fccui.common import stat
                s_files = stat("Files")
                s_events = stat("Events")
                s_xsec = stat("Cross-section", "pb")
            detail = ui.markdown("").classes("text-sm w-full").style("overflow-wrap: anywhere")
            with ui.row().classes("gap-2"):
                b_inspect = theme.button("Inspect", "biotech", primary=False)
                b_zmumu = theme.button("Use in Z → μμ", "insights", primary=False).props("no-caps")
                b_build = theme.button("Add to Builder", "construction", primary=False)
            for b in (b_inspect, b_zmumu, b_build):
                b.disable()
    all_names: list[str] = []
    current: dict = {"info": None}

    def apply_filter() -> None:
        q = (search.value or "").lower()
        names = [n for n in all_names if q in n.lower() and (not energy.value or energy.value in n)]
        table.rows = [{"s": n} for n in names]
        table.update()
        count.text = f"{len(names)} / {len(all_names)}" if all_names else ""
    search.on_value_change(apply_filter)
    energy.on_value_change(apply_filter)

    async def load() -> None:
        if not await require_link():
            return
        btn.props("loading")
        try:
            all_names[:] = await remote.list_samples()
            ctx.samples = list(all_names)
            apply_filter()
        except RemoteError as e:
            ui.notify(f"Could not list samples: {e}", type="negative", multi_line=True)
        btn.props(remove="loading")
    btn.on_click(load)

    async def pick(name: str) -> None:
        title.text = name
        for b in (b_inspect, b_zmumu, b_build):
            b.enable()
        detail.set_content("loading…")
        try:
            info = await remote.sample_info(name)
        except RemoteError as e:
            detail.set_content(f"Could not read the catalogue: `{str(e)[:200]}`")
            return
        current["info"] = info
        n_ev = sum(info.get("events", []))
        proc = info.get("proc", {})
        s_files.text = f"{len(info.get('files', [])):,}"
        s_events.text = f"{n_ev:,}" if n_ev else "—"
        xs = proc.get("crossSection")
        s_xsec.text = f"{xs:.4g}" if isinstance(xs, (int, float)) else "—"
        extra = [f"* **{k}**: `{v}`" for k, v in proc.items() if k != "crossSection"]
        first = info["files"][0] if info.get("files") else "—"
        detail.set_content("\n".join(extra + [f"* **first file**: `{first}`"]))
    table.on("row-click", lambda e: pick(e.args[1]["s"]))

    def to_inspector() -> None:
        info = current["info"]
        if info and info.get("files") and ctx.inspect_file:
            ctx.inspect_file(info["files"][0])
            ctx.tabs.value = "Inspector"
    b_inspect.on_click(to_inspector)

    def to_zmumu() -> None:
        if ctx.use_in_zmumu:
            ctx.use_in_zmumu(title.text)
            ctx.tabs.value = "Z → μμ"
    b_zmumu.on_click(to_zmumu)

    def to_builder() -> None:
        if ctx.use_in_builder:
            ctx.use_in_builder(title.text)
            ui.notify(f"Added {title.text} to the Builder", type="positive")
    b_build.on_click(to_builder)


def main() -> None:
    ui.run(title="FCC-ee Analysis Console", port=8080, reload=False, show=False, dark=True)
