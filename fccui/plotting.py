"""Read histograms from FCCAnalyses output files and draw them with matplotlib.

The output of ``fccanalysis run`` is a ROOT file. We read it with *uproot*,
a pure-Python ROOT reader, so this computer doesn't need ROOT installed.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import uproot


@dataclass
class Hist:
    name: str
    title: str
    xlabel: str
    ylabel: str
    edges: np.ndarray
    counts: np.ndarray
    variances: np.ndarray | None = None

    @property
    def errors(self) -> np.ndarray:
        v = self.variances if self.variances is not None else np.abs(self.counts)
        return np.sqrt(v)

    @property
    def centers(self) -> np.ndarray:
        return 0.5 * (self.edges[1:] + self.edges[:-1])

    @property
    def entries(self) -> float:
        return float(self.counts.sum())


def list_hists(path: Path) -> list[str]:
    with uproot.open(path) as f:
        return sorted({k.split(";")[0] for k, cls in f.classnames().items()
                       if cls.startswith("TH1")})


def read_hist(path: Path, name: str) -> Hist:
    with uproot.open(path) as f:
        h = f[name]
        counts, edges = h.to_numpy()
        # ROOT titles look like "Title;x label;y label".
        parts = (h.member("fTitle") or name).split(";") + ["", ""]
        try:
            var = np.asarray(h.variances(), dtype=float)
        except Exception:  # noqa: BLE001 - some files carry no sumw2
            var = None
        return Hist(name, parts[0], parts[1], parts[2], edges, counts, var)


def rebin(h: Hist, factor: int) -> Hist:
    """Merge every `factor` neighbouring bins (drops leftover bins at the end)."""
    if factor <= 1:
        return h
    n = (len(h.counts) // factor) * factor
    c = h.counts[:n].reshape(-1, factor).sum(axis=1)
    v = h.variances[:n].reshape(-1, factor).sum(axis=1) if h.variances is not None else None
    return Hist(h.name, h.title, h.xlabel, h.ylabel, h.edges[: n + 1 : factor], c, v)


def to_csv(items: list[tuple[str, "Hist"]]) -> str:
    """Bin table for spreadsheets/pandas: one row per bin, counts and errors per series."""
    import csv
    import io
    edges = items[0][1].edges
    buf = io.StringIO()
    w = csv.writer(buf)
    header = ["bin_low", "bin_high", "bin_center"]
    for label, _ in items:
        header += [f"{label}_count", f"{label}_error"]
    w.writerow(header)
    for i in range(len(edges) - 1):
        row = [f"{edges[i]:.6g}", f"{edges[i + 1]:.6g}", f"{0.5 * (edges[i] + edges[i + 1]):.6g}"]
        for _, h in items:
            row += [f"{h.counts[i]:.8g}", f"{h.errors[i]:.6g}"]
        w.writerow(row)
    return buf.getvalue()


def peak_summary(h: Hist, window: tuple[float, float] = (86.0, 96.0)) -> dict:
    """A few numbers describing the peak: where it is and how wide."""
    c = h.centers
    sel = (c >= window[0]) & (c <= window[1]) & (h.counts > 0)
    if h.entries == 0 or not sel.any():
        return {"entries": h.entries}
    w = h.counts[sel]
    mean = float(np.average(c[sel], weights=w))
    rms = float(np.sqrt(np.average((c[sel] - mean) ** 2, weights=w)))
    return {
        "entries": h.entries,
        "peak": float(c[np.argmax(h.counts)]),
        "mean_in_window": mean,
        "rms_in_window": rms,
        "window": window,
    }


def draw(h: Hist, ax, logy: bool = False, color: str = "#3ee8ff") -> None:
    """Draw a histogram as a glowing step outline (the usual physics style)."""
    ax.stairs(h.counts, h.edges, fill=True, alpha=0.12, color=color)
    for width, alpha in ((7, 0.06), (4, 0.12)):  # soft glow under the line
        ax.stairs(h.counts, h.edges, color=color, linewidth=width, alpha=alpha)
    ax.stairs(h.counts, h.edges, color=color, linewidth=1.4)
    ax.set_xlabel(_tex(h.xlabel) or h.name)
    ax.set_ylabel(_tex(h.ylabel) or "Entries")
    ax.set_title(h.title or h.name, loc="left", fontsize=11)
    ax.set_xlim(h.edges[0], h.edges[-1])
    if logy:
        ax.set_yscale("log")
    else:
        ax.set_ylim(bottom=0)
    ax.text(0.98, 0.95, "FCC-ee simulation · Delphes IDEA", transform=ax.transAxes,
            ha="right", va="top", fontsize=9, style="italic", alpha=0.7)


def _tex(label: str) -> str:
    """Turn ROOT's #-style LaTeX (m_{#mu#mu}) into matplotlib's ($m_{\\mu\\mu}$)."""
    if "#" not in label and "_" not in label and "^" not in label:
        return label
    unit = ""
    if " [" in label:
        label, unit = label.split(" [", 1)
        unit = " [" + unit
    return "$" + label.replace("#", "\\").replace(" ", "\\ ") + "$" + unit


# --------------------------------------------------------------------------
# Fitting the Z peak
# --------------------------------------------------------------------------
@dataclass
class PeakFit:
    mass: float
    mass_err: float
    width: float        # Breit-Wigner width Gamma (natural width + radiation tails)
    width_err: float
    sigma: float        # Gaussian detector resolution
    sigma_err: float
    chi2_ndf: float
    window: tuple[float, float]
    x: np.ndarray       # curve to draw
    y: np.ndarray


def fit_peak(h: Hist, window: tuple[float, float] = (80.0, 100.0)) -> PeakFit | None:
    """Fit a Voigt shape (Breit-Wigner smeared by a Gaussian) plus a flat background.

    * The Breit-Wigner is the natural line shape of an unstable particle;
      its width is Gamma_Z (about 2.5 GeV), though photon radiation in real
      events adds a tail and pulls the fitted value around a little.
    * The Gaussian stands for the detector's momentum resolution.
    """
    from scipy.optimize import curve_fit
    from scipy.special import voigt_profile

    c = h.centers
    sel = (c >= window[0]) & (c <= window[1])
    x, y = c[sel], h.counts[sel]
    if y.sum() < 50:
        return None
    bw = float(h.edges[1] - h.edges[0])

    def model(x, n, m, gamma, sigma, b):
        return n * bw * voigt_profile(x - m, abs(sigma), abs(gamma) / 2) + b

    p0 = [y.sum(), float(x[np.argmax(y)]), 2.5, 0.3, float(np.median(y[:5]))]
    err = np.sqrt(np.maximum(y, 1))
    try:
        p, cov = curve_fit(model, x, y, p0=p0, sigma=err, absolute_sigma=True, maxfev=20000)
    except (RuntimeError, ValueError):
        return None
    perr = np.sqrt(np.diag(cov))
    chi2 = float((((y - model(x, *p)) / err) ** 2).sum())
    xs = np.linspace(window[0], window[1], 600)
    return PeakFit(mass=p[1], mass_err=perr[1], width=abs(p[2]), width_err=perr[2],
                   sigma=abs(p[3]), sigma_err=perr[3], chi2_ndf=chi2 / max(len(x) - 5, 1),
                   window=window, x=xs, y=model(xs, *p))


def draw_fit(fit: PeakFit, ax, color: str = "#ffb547") -> None:
    ax.plot(fit.x, fit.y, color=color, linewidth=1.6, label="Voigt fit")
    ax.legend(loc="upper left", frameon=False, fontsize=9)


# --------------------------------------------------------------------------
# Several samples on one plot
# --------------------------------------------------------------------------
PALETTE = ["#3ee8ff", "#ffb547", "#ff6bd6", "#38f9a5", "#a78bfa", "#ff4d6d", "#f5f57a"]


def draw_many(items: list[tuple[str, Hist]], ax, mode: str = "overlay", logy: bool = False,
              ylabel: str | None = None) -> None:
    """mode: 'overlay' (as is), 'normalized' (each to unit area) or 'stack'."""
    if not items:
        return
    edges = items[0][1].edges
    bottom = np.zeros(len(edges) - 1)
    for i, (label, h) in enumerate(items):
        color = PALETTE[i % len(PALETTE)]
        counts = h.counts.astype(float)
        if mode == "normalized" and counts.sum() > 0:
            counts = counts / counts.sum()
        if mode == "stack":
            ax.stairs(bottom + counts, edges, baseline=bottom, fill=True, alpha=0.55, color=color, label=label)
            bottom = bottom + counts
        else:
            ax.stairs(counts, edges, color=color, linewidth=1.5, label=label)
            ax.stairs(counts, edges, fill=True, alpha=0.06, color=color)
    h0 = items[0][1]
    ax.set_xlabel(_tex(h0.xlabel) or h0.name)
    ax.set_ylabel(ylabel or {"normalized": "Fraction of entries", "stack": "Expected events"}.get(mode, "Entries"))
    ax.set_title(h0.title or h0.name, loc="left", fontsize=11)
    ax.set_xlim(edges[0], edges[-1])
    if logy:
        ax.set_yscale("log")
    else:
        ax.set_ylim(bottom=0)
    ax.legend(frameon=False, fontsize=9)


def figure_bytes(fig, fmt: str) -> bytes:
    import io
    buf = io.BytesIO()
    fig.savefig(buf, format=fmt, dpi=200 if fmt == "png" else None, bbox_inches="tight")
    return buf.getvalue()
