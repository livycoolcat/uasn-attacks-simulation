#!/usr/bin/env python3
"""
Paired analysis of UasnDbr results: every layout (seed) is compared with its
own no-attack run, and with itself under another placement, instead of
comparing group averages.

  python3 scripts/paired_analysis.py results/blackhole.csv results/depthspoof.csv
  python3 scripts/paired_analysis.py results/blackhole.csv \\
      --compare blackhole/shallow/0.1 blackhole/random/0.2

It prints three tables and writes them to <out>/ (default: a "paired" folder
next to the first CSV):

  vs_baseline.csv            one row per attack x placement x fraction: the mean
                             change in delivery ratio from each layout's own
                             baseline, a 95% interval, and how many layouts fail
  placement_differences.csv  one row per pair of placements at the same fraction,
                             and one per --compare: mean difference, 95% interval
  failures.csv               the failed layouts of every cell, split by whether a
                             path of honest relays still exists and whether every
                             relay next to the sink (or the source) is bad
  settings.txt               inputs and settings, so the tables can be reproduced

Definitions

- Layouts whose baseline has reachable=0 (no path even with every node
  honest) are left out, as in analyze.py.
- "change" is the mean over layouts of (delivery ratio under attack) minus
  (delivery ratio of the same layout with no attack). Negative = damage.
- The 95% interval is a percentile bootstrap interval: the layouts are
  resampled with replacement BOOTSTRAP_RESAMPLES times and the middle 95% of
  the resampled means is reported. An interval that contains 0 means the data
  cannot tell the two cases apart.
- A layout "fails" when it delivers less than FAIL_BELOW of the packets sent.
- mcnemarP is the exact McNemar test on fail / not fail, which only looks at
  the layouts where the two cases disagree.
- Intervals and p-values are NOT adjusted for the number of comparisons, and
  cells of one placement share bad nodes (the 10% set contains the 5% set), so
  they are not independent of each other.

All input rows must come from the same setup (same relays, box, range, loss,
suppressedIsFinal, ...). The script stops if they do not: analyse one setup at
a time. Needs only the Python standard library.
"""

import argparse
import csv
import math
import os
import platform
import random
import statistics
import sys
from collections import defaultdict

# ---- analysis settings (written to settings.txt with every result) ----
FAIL_BELOW = 0.5              # a layout fails if delivered < FAIL_BELOW * sent
CONFIDENCE = 0.95             # level of the bootstrap intervals
BOOTSTRAP_RESAMPLES = 10000
BOOTSTRAP_SEED = 12345        # fixed, so the same input gives the same intervals

PLACEMENT_ORDER = ["random", "shallow", "middle", "deep"]

# Columns that describe the setup of a run. Every input row must agree on all
# of them. Older CSVs do not have the newest columns; a column that is missing
# from a file counts as its own value, so old and new files cannot be mixed.
CONFIG_COLUMNS = [
    "relays", "range", "width", "length", "depth", "packets",
    "legacyNewPacketTest", "suppressedIsFinal", "equalBands", "spoofMargin",
    "loss", "maxHold",
]
ABSENT = "(column absent)"

INT_COLUMNS = ["run", "bad", "sent", "delivered", "reachable", "srcNeighbours", "sinkNeighbours",
               "badInRangeOfSink"]
FLOAT_COLUMNS = ["fractionAsked", "dropProb", "pdr"]
# Only written by newer versions of UasnDbr. honestPath = 1 if a path of honest
# relays from the source up to the sink still exists once the bad nodes are
# removed. Without these two columns the honest-path and source-neighbour
# columns of the failure table are left empty.
OPTIONAL_INT_COLUMNS = ["honestPath", "badInRangeOfSource"]


def attack_label(row):
    """Grayhole runs with different drop probabilities are different attacks."""
    if row["attack"] == "grayhole":
        return f"grayhole:{row['dropProb']:g}"
    return row["attack"]


