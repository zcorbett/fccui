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
        return Hist(name, parts[0], parts[1], parts[2], edges, counts)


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
