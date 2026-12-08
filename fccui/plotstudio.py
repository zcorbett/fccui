"""Plot studio: one plot with a full set of controls and exports.

Every plot in the console uses this, so the same controls are everywhere:
style, colours, rebinning, ranges, log scale, normalisation, stacking, error
bars, statistics box, fit, labels, light/dark theme, size, and downloads as
PNG / PDF / SVG images or a CSV table of the bins.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

import matplotlib as mpl
import numpy as np
from nicegui import ui

from fccui import plotting, theme

PALETTES = {
    "Neon": ["#3ee8ff", "#ffb547", "#ff6bd6", "#38f9a5", "#a78bfa", "#ff4d6d", "#f5f57a"],
    "Physics classic": ["#1f5fa8", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#17becf"],
    "Colour-blind safe": ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442"],
    "Mono cyan": ["#3ee8ff", "#2bb3c9", "#1f8496", "#9ff4ff", "#16606d", "#c8fbff", "#0d3b44"],
}

LIGHT_STYLE = {
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
    "axes.edgecolor": "black", "axes.labelcolor": "black", "axes.titlecolor": "black",
    "xtick.color": "black", "ytick.color": "black", "text.color": "black",
    "axes.grid": True, "grid.color": "#dddddd", "xtick.direction": "in", "ytick.direction": "in",
    "xtick.top": True, "ytick.right": True, "axes.spines.top": True, "axes.spines.right": True,
}

SIZES = {"Wide": (9, 4.6), "Standard": (8, 5.5), "Square": (6.5, 6.5), "Tall": (6.5, 8)}


@dataclass
class PlotSettings:
    mode: str = "overlay"            # overlay | normalized | stack
    style: str = "step"              # step | filled | points | bars
    errors: bool = False
    rebin: int = 1
    xmin: float | None = None
    xmax: float | None = None
    ymin: float | None = None
    ymax: float | None = None
    logx: bool = False
    logy: bool = False
    grid: bool = True
    palette: str = "Neon"
    linewidth: float = 1.5
    legend: str = "best"
    stats: bool = False
    fit: bool = True
    fit_min: float = 80.0
    fit_max: float = 100.0
    title: str = ""
    xlabel: str = ""
    ylabel: str = ""
    label_text: str = "FCC-ee simulation · Delphes IDEA"
    light: bool = False
    size: str = "Wide"
    hidden: list[str] = field(default_factory=list)


class PlotStudio:
    """Call `set_items` with [(label, Hist), ...]; the plot and controls do the rest."""

    def __init__(self, name: str = "plot", allow_fit: bool = False,
                 on_fit: Callable[[plotting.PeakFit | None], None] | None = None):
        self.name = name
        self.allow_fit = allow_fit
        self.on_fit = on_fit
        self.s = PlotSettings()
        self.items: list[tuple[str, plotting.Hist]] = []
        self._build()

    # ---------------------------------------------------------------- layout
    def _build(self) -> None:
        s = self.s
        with ui.row().classes("w-full items-center gap-2"):
            ui.toggle({"overlay": "Overlay", "normalized": "Normalise", "stack": "Stack"}) \
                .bind_value(s, "mode").props("dense no-caps toggle-color=cyan toggle-text-color=black text-color=cyan color=dark") \
                .on_value_change(self.redraw)
            ui.select({"step": "Step", "filled": "Filled", "points": "Points", "bars": "Bars"}, label="Style") \
                .bind_value(s, "style").classes("w-28").on_value_change(self.redraw)
            ui.select({1: "×1", 2: "×2", 4: "×4", 5: "×5", 10: "×10", 20: "×20"}, label="Rebin") \
                .bind_value(s, "rebin").classes("w-24").on_value_change(self.redraw)
            ui.switch("log y").bind_value(s, "logy").on_value_change(self.redraw)
            ui.switch("errors").bind_value(s, "errors").on_value_change(self.redraw)
            if self.allow_fit:
                ui.switch("fit").bind_value(s, "fit").on_value_change(self.redraw)
            ui.space()
            with ui.button(icon="download").props("flat round color=cyan").tooltip("Download"):
                with ui.menu().props("dark").classes("bg-[#0b1220]"):
                    ui.menu_item("Image · PNG", lambda: self.download("png"))
                    ui.menu_item("Image · PDF (vector)", lambda: self.download("pdf"))
                    ui.menu_item("Image · SVG (vector)", lambda: self.download("svg"))
                    ui.separator()
                    ui.menu_item("Data · CSV (bins, counts, errors)", lambda: self.download("csv"))
            self.adv_btn = ui.button(icon="tune").props("flat round color=cyan").tooltip("More plot options")

        with ui.column().classes("w-full hud-explain gap-0") as adv:
            with ui.grid(columns=4).classes("w-full gap-3 p-2"):
                ui.number("x min").bind_value(s, "xmin").on_value_change(self.redraw)
                ui.number("x max").bind_value(s, "xmax").on_value_change(self.redraw)
                ui.number("y min").bind_value(s, "ymin").on_value_change(self.redraw)
                ui.number("y max").bind_value(s, "ymax").on_value_change(self.redraw)
                ui.input("Title").bind_value(s, "title").on_value_change(self.redraw)
                ui.input("x label").bind_value(s, "xlabel").on_value_change(self.redraw)
                ui.input("y label").bind_value(s, "ylabel").on_value_change(self.redraw)
                ui.input("Corner text").bind_value(s, "label_text").on_value_change(self.redraw)
                ui.select(list(PALETTES), label="Colours").bind_value(s, "palette").on_value_change(self.redraw)
                ui.select(["best", "upper right", "upper left", "lower right", "lower left", "outside", "none"],
                          label="Legend").bind_value(s, "legend").on_value_change(self.redraw)
                ui.select(list(SIZES), label="Size").bind_value(s, "size").on_value_change(self.redraw)
                with ui.column().classes("gap-0"):
                    ui.label("Line width").classes("text-xs text-[var(--muted)]")
                    ui.slider(min=0.5, max=4, step=0.25).bind_value(s, "linewidth") \
                        .props("color=cyan label").on_value_change(self.redraw)
                ui.switch("log x").bind_value(s, "logx").on_value_change(self.redraw)
                ui.switch("grid").bind_value(s, "grid").on_value_change(self.redraw)
                ui.switch("stats box").bind_value(s, "stats").on_value_change(self.redraw)
                ui.switch("light theme (for papers)").bind_value(s, "light").on_value_change(self.redraw)
                if self.allow_fit:
                    ui.number("fit from [GeV]").bind_value(s, "fit_min").on_value_change(self.redraw)
                    ui.number("fit to [GeV]").bind_value(s, "fit_max").on_value_change(self.redraw)
                theme.button("Reset", "restart_alt", self.reset, primary=False)
            self.series_row = ui.row().classes("w-full gap-3 px-2 pb-2")
        adv.visible = False
        self.adv_btn.on_click(lambda: adv.set_visibility(not adv.visible))

        with theme.mpl_context():
            self.plot = ui.matplotlib(figsize=SIZES["Wide"]).classes("w-full")
        self.plot.visible = False

    def reset(self) -> None:
        hidden = self.s.hidden
        for f in PlotSettings.__dataclass_fields__:
            setattr(self.s, f, getattr(PlotSettings(), f))
        self.s.hidden = hidden
        self.redraw()

    # ----------------------------------------------------------------- data
    def set_items(self, items: list[tuple[str, plotting.Hist]]) -> None:
        self.items = items
        self.series_row.clear()
        with self.series_row:
            if len(items) > 1:
                ui.label("Show:").classes("text-xs text-[var(--muted)]")
                for label, _ in items:
                    ui.checkbox(label, value=label not in self.s.hidden,
                                on_change=lambda e, lab=label: self._toggle(lab, e.value)) \
                        .props("dense dark color=cyan")
        self.redraw()

    def _toggle(self, label: str, show: bool) -> None:
        if show and label in self.s.hidden:
            self.s.hidden.remove(label)
        elif not show and label not in self.s.hidden:
            self.s.hidden.append(label)
        self.redraw()

    def visible_items(self) -> list[tuple[str, plotting.Hist]]:
        return [(lab, plotting.rebin(h, int(self.s.rebin or 1)))
                for lab, h in self.items if lab not in self.s.hidden]

    # -------------------------------------------------------------- drawing
    def _render(self, fig) -> plotting.PeakFit | None:
        s = self.s
        items = self.visible_items()
        fig.clear()
        fig.set_size_inches(*SIZES.get(s.size, SIZES["Wide"]))
        ax = fig.add_subplot(111)
        colors = PALETTES.get(s.palette, PALETTES["Neon"])
        edges = items[0][1].edges
        bottom = np.zeros(len(edges) - 1)
        fit = None
        for i, (label, h) in enumerate(items):
            color = colors[i % len(colors)]
            y, err = h.counts.astype(float), h.errors.astype(float)
            if s.mode == "normalized" and y.sum() > 0:
                err, y = err / y.sum(), y / y.sum()
            base = bottom if s.mode == "stack" else np.zeros_like(y)
            top = base + y
            c = h.centers
            if s.style == "step":
                ax.stairs(top, edges, baseline=base if s.mode == "stack" else None,
                          color=color, linewidth=s.linewidth, label=label)
                if s.mode == "stack":
                    ax.stairs(top, edges, baseline=base, fill=True, alpha=0.35, color=color)
            elif s.style == "filled":
                ax.stairs(top, edges, baseline=base, fill=True, alpha=0.55, color=color, label=label)
                ax.stairs(top, edges, baseline=base, color=color, linewidth=s.linewidth * 0.6)
            elif s.style == "bars":
                ax.bar(c, y, width=np.diff(edges) * 0.85, bottom=base, color=color, alpha=0.8, label=label)
            else:  # points
                ax.errorbar(c, top, yerr=err, fmt="o", ms=3 + s.linewidth, color=color, label=label,
                            elinewidth=s.linewidth * 0.7, capsize=0)
            if s.errors and s.style != "points":
                ax.errorbar(c, top, yerr=err, fmt="none", ecolor=color, elinewidth=max(s.linewidth * 0.6, 0.6),
                            alpha=0.85)
            if s.mode == "stack":
                bottom = top
        # fit on the first visible series
        if self.allow_fit and s.fit and items and s.mode == "overlay":
            fit = plotting.fit_peak(items[0][1], (float(s.fit_min), float(s.fit_max)))
            if fit:
                ax.plot(fit.x, fit.y, color=theme.AMBER if not s.light else "#d62728",
                        linewidth=s.linewidth + 0.2, label="Voigt fit", zorder=5)
        h0 = items[0][1]
        ax.set_title(s.title or h0.title or h0.name, loc="left", fontsize=11)
        ax.set_xlabel(s.xlabel or plotting._tex(h0.xlabel) or h0.name)
        ax.set_ylabel(s.ylabel or {"normalized": "Fraction of entries",
                                   "stack": "Events (stacked)"}.get(s.mode, plotting._tex(h0.ylabel) or "Entries"))
        ax.set_xlim(s.xmin if s.xmin is not None else edges[0], s.xmax if s.xmax is not None else edges[-1])
        if s.logx:
            ax.set_xscale("log")
        if s.logy:
            ax.set_yscale("log")
        ax.set_ylim(bottom=s.ymin if s.ymin is not None else (None if s.logy else 0),
                    top=s.ymax if s.ymax is not None else None)
        ax.grid(s.grid)
        if s.label_text:
            ax.text(0.98, 0.97, s.label_text, transform=ax.transAxes, ha="right", va="top",
                    fontsize=9, style="italic", alpha=0.75)
        if s.stats:
            lines = []
            for label, h in items:
                w = h.counts.clip(min=0)
                if w.sum() > 0:
                    mean = np.average(h.centers, weights=w)
                    rms = np.sqrt(np.average((h.centers - mean) ** 2, weights=w))
                    lines.append(f"{label}: N={w.sum():,.0f}  mean={mean:.3g}  RMS={rms:.3g}")
            if fit:
                lines.append(f"fit: m={fit.mass:.3f}±{fit.mass_err:.3f}  Γ={fit.width:.2f}  σ={fit.sigma:.2f}")
            ax.text(0.02, 0.97, "\n".join(lines), transform=ax.transAxes, ha="left", va="top", fontsize=8,
                    family="monospace", bbox=dict(boxstyle="round", alpha=0.25, linewidth=0))
        if s.legend != "none" and (len(items) > 1 or fit):
            if s.legend == "outside":
                ax.legend(frameon=False, fontsize=9, loc="upper left", bbox_to_anchor=(1.01, 1))
            else:
                ax.legend(frameon=False, fontsize=9, loc=s.legend)
        fig.tight_layout()
        return fit

    def _style(self):
        return mpl.rc_context(LIGHT_STYLE if self.s.light else theme.MPL_STYLE)

    def redraw(self, *_) -> None:
        if not self.items or not self.visible_items():
            self.plot.visible = False
            return
        with self._style():
            fig = self.plot.figure
            fig.set_facecolor("white" if self.s.light else theme.PANEL)
            fit = self._render(fig)
            self.plot.update()
        self.plot.visible = True
        if self.on_fit:
            self.on_fit(fit)

    # ------------------------------------------------------------- download
    def download(self, fmt: str) -> None:
        if not self.items:
            ui.notify("Nothing to download yet.", type="warning")
            return
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        if fmt == "csv":
            ui.download.content(plotting.to_csv(self.visible_items()), f"{self.name}_{stamp}.csv", "text/csv")
            return
        import matplotlib.figure
        with self._style():
            fig = matplotlib.figure.Figure()
            fig.set_facecolor("white" if self.s.light else theme.PANEL)
            self._render(fig)
            data = plotting.figure_bytes(fig, fmt)
        ui.download.content(data, f"{self.name}_{stamp}.{fmt}")