def load(paths):
    """Read the CSVs into typed rows. Identical rows that appear twice (the
    baselines are in every file) are kept once; conflicting ones are an error."""
    seen = {}
    for path in paths:
        if not os.path.isfile(path):
            sys.exit(f"'{path}' is not a file. Give the CSV file(s) themselves "
                     "(ls shows what is in a folder).")
        with open(path, newline="") as fh:
            reader = csv.DictReader(fh)
            missing = [c for c in INT_COLUMNS + FLOAT_COLUMNS + ["attack", "placement"]
                       if c not in reader.fieldnames]
            if missing:
                sys.exit(f"{path}: missing column(s) {missing}")
            for line_no, raw in enumerate(reader, start=2):
                if None in raw or None in raw.values():
                    sys.exit(f"{path} line {line_no}: wrong number of columns. Was this file "
                             "written by two different versions of UasnDbr?")
                row = dict(raw)
                for c in INT_COLUMNS:
                    row[c] = int(raw[c])
                for c in FLOAT_COLUMNS:
                    row[c] = float(raw[c])
                # Recompute the delivery ratio from the counts (the CSV value is
                # rounded) and check that the two agree.
                if row["sent"] <= 0:
                    sys.exit(f"{path} line {line_no}: sent={row['sent']}")
                if abs(row["pdr"] - row["delivered"] / row["sent"]) > 1e-4:
                    sys.exit(f"{path} line {line_no}: pdr={raw['pdr']} does not match "
                             f"delivered/sent = {row['delivered']}/{row['sent']}")
                row["pdr"] = row["delivered"] / row["sent"]
                for c in OPTIONAL_INT_COLUMNS:
                    row[c] = int(raw[c]) if c in raw else None
                row["config"] = tuple(raw.get(c, ABSENT) for c in CONFIG_COLUMNS)
                row["label"] = attack_label(row)
                # The setup is part of the key, so a mix of setups reaches
                # check_one_setup() and gets its clearer message.
                key = (row["config"], row["label"], row["placement"],
                       round(row["fractionAsked"], 6), row["run"])
                if key in seen:
                    if seen[key] != row:
                        sys.exit(f"{path} line {line_no}: seed {row['run']} of {row['label']}/"
                                 f"{row['placement']}/{row['fractionAsked']:g} appears twice with "
                                 "different results")
                    continue
                seen[key] = row
    if not seen:
        sys.exit("No rows found.")
    return list(seen.values())


def check_one_setup(rows):
    for i, column in enumerate(CONFIG_COLUMNS):
        values = sorted({r["config"][i] for r in rows})
        if len(values) > 1:
            hint = (" Files written before that column existed cannot be mixed with newer ones: "
                    "re-run the old grid with the current UasnDbr.") if ABSENT in values else ""
            sys.exit(f"The input mixes different setups: column '{column}' has the values {values}. "
                     "Analyse one setup at a time (each needs its own baselines)." + hint)
    return dict(zip(CONFIG_COLUMNS, rows[0]["config"]))


def bootstrap_interval(values, label):
    """Percentile bootstrap interval for the mean of one value per layout.
    Layouts are the independent units, so whole layouts are resampled. The
    random stream depends only on the seed and the label, so one comparison
    gives the same interval whatever else is in the input."""
    rng = random.Random(f"{BOOTSTRAP_SEED}/{label}")
    n = len(values)
    means = sorted(statistics.fmean(rng.choices(values, k=n)) for _ in range(BOOTSTRAP_RESAMPLES))
    low = means[math.floor((1 - CONFIDENCE) / 2 * BOOTSTRAP_RESAMPLES)]
    high = means[math.ceil((1 + CONFIDENCE) / 2 * BOOTSTRAP_RESAMPLES) - 1]
    return low, high


def mcnemar_exact(only_a, only_b):
    """Two-sided exact McNemar test. only_a / only_b = number of layouts that
    fail in case A but not B / in B but not A. Under 'no difference' each of
    those layouts is equally likely to fall on either side."""
    n = only_a + only_b
    if n == 0:
        return 1.0
    k = min(only_a, only_b)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def failed(row):
    return row["delivered"] < FAIL_BELOW * row["sent"]


def compare(case_a, case_b, seeds, label):
    """Paired comparison of two cases (dicts seed -> row) over the same layouts."""
    diffs = [case_a[s]["pdr"] - case_b[s]["pdr"] for s in seeds]
    low, high = bootstrap_interval(diffs, label)
    fail_a = {s for s in seeds if failed(case_a[s])}
    fail_b = {s for s in seeds if failed(case_b[s])}
    return {
        "pdrA": statistics.fmean(case_a[s]["pdr"] for s in seeds),
        "pdrB": statistics.fmean(case_b[s]["pdr"] for s in seeds),
        "difference": statistics.fmean(diffs),
        "ciLow": low,
        "ciHigh": high,
        "failA": len(fail_a),
        "failB": len(fail_b),
        "failBoth": len(fail_a & fail_b),
        "failOnlyA": len(fail_a - fail_b),
        "failOnlyB": len(fail_b - fail_a),
        "mcnemarP": mcnemar_exact(len(fail_a - fail_b), len(fail_b - fail_a)),
    }


def cell_name(key):
    label, placement, fraction = key
    return f"{label}/{placement}/{fraction:g}"


def parse_cell(text, cells):
    parts = text.split("/")
    if len(parts) != 3:
        sys.exit(f"--compare: '{text}' should look like blackhole/shallow/0.1")
    key = (parts[0], parts[1], round(float(parts[2]), 6))
    if key not in cells:
        sys.exit(f"--compare: no runs for '{text}'. Cells in the input: "
                 + ", ".join(cell_name(k) for k in sorted(cells)))
    return key


