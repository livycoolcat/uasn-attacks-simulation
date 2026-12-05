#!/usr/bin/env python3
"""
Paper-style figures and tables from the final runs in results/final/.

  python3 scripts/paper_figures.py                      # everything
  python3 scripts/paper_figures.py --list               # what it can make
  python3 scripts/paper_figures.py --only fig01 tab02   # only these
  python3 scripts/paper_figures.py --font serif         # Times-like lettering

Run it from the repository root. It writes to results/figures-paper/:

  figNN_*.pdf / .png   each figure as a vector PDF (for the paper) and a
                       300 dpi PNG (for slides, Google Docs or the web)
  tabNN_*.tex          each table as LaTeX (needs \\usepackage{booktabs})
  tabNN_*.csv          the same cells, to paste into a spreadsheet or document
  tabNN_*.pdf / .png   the same table drawn as a picture
  README.md            every output with a suggested caption
  settings.txt         inputs, settings and software versions

Where the numbers come from

- Changes from baseline, differences between placements, failed layouts and
  failure causes are read from the tables that paired_analysis.py wrote to
  results/final/<setup>/paired/. This script does not recompute them, so the
  figures show exactly the numbers in those tables.
- Before drawing anything, the script recomputes every cell's mean delivery
  ratio and failure count from the run CSVs and stops if the paired tables do
  not agree with them (for example because the runs were repeated but
  paired_analysis.py was not).
- Two things are not in the paired tables and are computed here from the run
  CSVs, with the functions of paired_analysis.py so the method is the same:
  the 95% interval of a cell's mean delivery ratio (fig01*), and the
  comparisons of a band at x% with random placement at 2x% (fig08).

Needs matplotlib:
  Mac:     python3 -m pip install matplotlib
  Ubuntu:  sudo apt install python3-matplotlib
"""

import argparse
import csv
import math
import os
import platform
import statistics
import sys
import textwrap
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")   # draw to files; no window needed
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap, to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

# paired_analysis.py sits next to this file. Its loader, bootstrap interval and
# definition of a failed layout are reused, so both scripts mean the same thing.
import paired_analysis as pa

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- what is plotted ----
# Folder under results/final/ -> name used in figures and tables.
SETUPS = {
    "default": "Default",
    "suppressedIsFinal1": "Suppression is final",
    "maxHold0.1333": "Paper's hold time",
    "loss0.1": "10% packet loss",
}
MAIN_SETUP = "default"                # the setup with the 2% steps
ATTACKS = {"blackhole": "Silent blackhole", "depthspoof": "Depth spoofing"}
PLACEMENTS = pa.PLACEMENT_ORDER       # random, shallow, middle, deep
MAIN_FRACTIONS = [0.05, 0.1, 0.2]     # the fractions every setup was run at
DIFFERENCE_FRACTIONS = [0.1, 0.2]     # fractions shown in the placement comparisons

# ---- style ----
# Widths of a two-column paper (IEEE): one column and the full text width.
COLUMN_WIDTH = 3.5    # inches
FULL_WIDTH = 7.16     # inches
PNG_DPI = 300
FONTS = {
    "sans": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
    "serif": ["Times New Roman", "Times", "Liberation Serif", "STIXGeneral", "DejaVu Serif"],
}
INK = "#1a1a1a"       # text, axes, zero lines
GRID = "#e4e4e4"
MUTED = "#6b6b6b"     # secondary text
CONTEXT = "#c4c4c4"   # lines shown only for comparison

# One colour and one marker per placement, the same in every figure. The three
# band colours are from the Okabe-Ito colour-blind-safe palette; random
# placement is the neutral reference, in grey with a dashed line. The markers
# (and the dashes) carry the same information in a black-and-white print.
PLACEMENT_STYLE = {
    "random": {"color": "#4d4d4d", "marker": "o", "linestyle": (0, (4, 2))},
    "shallow": {"color": "#D55E00", "marker": "^", "linestyle": "-"},
    "middle": {"color": "#009E73", "marker": "s", "linestyle": "-"},
    "deep": {"color": "#0072B2", "marker": "v", "linestyle": "-"},
}
# Failure causes (fig05): the failures that only the attack's effect on DBR
# explains are the highlighted ones.
CAUSE_STYLE = [
    ("noPath", "No path of honest relays left", "#4d4d4d", "white"),
    ("pathOk", "Honest path exists, layout works unattacked", "#E69F00", INK),
    ("pathBase", "Honest path exists, layout also fails unattacked", "#cfcfcf", INK),
]
# Outcomes of a layout (fig06), ordered, so one hue from light to dark.
OUTCOME_STYLE = [
    ("all", "Every packet delivered", "#84b9f3", INK),
    ("some", "Some packets delivered", "#257de0", "white"),
    ("none", "No packet delivered", "#0e3d7e", "white"),
]
# Delivery ratio as a colour (fig04): one hue, darker = fewer packets delivered.
HEAT_COLOURS = ["#0e3d7e", "#0f4a96", "#1757ac", "#1b64be", "#2370cd", "#257de0", "#338ced",
                "#519ced", "#6aabf1", "#84b9f3", "#9dc8f7", "#b6d5f8", "#cce3fd"]


# =====================================================================
# Data
# =====================================================================

def number(text):
    """'12' -> 12, '+0.004' -> 0.004, '3.8e-06' -> 3.8e-06, anything else stays text."""
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            pass
    return text


def read_table(path):
    with open(path, newline="") as fh:
        return [{k: number(v) for k, v in row.items()} for row in csv.DictReader(fh)]


class Setup:
    """One folder of results/final/: its runs and its paired tables."""

    def __init__(self, folder):
        self.folder = folder
        self.inputs = [os.path.join(folder, f"{attack}.csv") for attack in ATTACKS]
        rows = pa.load(self.inputs)
        self.config = pa.check_one_setup(rows)

        # Same rules as paired_analysis.py: one no-attack run per layout, and
        # layouts that are disconnected even with no attacker are left out.
        self.baseline = {r["run"]: r for r in rows if r["attack"] == "none"}
        self.left_out = sorted(s for s, r in self.baseline.items() if r["reachable"] == 0)
        self.seeds = sorted(s for s, r in self.baseline.items() if r["reachable"] == 1)
        # cells: (attack, placement, fraction) -> {seed: run}
        self.cells = defaultdict(dict)
        for r in rows:
            if r["attack"] != "none":
                self.cells[(r["label"], r["placement"], round(r["fractionAsked"], 6))][r["run"]] = r
        self.cells = dict(self.cells)

        paired = os.path.join(folder, "paired")
        self.vs_baseline = {(r["attack"], r["placement"], round(r["percentBad"] / 100, 6)): r
                            for r in read_table(os.path.join(paired, "vs_baseline.csv"))}
        self.failures = {(r["attack"], r["placement"], round(r["percentBad"] / 100, 6)): r
                         for r in read_table(os.path.join(paired, "failures.csv"))}
        self.differences = {(r["A"], r["B"]): r
                            for r in read_table(os.path.join(paired, "placement_differences.csv"))}
        self._intervals = {}
        self.check_tables_match_runs()

    def check_tables_match_runs(self):
        """Stop if the paired tables were not made from the runs in this folder."""
        hint = (f"Re-run paired_analysis.py for {self.folder} (the commands are in "
                "results/README.md), then run this script again.")
        if set(self.vs_baseline) != set(self.cells) or set(self.failures) != set(self.cells):
            sys.exit(f"{self.folder}: the paired tables and the run CSVs do not hold the same "
                     f"attack/placement/fraction cells. {hint}")
        base_mean = statistics.fmean(self.baseline[s]["pdr"] for s in self.seeds)
        for key, cell in self.cells.items():
            name = pa.cell_name(key)
            if sorted(cell) != sorted(set(cell) & set(self.baseline)) or not set(self.seeds) <= set(cell):
                sys.exit(f"{self.folder}: {name} does not have one run for every layout.")
            row, fail_row = self.vs_baseline[key], self.failures[key]
            mean = statistics.fmean(cell[s]["pdr"] for s in self.seeds)
            failed = sum(pa.failed(cell[s]) for s in self.seeds)
            # The tables are rounded to 3 decimals.
            if (row["layouts"] != len(self.seeds) or abs(row["attackPdr"] - mean) > 0.00051
                    or abs(row["baselinePdr"] - base_mean) > 0.00051
                    or row["failAttack"] != failed or fail_row["failed"] != failed):
                sys.exit(f"{self.folder}: paired tables do not match the runs for {name} "
                         f"(runs: {len(self.seeds)} layouts, mean {mean:.3f}, {failed} failed; "
                         f"table: {row['layouts']} layouts, mean {row['attackPdr']:.3f}, "
                         f"{row['failAttack']} failed). {hint}")

    def fractions(self, attack):
        return sorted({k[2] for k in self.cells if k[0] == attack})

    def baseline_mean(self):
        return statistics.fmean(self.baseline[s]["pdr"] for s in self.seeds)

    def baseline_failed(self):
        return sum(pa.failed(self.baseline[s]) for s in self.seeds)

    def mean_interval(self, key):
        """Mean delivery ratio of a cell (key=None: the no-attack runs) and its
        95% bootstrap interval over layouts, by paired_analysis.bootstrap_interval."""
        if key not in self._intervals:
            runs = self.baseline if key is None else self.cells[key]
            name = "baseline" if key is None else pa.cell_name(key)
            values = [runs[s]["pdr"] for s in self.seeds]
            low, high = pa.bootstrap_interval(values, f"{name} mean delivery")
            self._intervals[key] = (statistics.fmean(values), low, high)
        return self._intervals[key]

    def compare_cells(self, key_a, key_b):
        """Paired comparison of two cells, exactly as paired_analysis.py --compare does it.
        Where the committed table already has the pair, the two must agree."""
        name_a, name_b = pa.cell_name(key_a), pa.cell_name(key_b)
        result = pa.compare(self.cells[key_a], self.cells[key_b], self.seeds, f"{name_a} vs {name_b}")
        known = self.differences.get((name_a, name_b))
        if known is not None:
            for column in ("difference", "ciLow", "ciHigh"):
                assert abs(known[column] - result[column]) < 0.00051, (name_a, name_b, column)
        return result


