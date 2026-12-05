# Blackhole attacks in DBR for UASNs

CSC 466 project (Olivia Whitelaw, Esme Smith). Aqua-Sim NG on ns-3.41, with
depth-based routing (DBR), malicious relays and depth-band placement.

## Layout

| Path | What it is |
|---|---|
| `aqua-sim-ng/` | Aqua-Sim NG with our DBR fixes and attack modes |
| `aqua-sim-ng/examples/uasn-dbr.cc` | The scenario (`UasnDbr`) |
| `aqua-sim-ng/model/aqua-sim-routing-dbr.*` | DBR + `SetAttack()` |
| `scripts/run_experiments.py` | Runs the attack x placement x fraction x seed grid, writes CSV |
| `scripts/analyze.py` | Averages the CSV, writes `summary.csv` and graphs |
| `scripts/paper_figures.py` | Paper-style figures and tables from the final runs in `results/final/` |
| `results/` | Saved output for the report (see `results/README.md`) |

## Setup (once)

```bash
cd ~/ns3-workspace
git clone https://github.com/livycoolcat/uasn-attacks-simulation.git
ln -s ~/ns3-workspace/uasn-attacks-simulation/aqua-sim-ng \
      ~/ns3-workspace/ns-allinone-3.41/ns-3.41/src/aqua-sim-ng
cd ~/ns3-workspace/ns-allinone-3.41/ns-3.41
./ns3 configure --build-profile=debug --enable-examples --enable-tests --disable-python --disable-werror
./ns3 build -j2
sudo apt install -y python3-matplotlib
```

After any change to the C++ code, run `./ns3 build -j2` again.

## One run

```bash
cd ~/ns3-workspace/ns-allinone-3.41/ns-3.41
./ns3 run "UasnDbr --attack=blackhole --placement=shallow --fraction=0.1 --RngRun=1"
```