SIGNED_COLUMNS = ["change", "difference", "ciLow", "ciHigh"]


def fmt(column, value):
    if value is None:
        return ""
    if column == "mcnemarP":
        return f"{value:.3f}" if value >= 0.001 else f"{value:.1e}"
    if column in SIGNED_COLUMNS:
        return f"{value:+.3f}"   # the sign stays visible even when it rounds to 0.000
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def emit(title, columns, table, path):
    """Print a table and write the same rows as CSV."""
    print(f"\n== {title}")
    text = [[fmt(c, r[c]) for c in columns] for r in table]
    widths = [max(len(c), *(len(t[i]) for t in text)) for i, c in enumerate(columns)]
    print("  ".join(c.rjust(w) for c, w in zip(columns, widths)))
    for t in text:
        print("  ".join(v.rjust(w) for v, w in zip(t, widths)))
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(columns)
        w.writerows(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="+", help="result CSVs from run_experiments.py (one setup)")
    ap.add_argument("--out", default=None, help="output folder (default: 'paired' next to the first CSV)")
    ap.add_argument("--compare", nargs=2, action="append", default=[], metavar=("A", "B"),
                    help="extra paired comparison of two cells, each written attack/placement/fraction, "
                         "e.g. --compare blackhole/shallow/0.1 blackhole/random/0.2 (can be repeated)")
    a = ap.parse_args()
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.csv[0])), "paired")

    rows = load(a.csv)
    setup = check_one_setup(rows)

    # ---- baselines: exactly one no-attack run per layout ----
    baseline = {r["run"]: r for r in rows if r["attack"] == "none"}
    if not baseline:
        sys.exit("No baseline rows (attack=none) in the input.")
    attack_rows = [r for r in rows if r["attack"] != "none"]
    if not attack_rows:
        sys.exit("No attack rows in the input.")
    no_baseline = sorted({r["run"] for r in attack_rows} - set(baseline))
    if no_baseline:
        sys.exit(f"Attack runs without a baseline for seed(s) {no_baseline}.")
    unreachable = sorted(s for s, r in baseline.items() if r["reachable"] == 0)
    seeds = sorted(s for s, r in baseline.items() if r["reachable"] == 1)
    if len(seeds) < 2:
        sys.exit("Fewer than two connected layouts: nothing to compare.")

    # ---- cells: attack x placement x fraction -> {seed: row} ----
    cells = defaultdict(dict)
    for r in attack_rows:
        cells[(r["label"], r["placement"], round(r["fractionAsked"], 6))][r["run"]] = r
    for key, runs in cells.items():
        missing = sorted(set(seeds) - set(runs))
        if missing:
            sys.exit(f"{cell_name(key)} has no run for seed(s) {missing}. A paired comparison needs "
                     "every layout in every cell: finish the runs first (re-run the same "
                     "run_experiments.py command).")

    def order(key):
        label, placement, fraction = key
        p = PLACEMENT_ORDER.index(placement) if placement in PLACEMENT_ORDER else len(PLACEMENT_ORDER)
        return (label, fraction, p, placement)

    keys = sorted(cells, key=order)
    have_path = all(r["honestPath"] is not None for r in rows)
    have_source = all(r["badInRangeOfSource"] is not None for r in rows)
    os.makedirs(out, exist_ok=True)

    print(f"Layouts: {len(baseline)} seeds, {len(unreachable)} left out as disconnected "
          f"{unreachable}, {len(seeds)} used.")
    base_fail = sorted(s for s in seeds if failed(baseline[s]))
    print(f"Baseline (no attack): mean delivery ratio "
          f"{statistics.fmean(baseline[s]['pdr'] for s in seeds):.3f}; "
          f"{sum(baseline[s]['delivered'] == baseline[s]['sent'] for s in seeds)} layouts deliver every packet; "
          f"{len(base_fail)} fail (seeds {base_fail}).")
    print(f"A layout fails if it delivers less than {FAIL_BELOW:g} of the packets sent. Intervals: "
          f"{CONFIDENCE:.0%} percentile bootstrap over layouts, {BOOTSTRAP_RESAMPLES} resamples, "
          "not adjusted for the number of comparisons.")

    # ---- table 1: every cell against each layout's own baseline ----
    table = []
    for key in keys:
        label, placement, fraction = key
        cell = cells[key]
        c = compare(cell, baseline, seeds, f"{cell_name(key)} vs baseline")
        bad = sorted({cell[s]["bad"] for s in seeds})
        table.append({
            "attack": label, "placement": placement, "percentBad": f"{100 * fraction:g}",
            "badNodes": str(bad[0]) if len(bad) == 1 else f"{bad[0]}-{bad[-1]}",
            "layouts": len(seeds),
            "baselinePdr": c["pdrB"], "attackPdr": c["pdrA"],
            "change": c["difference"], "ciLow": c["ciLow"], "ciHigh": c["ciHigh"],
            "failBaseline": c["failB"], "failAttack": c["failA"],
            "newlyFailing": c["failOnlyA"], "recovered": c["failOnlyB"], "mcnemarP": c["mcnemarP"],
            "deliverAll": sum(cell[s]["delivered"] == cell[s]["sent"] for s in seeds),
            "deliverNone": sum(cell[s]["delivered"] == 0 for s in seeds),
        })
    emit("Each cell against each layout's own baseline (change = attack - baseline)",
         list(table[0]), table, os.path.join(out, "vs_baseline.csv"))

    # ---- table 2: placement against placement at the same fraction, and --compare ----
    pairs = []
    for label, fraction in sorted({(k[0], k[2]) for k in keys}):
        here = [k for k in keys if k[0] == label and k[2] == fraction]
        pairs += [(here[i], here[j]) for i in range(len(here)) for j in range(i + 1, len(here))]
    pairs += [(parse_cell(x, cells), parse_cell(y, cells)) for x, y in a.compare]
    table = []
    for key_a, key_b in pairs:
        c = compare(cells[key_a], cells[key_b], seeds, f"{cell_name(key_a)} vs {cell_name(key_b)}")
        table.append({"A": cell_name(key_a), "B": cell_name(key_b), "layouts": len(seeds), **c})
    if table:
        emit("Named differences, paired by layout (difference = A - B; negative = A delivers less)",
             list(table[0]), table, os.path.join(out, "placement_differences.csv"))

    # ---- table 3: why layouts fail ----
    # failed = failedNoHonestPath + failedHonestPath. A layout with no honest
    # path cannot deliver through honest relays under any routing protocol;
    # failedHonestPathOkAtBaseline are the failures that only the attack's
    # effect on DBR explains (a path exists and the layout works unattacked).
    table = []
    for key in keys:
        label, placement, fraction = key
        cell = cells[key]
        fails = [s for s in seeds if failed(cell[s])]
        row = {
            "attack": label, "placement": placement, "percentBad": f"{100 * fraction:g}",
            "layouts": len(seeds), "failed": len(fails),
            "failedAlsoAtBaseline": sum(failed(baseline[s]) for s in fails),
            "failedNoHonestPath": None, "failedHonestPath": None, "failedHonestPathOkAtBaseline": None,
            "failedAllSinkNbrsBad": sum(cell[s]["badInRangeOfSink"] == cell[s]["sinkNeighbours"] for s in fails),
            "failedAllSourceNbrsBad": None,
            "layoutsNoHonestPath": None, "deliveredDespiteNoHonestPath": None,
        }
        if have_path:
            cut = [s for s in seeds if cell[s]["honestPath"] == 0]
            with_path = [s for s in fails if cell[s]["honestPath"] == 1]
            row["failedNoHonestPath"] = len(fails) - len(with_path)
            row["failedHonestPath"] = len(with_path)
            row["failedHonestPathOkAtBaseline"] = sum(not failed(baseline[s]) for s in with_path)
            row["layoutsNoHonestPath"] = len(cut)
            row["deliveredDespiteNoHonestPath"] = sum(not failed(cell[s]) for s in cut)
        if have_source:
            row["failedAllSourceNbrsBad"] = sum(
                cell[s]["badInRangeOfSource"] == cell[s]["srcNeighbours"] for s in fails)
        table.append(row)
    emit("Failed layouts of each cell", list(table[0]), table, os.path.join(out, "failures.csv"))
    if not have_path:
        print("\nNOTE: these CSVs have no 'honestPath' column, so the honest-path columns are empty. "
              "Re-run the grid with the current UasnDbr to get it.")

    with open(os.path.join(out, "settings.txt"), "w") as fh:
        fh.write("paired_analysis.py\n")
        fh.write(f"inputs: {[os.path.abspath(p) for p in a.csv]}\n")
        fh.write(f"setup: {setup}\n")
        fh.write(f"layouts used: {len(seeds)}; left out as disconnected: {unreachable}\n")
        fh.write(f"FAIL_BELOW={FAIL_BELOW} CONFIDENCE={CONFIDENCE} "
                 f"BOOTSTRAP_RESAMPLES={BOOTSTRAP_RESAMPLES} BOOTSTRAP_SEED={BOOTSTRAP_SEED}\n")
        fh.write(f"extra comparisons: {a.compare}\n")
        fh.write(f"python {platform.python_version()}\n")
    print(f"\nWrote vs_baseline.csv, placement_differences.csv, failures.csv and settings.txt to {out}")


if __name__ == "__main__":
    main()
