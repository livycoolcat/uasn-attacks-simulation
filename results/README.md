# Results

Saved simulation output for the report. Experiment CSVs from
`scripts/run_experiments.py` and graphs from `scripts/analyze.py` also go here
(for example `results/blackhole.csv` and `results/figures/`).

## Fix 1: original vs fixed new-packet test in DBR

Aqua-Sim NG's DBR decided "this packet is new from my own application" by a
forward count of zero. The source never increments that count, so the
source's neighbours also saw zero, added a second, empty DBR header and read
packet ID 0 for every packet. DBR forwards each ID once, so packets 2-50 were
dropped as duplicates. The fix tests header direction instead (the channel
marks every received copy UP). See the main README for details.

Same layout, no attackers, 50 packets from source to sink:

| Seed | Original test: delivered | Original: tx per delivered | Fixed test: delivered | Fixed: tx per delivered |
|---|---|---|---|---|
| 1 | 1 / 50 | 102 | 50 / 50 | 37.8 |
| 2 | 1 / 50 | 115 | 50 / 50 | 62.9 |
| 3 | 1 / 50 | 118 | 50 / 50 | 59.5 |

Files:

- `fix1_before.txt`: full output of `./ns3 run "UasnDbr --RngRun=1 --legacyNewPacketTest=1"`
- `fix1_after.txt`: full output of `./ns3 run "UasnDbr --RngRun=1"`
- `fix1_comparison.csv`: CSV lines for seeds 1-3, both versions (`legacyNewPacketTest` column: 1 = original, 0 = fixed)

To reproduce, from `~/ns3-workspace/ns-allinone-3.41/ns-3.41`:

```bash
./ns3 run "UasnDbr --RngRun=1 --legacyNewPacketTest=1"   # original
./ns3 run "UasnDbr --RngRun=1"                           # fixed
```

## Pilot: silent blackhole vs depth spoofing (Nov 20)

`pilot_depthspoof.csv`: 30 seeds x {blackhole, depthspoof} x 4 placements x
{5, 10, 20, 30}% x `suppressedIsFinal` {0, 1}, default 300 x 300 x 500 m box,
100 relays, 100 m range. A pilot to check that the spoofing attack behaves
sensibly, not final results. Each DBR variant has its own baseline rows (the
`suppressedIsFinal` column), so filter on it before averaging.

## Final runs (Dec 2026)

One folder per setup under `results/final/`, each with its own baselines.
Every run uses 100 seeds, 100 relays in 300 x 300 x 500 m, a 100 m range, equal
bands and `--spoofMargin=10` (the defaults). The CSVs have the newest columns
(`loss`, `maxHold`, `badInRangeOfSource`, `honestPath`), so they cannot be
mixed with older files.

| Folder | Setup | Bad-node fractions |
|---|---|---|
| `final/default/` | the defaults: `--suppressedIsFinal=0`, `--maxHold=0.8`, no loss | 2% steps up to 20%, plus 5% |
| `final/suppressedIsFinal1/` | `--suppressedIsFinal=1`: a suppressed node stays quiet (Zuba et al.) | 5, 10, 20% |
| `final/maxHold0.1333/` | `--maxHold=0.1333`: the DBR paper's holding time | 5, 10, 20% |
| `final/loss0.1/` | `--loss 0.1`: 10% random packet loss | 5, 10, 20% |

Commands, from the repo root in the VM (add `--jobs 4` if the VM has four cores):

```bash
# defaults, 2% steps
python3 scripts/run_experiments.py --attacks blackhole --seeds 1-100 --fractions 0.02 0.04 0.05 0.06 0.08 0.1 0.12 0.14 0.16 0.18 0.2 --out results/final/default/blackhole.csv
python3 scripts/run_experiments.py --attacks depthspoof --seeds 1-100 --fractions 0.02 0.04 0.05 0.06 0.08 0.1 0.12 0.14 0.16 0.18 0.2 --out results/final/default/depthspoof.csv

# suppression is final
python3 scripts/run_experiments.py --attacks blackhole --seeds 1-100 --extra=--suppressedIsFinal=1 --out results/final/suppressedIsFinal1/blackhole.csv
python3 scripts/run_experiments.py --attacks depthspoof --seeds 1-100 --extra=--suppressedIsFinal=1 --out results/final/suppressedIsFinal1/depthspoof.csv

# the DBR paper's holding time
python3 scripts/run_experiments.py --attacks blackhole --seeds 1-100 --extra=--maxHold=0.1333 --out results/final/maxHold0.1333/blackhole.csv
python3 scripts/run_experiments.py --attacks depthspoof --seeds 1-100 --extra=--maxHold=0.1333 --out results/final/maxHold0.1333/depthspoof.csv

# 10% random packet loss
python3 scripts/run_experiments.py --attacks blackhole --seeds 1-100 --loss 0.1 --out results/final/loss0.1/blackhole.csv
python3 scripts/run_experiments.py --attacks depthspoof --seeds 1-100 --loss 0.1 --out results/final/loss0.1/depthspoof.csv

# tables (written to a paired/ folder inside each setup folder) and figures
python3 scripts/paired_analysis.py results/final/default/blackhole.csv results/final/default/depthspoof.csv --compare blackhole/shallow/0.1 blackhole/random/0.2
python3 scripts/paired_analysis.py results/final/suppressedIsFinal1/blackhole.csv results/final/suppressedIsFinal1/depthspoof.csv
python3 scripts/paired_analysis.py results/final/maxHold0.1333/blackhole.csv results/final/maxHold0.1333/depthspoof.csv
python3 scripts/paired_analysis.py results/final/loss0.1/blackhole.csv results/final/loss0.1/depthspoof.csv
python3 scripts/analyze.py results/final/default/blackhole.csv results/final/default/depthspoof.csv
python3 scripts/analyze.py results/final/suppressedIsFinal1/blackhole.csv results/final/suppressedIsFinal1/depthspoof.csv
python3 scripts/analyze.py results/final/maxHold0.1333/blackhole.csv results/final/maxHold0.1333/depthspoof.csv
python3 scripts/analyze.py results/final/loss0.1/blackhole.csv results/final/loss0.1/depthspoof.csv
```

Each setup folder has a `figures/` folder (`blackhole.png`, `depthspoof.png`,
`summary.csv`) written by `analyze.py`, and a `paired/` folder written by
`paired_analysis.py`.

## Paper figures and tables

`figures-paper/` holds the figures and tables for the paper, made from the four
setups above by

```bash
python3 scripts/paper_figures.py
```

Figures are `figNN_*.pdf` (vector) and `.png` (300 dpi); tables are
`tabNN_*.tex` (LaTeX with `booktabs`), `.csv`, and `.pdf` / `.png` pictures.
[`figures-paper/README.md`](figures-paper/README.md) shows every output with a
suggested caption, and `figures-paper/settings.txt` records the inputs,
settings and software versions. Several outputs show the same result in
different ways (for example `fig01`, `fig01b` and `fig01c`), so the paper only
needs some of them. Run `paired_analysis.py` for every setup first: the script
reads the `paired/` tables and stops if they do not match the run CSVs.