| Option | Default | Meaning |
|---|---|---|
| `--relays` | 100 | relay nodes (max 252) |
| `--width --length --depth` | 300 300 500 | box size (m) |
| `--range` | 100 | acoustic range (m) |
| `--packets --interval` | 50, 10 s | traffic from the source |
| `--attack` | none | `none`, `blackhole`, `grayhole`, `depthspoof`, `sinkhole` |
| `--placement` | random | `random`, `shallow`, `middle`, `deep`, or a band number |
| `--fraction` | 0 | fraction of relays that are bad |
| `--badNodes` | | exact number of bad nodes (overrides `--fraction`) |
| `--bands` | 3 | number of depth bands |
| `--dropProb` | 0.5 | grayhole drop probability |
| `--spoofZ` | own z + range | absolute height a spoofer/sinkhole claims (z is height above the seafloor); leave unset for "own height + range" |
| `--spoofMargin` | 10 | spoofer claims this many metres above the shallowest relay in its range, capped at the surface (Zuba et al.'s "DOR - 10 m"); a negative value turns it off |
| `--suppressedIsFinal` | 0 | 1 = a node that cancelled a packet ignores later copies (DBR as described by Zuba et al.); 0 = original Aqua-Sim |
| `--positions` | | CSV of relay positions `x,y,z` (hand-built tests, see `tests/`) |
| `--badList` | | relay indices to make bad, e.g. `2,3` (overrides `--placement`) |
| `--trace` | 0 | 1 = print one `TRACE` line per DBR decision (small tests only) |
| `--equalBands` | 1 | the same number of relays in every depth band (34/33/33 for 100 relays), at random heights inside each band, so every band can supply the bad nodes and all bands have the same density; 0 = old uniform layout |
| `--loss` | 0 | random packet loss: every copy of a packet that a node receives is lost with this probability (0 to 1); 0 = no loss (see below) |
| `--maxHold` | 0.8 | longest DBR holding time in seconds: a node waits `maxHold x (1 - depth gain / range)` before it forwards; 0.8 = Aqua-Sim's value, 0.1333 = the DBR paper's choice at a 100 m range (see below) |
| `--RngRun` | 1 | seed: same seed = same node layout in every run |

## Attack model

Bad nodes are picked only from relays, never the source or sink.

- **blackhole**: drops every packet it should forward and sends nothing (Das et al., 2024).
- **grayhole**: drops each packet with probability `dropProb`, decided once per packet, and forwards the rest normally (Das et al., 2024).
- **depthspoof**: as soon as it hears a copy, re-broadcasts the packet claiming to be one range above itself, so every honest node that hears it treats it as coming from a shallower node and cancels its own copy (Zuba et al., 2013). The copy is genuine, so the sink still accepts it if it hears it directly. Checked by hand on `tests/ladder.csv`.
- **sinkhole**: the same fake-shallow broadcast to win forwarding, but the copy is addressed to no one, so it is never delivered (Sun et al., 2026).

For one seed, the node layout is identical across all attacks, placements and
fractions, and bad-node sets nest (the 10% set contains the 5% set). Comparisons
across settings therefore are not confounded by different layouts.

## Random packet loss (`--loss`)

`--loss=0.1` makes every copy of a packet that a node receives from the channel
get lost with probability 0.1, independently of every other copy, before DBR
looks at it. This happens at every node, including the sink, and at honest and
bad nodes alike. A lost copy is never queued, cannot cancel a queued copy and
is not seen by an attacker. It comes on top of the collisions the broadcast MAC
already models. The default is 0 (no loss), which gives exactly the same
results as before the option existed.

Each node draws its losses from its own ns-3 random stream, so a run repeats
exactly for a given `--RngRun`, and the node layout and the bad-node sets do
not depend on `--loss`. The CSV records the value in the `loss` column.

With loss, the no-attack baseline can deliver less than 100%, so compare attack
runs only with baselines that have the same loss: use a separate output file
for each loss value (`run_experiments.py ... --loss 0.1 --out results/..._loss0.1.csv`).

## DBR holding time (`--maxHold`)

A DBR node that hears a packet from a deeper node waits before it forwards the
packet, and cancels its copy if it hears a shallower node forward it first.
Yan et al. (2008, eq. 4) set the wait to `f(d) = (2 tau / delta) (R - d)`: `d`
is the node's depth gain over the previous hop, `R` the range, `tau = R / v0`
the one-hop propagation delay (0.067 s for 100 m at 1500 m/s) and `delta` a
tuning parameter. They tried `delta` = R/4, R/2 and R and chose R, a longest
wait of `2 tau` = 0.133 s.

Aqua-Sim's DBR uses `4 x 0.2 s x (1 - d/R)`: a longest wait of 0.8 s, six times
the paper's choice. That is the paper's formula with `delta` = R/2 (twice the
wait of `delta` = R) and a hard-coded one-hop delay of 0.2 s (three times
0.067 s). `--maxHold` sets this longest wait. The default, 0.8, gives exactly the same
results as before the option existed; `--maxHold=0.1333` is the paper's choice
for a 100 m range. A longer wait gives a depth spoofer more time to cancel
honest copies, so depth-spoofing results depend on this value: say which one
was used. The CSV records it in the `maxHold` column.

## Experiments

```bash
cd ~/ns3-workspace/uasn-attacks-simulation

# 1. pick a box size / range that is connected on every seed
python3 scripts/run_experiments.py connectivity --boxes 300x300x500 250x250x500 --ranges 100 120 --seeds 1-20

# 2. main experiment (add the box/range you picked, e.g. --width 250 --length 250)
python3 scripts/run_experiments.py --attacks blackhole --placements random shallow middle deep \
    --fractions 0.05 0.1 0.2 0.3 --seeds 1-20 --out results/blackhole.csv

# 3. extensions
python3 scripts/run_experiments.py --attacks grayhole --drop-probs 0.25 0.5 0.75 --seeds 1-20 --out results/grayhole.csv
python3 scripts/run_experiments.py --attacks depthspoof sinkhole --seeds 1-20 --out results/spoof.csv
python3 scripts/run_experiments.py --attacks blackhole --seeds 1-20 --loss 0.1 --out results/blackhole_loss0.1.csv   # 10% random packet loss

# 4. averages and graphs
python3 scripts/analyze.py results/blackhole.csv

# 5. paired comparison: every layout against its own no-attack run
python3 scripts/paired_analysis.py results/blackhole.csv
python3 scripts/paired_analysis.py results/blackhole.csv --compare blackhole/shallow/0.1 blackhole/random/0.2

# 6. figures and tables for the paper, from the final runs in results/final/
python3 scripts/paper_figures.py
python3 scripts/paper_figures.py --list               # what it can make
python3 scripts/paper_figures.py --only fig01 tab02   # only some of them
```

The run script skips runs already in the output CSV, so you can stop it with
Ctrl+C and re-run the same command to continue. `--jobs 2` (default) runs two
simulations at once; use `--jobs 1` if the VM runs short of memory.

`analyze.py` leaves out seeds that are disconnected even without attackers
(`reachable=0`) and writes `results/figures/summary.csv` plus one PNG per attack
with delivery ratio, delay and transmission cost against the percentage of bad
nodes, one line per placement, with 95% confidence intervals.

`paired_analysis.py` compares each layout (seed) with itself instead of
comparing averages, and writes three tables to a `paired/` folder next to the
CSV:

- `vs_baseline.csv`: for every attack, placement and fraction, the mean change
  in delivery ratio from each layout's own baseline with a 95% bootstrap
  interval, and how many layouts fail (deliver less than half the packets).
- `placement_differences.csv`: every pair of placements at the same fraction,
  and any `--compare A B` pair, as a paired difference with a 95% interval.
- `failures.csv`: the failed layouts of every cell, split by whether a path of
  honest relays still exists (`honestPath` column) and whether every relay next
  to the sink or the source is bad.

An interval that contains 0 means the two cases cannot be told apart with these
layouts. The intervals are not adjusted for the number of comparisons. Give the
script the CSVs of one setup at a time (it stops if the files mix different
values of `loss`, `suppressedIsFinal` and so on); `settings.txt` in the output
folder records the inputs and settings.

`paper_figures.py` draws the final runs for the paper and writes to
`results/figures-paper/`: every figure as a vector PDF and a 300 dpi PNG, and
every table as LaTeX (`booktabs`), CSV and a picture. It takes the changes,
differences, intervals and failure counts from the `paired/` tables, so run
`paired_analysis.py` for every setup first; it stops if those tables do not
match the run CSVs. Colours are colour-blind safe and each placement keeps its
colour and marker in every figure. `--font serif` switches to Times-like
lettering. `results/figures-paper/README.md` shows every output with a
suggested caption. Needs matplotlib (`python3 -m pip install matplotlib` on a
Mac, `sudo apt install python3-matplotlib` on Ubuntu).

## Other DBR fixes (Nov 20)

- `MyPacketQueue::update()` had no `iter++`, so a node holding a *different*
  packet in its queue looped forever. With a 10 s packet interval the queue
  never held two packets, so earlier results are unaffected; shorter intervals
  would have hung.
- The holding time divided by a hard-coded 100 m (`DBR_MAX_RANGE`) instead of
  the real range. It now uses `--range`. Results at 100 m are unchanged; runs at
  `--range=120` were wrong before.

New CSV columns were added at the end (see `tests/README.md`), so write new
results to a new CSV file rather than appending to an old one.

**Defaults changed (Nov 22):** `--equalBands=1` and `--spoofMargin=10` are now
the defaults, matching the final experiments, and the CSV records both
(`equalBands`, `spoofMargin` columns). To reproduce results from before Nov 22
(e.g. `results/blackhole.csv`), add `--equalBands=0 --spoofMargin=-1`
(through the run script: `--extra=--equalBands=0 --extra=--spoofMargin=-1`).

## Reproducing the original DBR bug (`--legacyNewPacketTest`)

Aqua-Sim NG's DBR decided "this is a new packet from my own application" by a
forward count of zero. The source never increments that count, so its
neighbours also saw zero, stacked a second, empty DBR header on top and read
packet ID 0 for every packet. DBR forwards each ID once, so packets 2-50 were
discarded as duplicates. We test the header direction instead (the channel
marks every received copy UP).

`--legacyNewPacketTest=1` switches every node back to the original test, so
the before/after comparison can be shown with one command each:

```bash
cd ~/ns3-workspace/ns-allinone-3.41/ns-3.41
./ns3 run "UasnDbr --RngRun=1"                          # fixed:    delivered=50 (of 50)
./ns3 run "UasnDbr --RngRun=1 --legacyNewPacketTest=1"  # original: delivered=1  (of 50)
```

Expected results:

| Seed | Fixed (`=0`, default) | Original (`=1`) |
|---|---|---|
| 1 | 50/50 | 1/50 |
| 2 | 50/50 | 1/50 |
| 3 | 50/50 | 1/50 |

The run prints a `NOTE:` line when the option is on, and the last CSV column
(`legacyNewPacketTest`) records it. It only reverts this one fix; the other DBR
fixes stay in place. Leave it off for all real experiments.

## CSV columns

`run, relays, range, width, length, depth, packets, attack, placement,
fractionAsked, fraction, bad, dropProb, sent, delivered, pdr, avgDelay, tx,
txCost, duplicates, attackerDrops, spoofTx, srcNeighbours, sinkNeighbours,
reachable, badInRangeOfSink, legacyNewPacketTest, cancelledBySpoof,
spoofHeardFirst, cancelledHonest, requeuedAfterSuppress, requeueBlocked,
suppressedIsFinal, equalBands, spoofMargin, loss, maxHold, badInRangeOfSource,
honestPath`

- `fraction` is the real fraction of bad nodes. It is lower than `fractionAsked` when a band has too few relays.
- `reachable` is 1 if DBR could reach the sink with every node honest.
- `badInRangeOfSink` is the number of bad nodes that are one hop from the sink.
- `legacyNewPacketTest` is 1 if the run used the original buggy DBR test (see above).
- `cancelledBySpoof` to `requeueBlocked` are the suppression counters explained in `tests/README.md`.
- `suppressedIsFinal`, `equalBands`, `spoofMargin`, `loss` and `maxHold` record the options of the same name.
- `badInRangeOfSource` is the number of bad nodes that are one hop from the source.
- `honestPath` is 1 if a path from the source up to the sink through honest relays only still exists (every hop in range and strictly shallower). When it is 0, no routing protocol could deliver through honest nodes in that layout.