def load_setups(final_dir, names):
    setups = {}
    for name in names:
        folder = os.path.join(final_dir, name)
        if not os.path.isdir(folder):
            sys.exit(f"No folder {folder}. Run this from the repository root, or give --final-dir.")
        setups[name] = Setup(folder)
    return setups


# =====================================================================
# Text helpers
# =====================================================================

MINUS = "−"   # a real minus sign, not a hyphen


def signed(value, digits=3):
    text = f"{value:+.{digits}f}"
    return text.replace("-", MINUS)


def interval(low, high, digits=3):
    return f"[{signed(low, digits)}, {signed(high, digits)}]"


def p_value(p):
    return f"{p:.3f}" if p >= 0.001 else "<0.001"


def percent(fraction):
    return f"{100 * fraction:g}%"


# =====================================================================
# Figure helpers
# =====================================================================

def installed_font(names):
    """The first of these font families that is installed on this computer."""
    for name in names:
        try:
            font_manager.findfont(name, fallback_to_default=False)
        except ValueError:      # this is how matplotlib says "not installed"
            continue
        return name
    sys.exit(f"None of the fonts {names} is installed.")


def apply_style(font):
    family = installed_font(FONTS[font])
    matplotlib.rcParams.update({
        "font.family": family,
        "font.size": 8,
        "axes.titlesize": 8.5,
        "axes.labelsize": 8,
        "xtick.labelsize": 7.5,
        "ytick.labelsize": 7.5,
        "legend.fontsize": 7.5,
        "text.color": INK,
        "axes.labelcolor": INK,
        "axes.edgecolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "axes.linewidth": 0.6,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.5,
        "ytick.major.size": 2.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.5,
        "lines.linewidth": 1.3,
        "lines.markersize": 4.8,
        "legend.frameon": False,
        "legend.handlelength": 2.6,
        "figure.dpi": 150,
        "savefig.dpi": PNG_DPI,
        "savefig.facecolor": "white",
        # Embed real fonts in the PDF (journals reject bitmap "Type 3" fonts).
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })
    return family


def panel_grid(width, height, nrows, ncols, legend=True, sharex=True, sharey=True):
    """A grid of panels with a thin strip on top for one shared legend."""
    fig = plt.figure(figsize=(width, height), constrained_layout=True)
    strip = 0.24 if legend else 0.0
    ratios = ([strip] if legend else []) + [(height - strip) / nrows] * nrows
    grid = fig.add_gridspec(len(ratios), ncols, height_ratios=ratios)
    legend_ax = None
    if legend:
        legend_ax = fig.add_subplot(grid[0, :])
        legend_ax.axis("off")
    offset = 1 if legend else 0
    axes = []
    for r in range(nrows):
        axes.append([])
        for c in range(ncols):
            first = axes[0][0] if (r or c) else None
            ax = fig.add_subplot(grid[offset + r, c],
                                 sharex=first if sharex else None, sharey=first if sharey else None)
            if sharey and c > 0:
                ax.tick_params(labelleft=False)
            if sharex and r < nrows - 1:
                ax.tick_params(labelbottom=False)
            axes[-1].append(ax)
    return fig, axes, legend_ax


def placement_handles(placements, with_line):
    handles = []
    for placement in placements:
        style = PLACEMENT_STYLE[placement]
        handles.append(Line2D([], [], color=style["color"], marker=style["marker"],
                              linestyle=style["linestyle"] if with_line else "none",
                              markeredgecolor="white", markeredgewidth=0.5,
                              label=f"{placement.capitalize()} placement"))
    return handles


def strip_legend(legend_ax, handles, ncol=None):
    legend_ax.legend(handles=handles, loc="center", ncol=ncol or len(handles),
                     columnspacing=1.6, handletextpad=0.5, borderaxespad=0)


def panel_title(ax, index, text):
    ax.set_title(f"({'abcdefgh'[index]}) {text}", loc="left", pad=4)


def point_with_interval(ax, x, y, low, high, colour, marker, horizontal=True, hollow=False, size=None):
    """One estimate with its interval as a whisker."""
    err = [[max(0.0, (x if horizontal else y) - low)], [max(0.0, high - (x if horizontal else y))]]
    ax.errorbar(x, y, xerr=err if horizontal else None, yerr=None if horizontal else err,
                fmt=marker, color=colour, ecolor=colour, elinewidth=0.9, capsize=1.8, capthick=0.9,
                markersize=size or matplotlib.rcParams["lines.markersize"],
                markerfacecolor="white" if hollow else colour,
                markeredgecolor=colour if hollow else "white",
                markeredgewidth=1.0 if hollow else 0.5, zorder=3)


def change_limits(rows):
    """x limits for changes from baseline: wide enough for every interval, ending just right of 0."""
    rows = list(rows)
    low = min(r["ciLow"] for r in rows)
    high = max(r["ciHigh"] for r in rows)
    return math.floor(low * 10) / 10, max(0.0, high) + 0.05


def direction_hints(ax, left, right):
    """Small notes in the bottom corners of a difference plot saying what each side of 0 means."""
    for x, ha, text in ((0.01, "left", f"← {left}"), (0.99, "right", f"{right} →")):
        ax.text(x, 0.012, text, transform=ax.transAxes, ha=ha, va="bottom", fontsize=6.5, color=MUTED)


def tint(colour, amount):
    """Mix a colour with white: amount 0 = the colour, 1 = white."""
    r, g, b = to_rgb(colour)
    return (r + (1 - r) * amount, g + (1 - g) * amount, b + (1 - b) * amount)


def luminance(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def save_figure(fig, out, name):
    # No creation date in the PDF, so an unchanged figure gives an unchanged file.
    fig.savefig(os.path.join(out, f"{name}.pdf"), metadata={"CreationDate": None})
    fig.savefig(os.path.join(out, f"{name}.png"))
    plt.close(fig)
    return name


# =====================================================================
# Figures
# =====================================================================

def draw_delivery_lines(ax, setup, attack, variant, focus=None):
    """Mean delivery ratio against the percentage of bad nodes, one line per placement.
    variant 'band' shades the 95% interval, 'bars' draws it as whiskers. With focus,
    only that placement is coloured and the others are grey context lines."""
    base_mean, base_low, base_high = setup.mean_interval(None)
    fractions = setup.fractions(attack)
    order = PLACEMENTS if focus is None else [p for p in PLACEMENTS if p != focus] + [focus]
    for placement in order:
        style = PLACEMENT_STYLE[placement]
        stats = [setup.mean_interval((attack, placement, f)) for f in fractions]
        xs = [100 * f for f in fractions]
        means = [s[0] for s in stats]
        if focus is not None and placement != focus:
            ax.plot([0] + xs, [base_mean] + means, color=CONTEXT, linewidth=0.8, zorder=1)
            continue
        if variant == "band":
            ax.fill_between([0] + xs, [base_low] + [s[1] for s in stats], [base_high] + [s[2] for s in stats],
                            color=style["color"], alpha=0.15, linewidth=0, zorder=1)
        else:
            # Shift each placement sideways a little so the whiskers do not overlap.
            shift = (PLACEMENTS.index(placement) - 1.5) * 0.22
            xs = [x + shift for x in xs]
            ax.errorbar(xs, means, yerr=[[s[0] - s[1] for s in stats], [s[2] - s[0] for s in stats]],
                        fmt="none", ecolor=style["color"], elinewidth=0.8, capsize=1.5, capthick=0.8, zorder=2)
        ax.plot([0] + xs, [base_mean] + means, color=style["color"], linestyle=style["linestyle"],
                marker=style["marker"], markeredgecolor="white", markeredgewidth=0.5,
                markevery=range(1, len(xs) + 1), markersize=4.2 if focus else None, zorder=3)
    # The no-attack runs are the common starting point of every line.
    point_with_interval(ax, 0, base_mean, base_low, base_high, INK, "D", horizontal=False, size=4)
    ax.set_xlim(-1, 21)
    ax.set_xticks([0, 5, 10, 15, 20])
    ax.set_ylim(0, 1.03)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.grid(axis="y")


def no_attack_handle():
    return Line2D([], [], color=INK, marker="D", linestyle="none", markersize=4,
                  markeredgecolor="white", markeredgewidth=0.5, label="No attack")


def fig_delivery(setups, out, name, variant):
    setup = setups[MAIN_SETUP]
    fig, axes, legend_ax = panel_grid(FULL_WIDTH, 3.0, 1, 2)
    for i, (attack, title) in enumerate(ATTACKS.items()):
        ax = axes[0][i]
        draw_delivery_lines(ax, setup, attack, variant)
        panel_title(ax, i, title)
        ax.set_xlabel("Bad nodes (% of relays)")
    axes[0][0].set_ylabel("Mean delivery ratio")
    strip_legend(legend_ax, [no_attack_handle()] + placement_handles(PLACEMENTS, with_line=True))
    save_figure(fig, out, name)
    shown = "shaded bands" if variant == "band" else "whiskers (points are shifted sideways so they do not overlap)"
    return name, (f"Mean delivery ratio against the percentage of bad relays for (a) silent blackholes and "
            f"(b) depth spoofers, by placement. Each point is the mean over {len(setup.seeds)} connected "
            f"layouts; {shown} are 95% bootstrap intervals over layouts. With no attack the mean is "
            f"{setup.baseline_mean():.3f}. The intervals describe each mean on its own: placements are "
            "compared on the same layouts in the placement-difference figure, which is the stricter test.")


def fig01(setups, out):
    return fig_delivery(setups, out, "fig01_delivery_vs_bad_nodes", "band")


def fig01b(setups, out):
    return fig_delivery(setups, out, "fig01b_delivery_vs_bad_nodes_errorbars", "bars")


def fig01c(setups, out):
    setup = setups[MAIN_SETUP]
    fig, axes, _ = panel_grid(FULL_WIDTH, 3.5, 2, 4, legend=False)
    for r, (attack, title) in enumerate(ATTACKS.items()):
        for c, placement in enumerate(PLACEMENTS):
            ax = axes[r][c]
            draw_delivery_lines(ax, setup, attack, "band", focus=placement)
            if r == 0:
                ax.set_title(f"{placement.capitalize()} placement", pad=4)
            else:
                ax.set_xlabel("Bad nodes (%)")
        axes[r][0].set_ylabel("Mean delivery ratio")
        # Row name on the right, like the strip of a facet grid.
        axes[r][-1].annotate(title, xy=(1.03, 0.5), xycoords="axes fraction", rotation=270,
                             ha="left", va="center", fontsize=8.5)
    name = save_figure(fig, out, "fig01c_delivery_vs_bad_nodes_panels")
    return name, (f"Mean delivery ratio against the percentage of bad relays, one panel per placement "
            f"(top: silent blackholes, bottom: depth spoofers). The coloured line and its shaded 95% "
            f"bootstrap interval show the placement named above the panel; grey lines repeat the other "
            f"three for comparison. {len(setup.seeds)} layouts.")


def fig02(setups, out):
    setup = setups[MAIN_SETUP]
    fig, axes, legend_ax = panel_grid(FULL_WIDTH, 2.9, 1, 2)
    for i, (attack, title) in enumerate(ATTACKS.items()):
        ax = axes[0][i]
        for g, fraction in enumerate(MAIN_FRACTIONS):
            if g % 2 == 0:
                ax.axhspan(g - 0.5, g + 0.5, color="#f5f5f5", linewidth=0, zorder=0)
            for p, placement in enumerate(PLACEMENTS):
                row = setup.vs_baseline[(attack, placement, fraction)]
                style = PLACEMENT_STYLE[placement]
                point_with_interval(ax, row["change"], g + (p - 1.5) * 0.2, row["ciLow"], row["ciHigh"],
                                    style["color"], style["marker"])
        ax.axvline(0, color=INK, linewidth=0.6, zorder=1)
        ax.set_yticks(range(len(MAIN_FRACTIONS)))
        ax.set_yticklabels([percent(f) for f in MAIN_FRACTIONS])
        ax.set_ylim(len(MAIN_FRACTIONS) - 0.5, -0.5)
        ax.grid(axis="x")
        ax.tick_params(axis="y", length=0)
        panel_title(ax, i, title)
        ax.set_xlabel("Change in delivery ratio from the same layout with no attack")
    axes[0][0].set_xlim(*change_limits(setup.vs_baseline[(attack, placement, fraction)]
                                       for attack in ATTACKS for placement in PLACEMENTS
                                       for fraction in MAIN_FRACTIONS))
    axes[0][0].set_ylabel("Bad nodes (% of relays)")
    strip_legend(legend_ax, placement_handles(PLACEMENTS, with_line=False))
    name = save_figure(fig, out, "fig02_change_from_baseline")
    return name, (f"Damage done by each placement: mean change in delivery ratio from each layout's own "
            f"no-attack run, with 95% bootstrap intervals over the {len(setup.seeds)} layouts "
            "(negative = packets lost to the attack). An interval that reaches 0 means the runs cannot "
            "tell that setting from no attack. Intervals are not adjusted for the number of comparisons.")


def fig03(setups, out):
    setup = setups[MAIN_SETUP]
    pairs = [(a, b) for i, a in enumerate(PLACEMENTS) for b in PLACEMENTS[i + 1:]]
    looks = {0.1: ("s", "#7a7a7a"), 0.2: ("o", INK)}
    assert sorted(looks) == DIFFERENCE_FRACTIONS
    fig, axes, legend_ax = panel_grid(FULL_WIDTH, 3.1, 1, 2)
    for i, (attack, title) in enumerate(ATTACKS.items()):
        ax = axes[0][i]
        for y, (a, b) in enumerate(pairs):
            if y % 2 == 0:
                ax.axhspan(y - 0.5, y + 0.5, color="#f5f5f5", linewidth=0, zorder=0)
            for k, fraction in enumerate(DIFFERENCE_FRACTIONS):
                row = setup.differences[(pa.cell_name((attack, a, fraction)), pa.cell_name((attack, b, fraction)))]
                marker, colour = looks[fraction]
                includes_zero = row["ciLow"] <= 0 <= row["ciHigh"]
                point_with_interval(ax, row["difference"], y + (k - 0.5) * 0.3, row["ciLow"], row["ciHigh"],
                                    colour, marker, hollow=includes_zero)
        ax.axvline(0, color=INK, linewidth=0.6, zorder=1)
        ax.set_yticks(range(len(pairs)))
        ax.set_yticklabels([f"{a.capitalize()} {MINUS} {b}" for a, b in pairs])
        ax.set_ylim(len(pairs) + 0.05, -0.5)
        ax.grid(axis="x")
        ax.tick_params(axis="y", length=0)
        panel_title(ax, i, title)
        ax.set_xlabel(f"Difference in delivery ratio (first {MINUS} second), same layouts")
        direction_hints(ax, "first does more damage", "second does more damage")
    handles = [Line2D([], [], color=looks[f][1], marker=looks[f][0], linestyle="none",
                      markeredgecolor="white", markeredgewidth=0.5, label=f"{percent(f)} bad nodes")
               for f in DIFFERENCE_FRACTIONS]
    handles.append(Line2D([], [], color=INK, marker="o", linestyle="none", markerfacecolor="white",
                          markeredgecolor=INK, markeredgewidth=1.0,
                          label="Open marker: 95% interval includes 0 (not separable)"))
    strip_legend(legend_ax, handles)
    name = save_figure(fig, out, "fig03_placement_differences")
    sd = setup.differences[(pa.cell_name(("blackhole", "shallow", 0.2)), pa.cell_name(("blackhole", "deep", 0.2)))]
    verdict = "includes 0" if sd["ciLow"] <= 0 <= sd["ciHigh"] else "excludes 0"
    return name, (f"Placements compared on the same {len(setup.seeds)} layouts: mean paired difference in "
                  f"delivery ratio (first placement minus second) with 95% bootstrap intervals. Open markers "
                  f"are comparisons whose interval includes 0, so the runs cannot separate the two "
                  f"placements. For silent blackholes at 20%, shallow minus deep is "
                  f"{signed(sd['difference'])} {interval(sd['ciLow'], sd['ciHigh'])}, an interval "
                  f"that {verdict}. Intervals are not adjusted for the number of comparisons.")


def fig04(setups, out):
    setup = setups[MAIN_SETUP]
    cmap = LinearSegmentedColormap.from_list("delivery", HEAT_COLOURS)
    fig = plt.figure(figsize=(FULL_WIDTH, 3.0), constrained_layout=True)
    axes = fig.subplots(2, 1, sharex=True)
    for i, (attack, title) in enumerate(ATTACKS.items()):
        ax = axes[i]
        fractions = setup.fractions(attack)
        values = [[setup.vs_baseline[(attack, p, f)]["attackPdr"] for f in fractions] for p in PLACEMENTS]
        mesh = ax.pcolormesh(values, cmap=cmap, vmin=0, vmax=1, edgecolors="white", linewidth=1.5)
        for y, line in enumerate(values):
            for x, value in enumerate(line):
                dark = luminance(cmap(value)[:3]) < 0.45
                ax.text(x + 0.5, y + 0.5, f"{value:.2f}", ha="center", va="center", fontsize=7,
                        color="white" if dark else INK)
        ax.set_yticks([y + 0.5 for y in range(len(PLACEMENTS))])
        ax.set_yticklabels([p.capitalize() for p in PLACEMENTS])
        ax.set_xticks([x + 0.5 for x in range(len(fractions))])
        ax.set_xticklabels([f"{100 * f:g}" for f in fractions])
        ax.invert_yaxis()
        ax.tick_params(length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
        panel_title(ax, i, title)
    axes[-1].set_xlabel("Bad nodes (% of relays)")
    bar = fig.colorbar(mesh, ax=axes, shrink=0.9, aspect=22, pad=0.02)
    bar.set_label("Mean delivery ratio")
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=2)
    name = save_figure(fig, out, "fig04_delivery_heatmap")
    return name, (f"Mean delivery ratio for every placement and percentage of bad relays (darker = fewer "
            f"packets delivered). Means over {len(setup.seeds)} layouts; with no attack the mean is "
            f"{setup.baseline_mean():.3f}.")


def grouped_rows(fractions):
    """y position and tick label of every (fraction, placement) row of a horizontal bar chart."""
    rows = []
    for g, fraction in enumerate(fractions):
        for p, placement in enumerate(PLACEMENTS):
            label = f"{percent(fraction)}   {placement}" if p == 0 else placement
            rows.append((g * (len(PLACEMENTS) + 0.8) + p, fraction, placement, label))
    return rows


def stacked_row(ax, y, parts, total_label):
    """One horizontal bar made of (value, colour, text colour) parts, with counts written on
    the parts that are wide enough."""
    left = 0
    limit = ax.get_xlim()[1]
    for value, colour, text_colour in parts:
        if value:
            ax.barh(y, value, left=left, height=0.66, color=colour, edgecolor="white", linewidth=0.8, zorder=2)
            if value >= 0.055 * limit:
                ax.text(left + value / 2, y, str(value), ha="center", va="center", fontsize=6.5,
                        color=text_colour, zorder=3)
        left += value
    if total_label:
        ax.text(left + 0.012 * limit, y, total_label, ha="left", va="center", fontsize=7, zorder=3)


def fig05(setups, out):
    setup = setups[MAIN_SETUP]
    rows = grouped_rows(DIFFERENCE_FRACTIONS)
    fig, axes, legend_ax = panel_grid(FULL_WIDTH, 3.0, 1, 2)
    for i, (attack, title) in enumerate(ATTACKS.items()):
        ax = axes[0][i]
        ax.set_xlim(0, len(setup.seeds))
        for y, fraction, placement, _ in rows:
            f = setup.failures[(attack, placement, fraction)]
            counts = {"noPath": f["failedNoHonestPath"],
                      "pathOk": f["failedHonestPathOkAtBaseline"],
                      "pathBase": f["failedHonestPath"] - f["failedHonestPathOkAtBaseline"]}
            assert sum(counts.values()) == f["failed"], (attack, placement, fraction)
            stacked_row(ax, y, [(counts[k], colour, text) for k, _, colour, text in CAUSE_STYLE], str(f["failed"]))
        ax.set_yticks([r[0] for r in rows])
        ax.set_yticklabels([r[3] for r in rows])
        ax.set_ylim(rows[-1][0] + 0.6, -0.6)
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x")
        panel_title(ax, i, title)
        ax.set_xlabel(f"Failed layouts (of {len(setup.seeds)})")
    strip_legend(legend_ax, [Patch(facecolor=colour, label=label) for _, label, colour, _ in CAUSE_STYLE])
    name = save_figure(fig, out, "fig05_failure_causes")
    bs = setup.failures[("blackhole", "shallow", 0.2)]
    dm = setup.failures[("depthspoof", "middle", 0.2)]
    return name, (f"Why layouts fail (deliver fewer than half of the packets), at 10% and 20% bad relays. "
                  f"Dark: the bad nodes leave no path of honest relays from source to sink, so no routing "
                  f"protocol could deliver through honest nodes. Orange: an honest path still exists and "
                  f"the layout works with no attack, so only the attack's effect on DBR explains the "
                  f"failure. With shallow blackholes at 20%, {bs['failedNoHonestPath']} of the "
                  f"{bs['failed']} failed layouts have no honest path; with middle spoofers at 20%, "
                  f"{dm['failedHonestPath']} of the {dm['failed']} failed layouts still have one. "
                  f"{setup.baseline_failed()} of the {len(setup.seeds)} layouts fail with no attack.")


def fig06(setups, out):
    setup = setups[MAIN_SETUP]
    rows = grouped_rows(MAIN_FRACTIONS)
    fig, axes, legend_ax = panel_grid(FULL_WIDTH, 3.6, 1, 2)
    total = both = 0
    for i, (attack, title) in enumerate(ATTACKS.items()):
        ax = axes[0][i]
        ax.set_xlim(0, len(setup.seeds))
        for y, fraction, placement, _ in rows:
            row = setup.vs_baseline[(attack, placement, fraction)]
            counts = {"all": row["deliverAll"], "none": row["deliverNone"],
                      "some": row["layouts"] - row["deliverAll"] - row["deliverNone"]}
            assert counts["some"] >= 0
            total += row["layouts"]
            both += counts["all"] + counts["none"]
            stacked_row(ax, y, [(counts[k], colour, text) for k, _, colour, text in OUTCOME_STYLE], "")
        ax.set_yticks([r[0] for r in rows])
        ax.set_yticklabels([r[3] for r in rows])
        ax.set_ylim(rows[-1][0] + 0.6, -0.6)
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        panel_title(ax, i, title)
        ax.set_xlabel(f"Layouts (of {len(setup.seeds)})")
    strip_legend(legend_ax, [Patch(facecolor=colour, label=label) for _, label, colour, _ in OUTCOME_STYLE])
    name = save_figure(fig, out, "fig06_all_or_nothing")
    return name, (f"Outcome of each of the {len(setup.seeds)} layouts: every one of the "
                  f"{setup.config['packets']} packets delivered, some, or none. {100 * both / total:.0f}% "
                  f"of these attack runs ({both:,} of {total:,}) are all or nothing. The more runs are all "
                  "or nothing, the closer a mean delivery ratio is to the share of layouts that still work.")


def fig07(setups, out):
    fractions = DIFFERENCE_FRACTIONS
    names = list(SETUPS)
    fig, axes, legend_ax = panel_grid(FULL_WIDTH, 4.3, len(fractions), 2)
    for r, fraction in enumerate(fractions):
        for c, (attack, title) in enumerate(ATTACKS.items()):
            ax = axes[r][c]
            for y, name in enumerate(names):
                if y % 2 == 0:
                    ax.axhspan(y - 0.5, y + 0.5, color="#f5f5f5", linewidth=0, zorder=0)
                for p, placement in enumerate(PLACEMENTS):
                    row = setups[name].vs_baseline[(attack, placement, fraction)]
                    style = PLACEMENT_STYLE[placement]
                    point_with_interval(ax, row["change"], y + (p - 1.5) * 0.19, row["ciLow"], row["ciHigh"],
                                        style["color"], style["marker"])
            ax.axvline(0, color=INK, linewidth=0.6, zorder=1)
            ax.set_yticks(range(len(names)))
            ax.set_yticklabels([SETUPS[n] for n in names])
            ax.set_ylim(len(names) - 0.5, -0.5)
            ax.grid(axis="x")
            ax.tick_params(axis="y", length=0)
            panel_title(ax, r * 2 + c, f"{title}, {percent(fraction)} bad nodes")
            if r == len(fractions) - 1:
                ax.set_xlabel("Change in delivery ratio from the same layout with no attack")
    shown = [setups[n].vs_baseline[(attack, placement, fraction)]
             for n in names for attack in ATTACKS for placement in PLACEMENTS for fraction in fractions]
    axes[0][0].set_xlim(*change_limits(shown))
    strip_legend(legend_ax, placement_handles(PLACEMENTS, with_line=False))
    name = save_figure(fig, out, "fig07_model_choices")
    base = ", ".join(f"{SETUPS[n].lower()} {setups[n].baseline_mean():.3f}" for n in names)

    def spread(attack):
        """Largest gap between two setups in the change of one placement at one fraction."""
        return max(max(v) - min(v) for v in (
            [setups[n].vs_baseline[(attack, placement, fraction)]["change"] for n in names]
            for placement in PLACEMENTS for fraction in fractions))

    return name, ("How the results depend on the model choices: mean change in delivery ratio from each "
                  f"layout's own no-attack run (95% bootstrap intervals) in the {len(names)} setups. Every "
                  f"setup is compared with its own no-attack runs (mean delivery ratio: {base}). Between "
                  f"setups, the change for one placement and fraction differs by at most "
                  f"{spread('blackhole'):.2f} for silent blackholes and by up to {spread('depthspoof'):.2f} "
                  "for depth spoofers.")


def fig08(setups, out):
    setup = setups[MAIN_SETUP]
    attack = "blackhole"
    fractions = setup.fractions(attack)
    halves = [f for f in fractions if round(2 * f, 6) in fractions]
    bands = [p for p in PLACEMENTS if p != "random"]
    fig, axes, legend_ax = panel_grid(COLUMN_WIDTH, 3.3, 1, 1)
    ax = axes[0][0]
    results = {}
    for y, half in enumerate(halves):
        if y % 2 == 0:
            ax.axhspan(y - 0.5, y + 0.5, color="#f5f5f5", linewidth=0, zorder=0)
        for b, band in enumerate(bands):
            result = setup.compare_cells((attack, band, half), (attack, "random", round(2 * half, 6)))
            results[(band, half)] = result
            style = PLACEMENT_STYLE[band]
            point_with_interval(ax, result["difference"], y + (b - 1) * 0.24, result["ciLow"], result["ciHigh"],
                                style["color"], style["marker"])
    ax.axvline(0, color=INK, linewidth=0.6, zorder=1)
    ax.set_yticks(range(len(halves)))
    ax.set_yticklabels([f"{percent(h)} vs {percent(2 * h)}" for h in halves])
    ax.set_ylim(len(halves) + 0.05, -0.5)
    ax.grid(axis="x")
    ax.tick_params(axis="y", length=0)
    ax.set_ylabel("Bad nodes: in the band vs at random")
    ax.set_xlabel(f"Difference in delivery ratio (band {MINUS} random)")
    direction_hints(ax, "band does more", "random does more")
    handles = [Line2D([], [], color=PLACEMENT_STYLE[b]["color"], marker=PLACEMENT_STYLE[b]["marker"],
                      linestyle="none", markeredgecolor="white", markeredgewidth=0.5, label=b.capitalize())
               for b in bands]
    strip_legend(legend_ax, handles)
    name = save_figure(fig, out, "fig08_half_in_band_vs_double_random")
    top = results[("shallow", halves[-1])]
    ties = ", ".join(
        f"{sum(results[(b, h)]['ciLow'] <= 0 <= results[(b, h)]['ciHigh'] for h in halves)} for the {b} band"
        for b in bands)
    return name, (f"Silent blackholes in one depth band against twice as many placed at random, on the same "
                  f"{len(setup.seeds)} layouts (mean paired difference in delivery ratio, 95% bootstrap "
                  f"intervals). For {percent(halves[-1])} in the shallow band against "
                  f"{percent(2 * halves[-1])} at random the difference is {signed(top['difference'], 3)} "
                  f"{interval(top['ciLow'], top['ciHigh'])}. Of the {len(halves)} pairs, the interval "
                  f"includes 0 in {ties}. The pairs share layouts and bad nodes, so they are not "
                  "independent tests, and the intervals are not adjusted for the number of comparisons.")


def fig09(setups, out):
    setup = setups[MAIN_SETUP]
    placement = "shallow"
    colour = PLACEMENT_STYLE[placement]["color"]
    fractions = setup.fractions("depthspoof")
    assert fractions == setup.fractions("blackhole")
    cut, carried = [], []
    for f in fractions:
        spoof = setup.failures[("depthspoof", placement, f)]
        hole = setup.failures[("blackhole", placement, f)]
        # Same layouts and same bad nodes, so the same layouts are cut in both attacks.
        assert spoof["layoutsNoHonestPath"] == hole["layoutsNoHonestPath"], f
        # The note drawn in the figure says that blackholes deliver in none of them.
        if hole["deliveredDespiteNoHonestPath"] != 0:
            sys.exit(f"fig09: a blackhole layout with no honest path delivers at {percent(f)}; "
                     "the note in this figure would be wrong. Look at the data first.")
        cut.append(spoof["layoutsNoHonestPath"])
        carried.append(spoof["deliveredDespiteNoHonestPath"])
    fig, axes, legend_ax = panel_grid(COLUMN_WIDTH, 2.7, 1, 1)
    ax = axes[0][0]
    xs = range(len(fractions))
    ax.bar(xs, cut, width=0.62, color=tint(colour, 0.72), zorder=2)
    ax.bar(xs, carried, width=0.62, color=colour, zorder=3)
    ax.text(xs[-1], cut[-1] + 1, f"{carried[-1]} of {cut[-1]}", ha="center", va="bottom", fontsize=7)
    ax.set_xticks(list(xs))
    ax.set_xticklabels([f"{100 * f:g}" for f in fractions])
    ax.set_ylim(0, max(cut) * 1.18)
    ax.grid(axis="y")
    ax.tick_params(axis="x", length=0)
    ax.set_xlabel("Bad nodes in the shallow band (% of relays)")
    ax.set_ylabel(f"Layouts (of {len(setup.seeds)})")
    ax.text(0.03, 0.95, "With silent blackholes at the same\nnodes, none of these layouts delivers.",
            transform=ax.transAxes, ha="left", va="top", fontsize=7, color=MUTED)
    strip_legend(legend_ax, [Patch(facecolor=tint(colour, 0.72), label="No honest path left"),
                             Patch(facecolor=colour, label="...and still delivers under spoofing")])
    name = save_figure(fig, out, "fig09_spoofers_carry_packets")
    return name, (f"Shallow depth spoofers carry the packets themselves. Light bars: layouts in which the bad "
            f"nodes leave no path of honest relays from source to sink. Dark bars: how many of those "
            f"still deliver at least half of the packets under depth spoofing ({carried[-1]} of "
            f"{cut[-1]} at {percent(fractions[-1])}). With silent blackholes at the same nodes none of "
            f"them delivers. {len(setup.seeds)} layouts.")


# =====================================================================
# Tables
# =====================================================================

class Table:
    """A table as plain text cells. rows holds lists of cells; a plain string in rows is a
    heading that spans the table (used for the attack names). In LaTeX, wide = across both
    columns of a two-column paper, tight = smaller type and narrower gaps so it fits."""

    def __init__(self, name, caption, columns, align, rows, groups=(), notes="", wide=False, tight=False):
        self.name, self.caption, self.columns, self.align = name, caption, columns, align
        self.rows, self.groups, self.notes, self.wide, self.tight = rows, list(groups), notes, wide, tight
        assert len(columns) == len(align)
        assert all(isinstance(r, str) or len(r) == len(columns) for r in rows)


TEX_REPLACEMENTS = [("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_"),
                    (MINUS, "$-$"), ("×", r"$\times$"), ("<", "$<$"), ("–", "--"),
                    ("≥", r"$\geq$")]


def tex(text):
    for old, new in TEX_REPLACEMENTS:
        text = text.replace(old, new)
    # A cell that starts with "[" right after a line break would be read as an option of "\\".
    return "{[}" + text[1:] if text.startswith("[") else text


def write_tex(table, out):
    env = "table*" if table.wide else "table"
    n = len(table.columns)
    lines = [f"% Made by scripts/paper_figures.py. Needs \\usepackage{{booktabs}}.",
             f"\\begin{{{env}}}[t]", "\\centering", f"\\caption{{{tex(table.caption)}}}",
             f"\\label{{tab:{table.name.split('_', 1)[1].replace('_', '-')}}}",
             "\\footnotesize\\setlength{\\tabcolsep}{3pt}" if table.tight else "\\small",
             f"\\begin{{tabular}}{{@{{}}{table.align}@{{}}}}", "\\toprule"]
    if table.groups:
        cells, rules, col = [], [], 0
        for label, first, last in table.groups:
            cells += [""] * (first - col)
            cells.append(f"\\multicolumn{{{last - first + 1}}}{{c}}{{{tex(label)}}}")
            rules.append(f"\\cmidrule(lr){{{first + 1}-{last + 1}}}")
            col = last + 1
        cells += [""] * (n - col)
        lines += [" & ".join(cells) + r" \\", " ".join(rules)]
    lines += [" & ".join(tex(c) for c in table.columns) + r" \\", "\\midrule"]
    for i, row in enumerate(table.rows):
        if isinstance(row, str):
            if i:
                lines.append("\\addlinespace")
            lines.append(f"\\multicolumn{{{n}}}{{l}}{{\\textit{{{tex(row)}}}}} \\\\")
        else:
            lines.append(" & ".join(tex(c) for c in row) + r" \\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    if table.notes:
        lines += ["", "\\smallskip", f"\\parbox{{0.95\\linewidth}}{{\\footnotesize {tex(table.notes)}}}"]
    lines += [f"\\end{{{env}}}", ""]
    with open(os.path.join(out, f"{table.name}.tex"), "w") as fh:
        fh.write("\n".join(lines))


def write_csv(table, out):
    def plain(text):
        return text.replace(MINUS, "-").replace("–", "-").replace("×", "x").replace("≥", ">=")

    with open(os.path.join(out, f"{table.name}.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        if table.groups:
            head = [""] * len(table.columns)
            for label, first, last in table.groups:
                for c in range(first, last + 1):
                    head[c] = plain(label)
            w.writerow(head)
        w.writerow([plain(c) for c in table.columns])
        for row in table.rows:
            w.writerow([plain(row)] if isinstance(row, str) else [plain(c) for c in row])


def draw_table(table, out):
    """Draw the table as a picture in the booktabs style: three horizontal rules,
    no vertical lines."""
    size, note_size = 8, 7
    row_h, gap, margin = 0.185, 0.2, 0.06   # inches: row height, space between columns, outer margin
    fig = plt.figure(figsize=(4, 4))
    renderer = fig.canvas.get_renderer()

    def width(text, fontsize=size, style="normal"):
        item = fig.text(0, 0, text, fontsize=fontsize, fontstyle=style)
        w = item.get_window_extent(renderer).width / fig.dpi
        item.remove()
        return w

    n = len(table.columns)
    body = [r for r in table.rows if not isinstance(r, str)]
    widths = [max([width(table.columns[c])] + [width(r[c]) for r in body]) for c in range(n)]
    for label, first, last in table.groups:    # a group heading must fit over its columns
        have = sum(widths[first:last + 1]) + gap * (last - first)
        extra = (width(label) - have) / (last - first + 1)
        if extra > 0:
            for c in range(first, last + 1):
                widths[c] += extra
    lefts = [margin + sum(widths[:c]) + gap * c for c in range(n)]
    total_w = lefts[-1] + widths[-1] + margin

    notes = []
    if table.notes:
        per_inch = len(table.notes) / width(table.notes, note_size)
        notes = textwrap.wrap(table.notes, max(30, int(0.93 * per_inch * (total_w - 2 * margin))))
    heading_rows = sum(isinstance(r, str) for r in table.rows)
    n_lines = (1 if table.groups else 0) + 1 + len(table.rows)
    total_h = (2 * margin + n_lines * row_h + 0.07 * max(0, heading_rows - 1) + 0.1
               + (0.08 + 0.15 * len(notes) if notes else 0))
    fig.set_size_inches(total_w, total_h)

    def rule(y, x0=margin, x1=None, weight=0.5):
        x1 = total_w - margin if x1 is None else x1
        fig.add_artist(Line2D([x0 / total_w, x1 / total_w], [1 - y / total_h] * 2, color=INK, linewidth=weight))

    def put(text, c, y, fontsize=size, style="normal", span=None, align=None):
        align = align or table.align[c]
        x0 = lefts[c]
        x1 = (lefts[span] + widths[span]) if span is not None else lefts[c] + widths[c]
        x, ha = {"l": (x0, "left"), "r": (x1, "right"), "c": ((x0 + x1) / 2, "center")}[align]
        fig.text(x / total_w, 1 - y / total_h, text, fontsize=fontsize, fontstyle=style, ha=ha, va="center")

    y = margin
    rule(y, weight=0.9)
    if table.groups:
        y += row_h / 2
        for label, first, last in table.groups:
            put(label, first, y, span=last, align="c")
            rule(y + row_h / 2, lefts[first], lefts[last] + widths[last], weight=0.4)
        y += row_h / 2
    y += row_h / 2 + 0.02
    for c, label in enumerate(table.columns):
        put(label, c, y)
    y += row_h / 2 + 0.02
    rule(y)
    y += 0.03
    for i, row in enumerate(table.rows):
        if isinstance(row, str):
            y += 0.07 if i else 0.0     # a little air above every heading but the first
            put(row, 0, y + row_h / 2, style="italic", span=n - 1, align="l")
        else:
            for c, cell in enumerate(row):
                put(cell, c, y + row_h / 2)
        y += row_h
    y += 0.03
    rule(y, weight=0.9)
    y += 0.08
    for line in notes:
        y += 0.075
        fig.text(margin / total_w, 1 - y / total_h, line, fontsize=note_size, color=MUTED, ha="left", va="center")
        y += 0.075
    save_figure(fig, out, table.name)


def write_table(table, out):
    write_tex(table, out)
    write_csv(table, out)
    draw_table(table, out)
    return table.name, table.caption + (" " + table.notes if table.notes else "")


def interval_note(setup):
    return (f"Means over {len(setup.seeds)} connected layouts. 95% CI: percentile bootstrap over layouts "
            f"({pa.BOOTSTRAP_RESAMPLES:,} resamples), not adjusted for the number of comparisons.")


def tab01(setups, out):
    setup = setups[MAIN_SETUP]
    cfg = setup.config
    n_layouts = len(setup.seeds) + len(setup.left_out)
    assert cfg["equalBands"] == "1" and cfg["legacyNewPacketTest"] == "0"
    by_setup = {name: sorted({percent(f) for f in s.fractions("blackhole")}, key=lambda t: float(t[:-1]))
                for name, s in setups.items()}
    rows = [
        ["Relay nodes", f"{cfg['relays']}, split evenly between the depth bands"],
        ["Region", f"{cfg['width']} × {cfg['length']} × {cfg['depth']} m"],
        ["Acoustic range", f"{cfg['range']} m"],
        ["Packets per run", cfg["packets"]],
        ["Random layouts", f"{n_layouts} ({len(setup.seeds)} connected; {len(setup.left_out)} left out)"],
        ["Attacks", ", ".join(a.lower() for a in ATTACKS.values())],
        ["Placement of bad nodes", ", ".join(PLACEMENTS)],
        ["Bad nodes (% of relays)", ", ".join(t[:-1] for t in by_setup[MAIN_SETUP])],
        ["Position claimed by a spoofer", f"{cfg['spoofMargin']} m above the shallowest relay in its range"],
        ["Longest holding time", f"{cfg['maxHold']} s"],
        ["Suppressed node may forward a later copy", "yes" if cfg["suppressedIsFinal"] == "0" else "no"],
        ["Random packet loss", "none" if float(cfg["loss"]) == 0 else f"{100 * float(cfg['loss']):g}%"],
        ["Failed layout", f"fewer than {100 * pa.FAIL_BELOW:g}% of the packets delivered"],
    ]
    for name, other in setups.items():
        if name == MAIN_SETUP:
            continue
        changed = [f"{k} = {v}" for k, v in other.config.items() if v != cfg[k]]
        rows.append([f"Variant: {SETUPS[name].lower()}",
                     f"{', '.join(changed)}; bad nodes {', '.join(t[:-1] for t in by_setup[name])}%"])
    return write_table(Table(
        "tab01_parameters", "Simulation parameters.", ["Parameter", "Value"], "ll", rows, wide=True,
        notes="The first rows describe the default setup. Each variant changes one setting and has its "
              "own no-attack runs."), out)


def tab02(setups, out):
    setup = setups[MAIN_SETUP]
    rows = []
    for attack, title in ATTACKS.items():
        rows.append(title)
        for fraction in MAIN_FRACTIONS:
            for p, placement in enumerate(PLACEMENTS):
                r = setup.vs_baseline[(attack, placement, fraction)]
                rows.append([percent(fraction) if p == 0 else "", placement.capitalize(), f"{r['attackPdr']:.3f}",
                             signed(r["change"]), interval(r["ciLow"], r["ciHigh"]),
                             str(r["failAttack"]), p_value(r["mcnemarP"])])
    return write_table(Table(
        "tab02_main_results",
        "Delivery ratio under attack, and its change from each layout's own no-attack run.",
        ["Bad nodes", "Placement", "Delivery", "Change", "95% CI", "Failed", "p"], "llrrcrr", rows, wide=True,
        notes=f"{interval_note(setup)} With no attack the mean delivery ratio is {setup.baseline_mean():.3f} "
              f"and {setup.baseline_failed()} layouts fail. Failed: layouts that deliver fewer than half of "
              "the packets. p: exact McNemar test on failed / not failed against the no-attack runs."), out)


def tab03(setups, out):
    setup = setups[MAIN_SETUP]
    fractions = setup.fractions("blackhole")
    assert fractions == setup.fractions("depthspoof")
    rows = []
    for attack, title in ATTACKS.items():
        rows.append(title)
        for placement in PLACEMENTS:
            rows.append([placement.capitalize()]
                        + [f"{setup.vs_baseline[(attack, placement, f)]['attackPdr']:.2f}" for f in fractions])
    return write_table(Table(
        "tab03_delivery_grid", "Mean delivery ratio for every placement and percentage of bad relays.",
        ["Placement"] + [f"{100 * f:g}" for f in fractions], "l" + "r" * len(fractions), rows,
        groups=[("Bad nodes (% of relays)", 1, len(fractions))], wide=True,
        notes=f"Means over {len(setup.seeds)} connected layouts. With no attack the mean delivery ratio "
              f"is {setup.baseline_mean():.2f}."), out)


def tab04(setups, out):
    setup = setups[MAIN_SETUP]
    pairs = [(a, b) for i, a in enumerate(PLACEMENTS) for b in PLACEMENTS[i + 1:]]
    rows = []
    for attack, title in ATTACKS.items():
        rows.append(title)
        for fraction in DIFFERENCE_FRACTIONS:
            for k, (a, b) in enumerate(pairs):
                r = setup.differences[(pa.cell_name((attack, a, fraction)), pa.cell_name((attack, b, fraction)))]
                rows.append([percent(fraction) if k == 0 else "", f"{a.capitalize()} {MINUS} {b}",
                             f"{r['pdrA']:.3f}", f"{r['pdrB']:.3f}", signed(r["difference"]),
                             interval(r["ciLow"], r["ciHigh"]), f"{r['failA']} / {r['failB']}",
                             p_value(r["mcnemarP"])])
    return write_table(Table(
        "tab04_placement_differences", "Placements compared on the same layouts (A minus B).",
        ["Bad nodes", f"A {MINUS} B", "Delivery A", "Delivery B", "Difference", "95% CI", "Failed A / B", "p"],
        "llrrrccr", rows, wide=True,
        notes=f"{interval_note(setup)} A negative difference means that placement A delivers less, so it "
              "does more damage. p: exact McNemar test on failed / not failed."), out)


def tab05(setups, out):
    blocks = [("depthspoof", 0.1), ("depthspoof", 0.2), ("blackhole", 0.2)]
    rows = []
    for name, setup in setups.items():
        row = [SETUPS[name], f"{setup.baseline_mean():.3f}"]
        for attack, fraction in blocks:
            row += [f"{setup.vs_baseline[(attack, p, fraction)]['attackPdr']:.3f}" for p in PLACEMENTS]
        rows.append(row)
    groups = [(f"{ATTACKS[a]}, {percent(f)}", 2 + 4 * i, 5 + 4 * i) for i, (a, f) in enumerate(blocks)]
    main = setups[MAIN_SETUP]
    return write_table(Table(
        "tab05_model_choices", "Mean delivery ratio in the four setups.",
        ["Setup", "No attack"] + [p.capitalize() for p in PLACEMENTS] * len(blocks), "lr" + "r" * 12, rows,
        groups=groups, wide=True, tight=True,
        notes=f"Means over {len(main.seeds)} connected layouts. Each setup changes one setting of the "
              "default setup and is compared with its own no-attack runs."), out)


def tab06(setups, out):
    setup = setups[MAIN_SETUP]
    fraction = 0.2
    rows = []
    for attack, title in ATTACKS.items():
        rows.append(f"{title}, {percent(fraction)} bad nodes")
        for placement in PLACEMENTS:
            f = setup.failures[(attack, placement, fraction)]
            rows.append([placement.capitalize(), str(f["failed"]), str(f["failedNoHonestPath"]),
                         str(f["failedHonestPath"]), str(f["failedAllSinkNbrsBad"]),
                         str(f["failedAllSourceNbrsBad"]), str(f["layoutsNoHonestPath"]),
                         str(f["deliveredDespiteNoHonestPath"])])
    return write_table(Table(
        "tab06_failure_causes", f"Why layouts fail at {percent(fraction)} bad relays.",
        ["Placement", "Failed", "No honest path", "Honest path", "All sink nbrs bad", "All source nbrs bad",
         "Cut layouts", "Cut, delivers"], "lrrrrrrr", rows,
        groups=[("Failed layouts", 1, 5), ("All layouts", 6, 7)], wide=True, tight=True,
        notes=f"Counts of the {len(setup.seeds)} connected layouts; {setup.baseline_failed()} fail with no "
              "attack. Failed: fewer than half of the packets delivered. No honest path: the bad nodes leave "
              "no path of honest relays from source to sink. All sink (source) nbrs bad: every relay in "
              "range of the sink (source) is bad. Cut layouts: layouts with no honest path, failed or not; "
              "Cut, delivers: those that still deliver at least half of the packets."), out)


# =====================================================================
# Main
# =====================================================================

# name -> (function, short description, setups it needs)
ALL = [MAIN_SETUP]
OUTPUTS = {
    "fig01": (fig01, "Delivery ratio against % bad nodes, lines with shaded 95% intervals", ALL),
    "fig01b": (fig01b, "The same with whiskers instead of shaded intervals", ALL),
    "fig01c": (fig01c, "The same as small panels, one placement highlighted in each", ALL),
    "fig02": (fig02, "Change from each layout's own baseline at 5, 10, 20% (forest plot)", ALL),
    "fig03": (fig03, "Paired differences between placements at 10 and 20% (forest plot)", ALL),
    "fig04": (fig04, "Heat map of delivery ratio: placement by % bad nodes", ALL),
    "fig05": (fig05, "Why layouts fail: cut network or honest path still there (stacked bars)", ALL),
    "fig06": (fig06, "All-or-nothing outcomes of the layouts (stacked bars)", ALL),
    "fig07": (fig07, "The four setups side by side (forest plot)", list(SETUPS)),
    "fig08": (fig08, "A band at x% against random at 2x% (forest plot)", ALL),
    "fig09": (fig09, "Shallow spoofers deliver the packets themselves (bars)", ALL),
    "tab01": (tab01, "Simulation parameters", list(SETUPS)),
    "tab02": (tab02, "Main results at 5, 10, 20%: delivery, change, interval, failures", ALL),
    "tab03": (tab03, "Delivery ratio for the whole grid (compact)", ALL),
    "tab04": (tab04, "Paired differences between placements at 10 and 20%", ALL),
    "tab05": (tab05, "Delivery ratio in the four setups", list(SETUPS)),
    "tab06": (tab06, "Failure causes at 20%", ALL),
}


def write_readme(out, captions):
    lines = ["# Paper figures and tables", "",
             "Made by `python3 scripts/paper_figures.py` from the runs in `results/final/`. Every figure is "
             "a vector PDF (for the paper) and a 300 dpi PNG; every table is LaTeX (`.tex`, needs the "
             "`booktabs` package), CSV, and a picture (PDF and PNG). `settings.txt` records the inputs and "
             "settings. Several outputs show the same result in different ways: pick the ones the paper "
             "needs. The captions below are suggestions; the numbers in them are filled in by the script.",
             ""]
    for name, (stem, caption) in captions.items():
        lines += [f"## {stem}", ""]
        if name.startswith("fig"):
            lines += [f"![{stem}]({stem}.png)", ""]
        else:
            lines += [f"![{stem}]({stem}.png)", "", f"LaTeX: [`{stem}.tex`]({stem}.tex), "
                      f"cells: [`{stem}.csv`]({stem}.csv)", ""]
        lines += [f"**Suggested caption.** {caption}", ""]
    with open(os.path.join(out, "README.md"), "w") as fh:
        fh.write("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--final-dir", default=os.path.join(REPO, "results", "final"),
                    help="folder with one sub-folder per setup (default: results/final)")
    ap.add_argument("--out", default=os.path.join(REPO, "results", "figures-paper"), help="output folder")
    ap.add_argument("--only", nargs="+", metavar="NAME", help="make only these, e.g. fig01 tab02 (see --list)")
    ap.add_argument("--font", choices=sorted(FONTS), default="sans",
                    help="sans = Arial-like lettering (default), serif = Times-like")
    ap.add_argument("--list", action="store_true", help="list what can be made and exit")
    a = ap.parse_args()

    if a.list:
        for name, (_, description, _) in OUTPUTS.items():
            print(f"{name:7} {description}")
        return
    wanted = a.only or list(OUTPUTS)
    unknown = [n for n in wanted if n not in OUTPUTS]
    if unknown:
        sys.exit(f"Unknown name(s) {unknown}. Use --list to see the names.")

    font = apply_style(a.font)
    needed = [s for s in SETUPS if any(s in OUTPUTS[n][2] for n in wanted)]
    setups = load_setups(a.final_dir, needed)
    for name, setup in setups.items():
        print(f"{name}: {len(setup.seeds)} layouts used, {len(setup.left_out)} left out {setup.left_out}; "
              "paired tables match the runs.")
    os.makedirs(a.out, exist_ok=True)

    captions = {}
    for name in wanted:
        captions[name] = OUTPUTS[name][0](setups, a.out)    # (file name without extension, caption)
        print(f"wrote {captions[name][0]}")

    if wanted != list(OUTPUTS):
        # A partial run must not replace the list of everything with a list of a few.
        print(f"\nWrote {len(wanted)} output(s) to {a.out}. README.md and settings.txt are only "
              "rewritten by a full run (without --only).")
        return
    write_readme(a.out, captions)
    with open(os.path.join(a.out, "settings.txt"), "w") as fh:
        fh.write("paper_figures.py\n")
        fh.write(f"made: {' '.join(wanted)}\n")
        for name, setup in setups.items():
            fh.write(f"setup {name}: {setup.config}\n")
            fh.write(f"  inputs: {[os.path.relpath(p, REPO) for p in setup.inputs]} and paired/*.csv\n")
            fh.write(f"  layouts used: {len(setup.seeds)}; left out as disconnected: {setup.left_out}\n")
        fh.write(f"FAIL_BELOW={pa.FAIL_BELOW} CONFIDENCE={pa.CONFIDENCE} "
                 f"BOOTSTRAP_RESAMPLES={pa.BOOTSTRAP_RESAMPLES} BOOTSTRAP_SEED={pa.BOOTSTRAP_SEED}\n")
        fh.write(f"font: {font} ({a.font})\n")
        fh.write(f"python {platform.python_version()}, matplotlib {matplotlib.__version__}\n")
    print(f"\nWrote {len(wanted)} outputs, README.md and settings.txt to {a.out}")


if __name__ == "__main__":
    main()
