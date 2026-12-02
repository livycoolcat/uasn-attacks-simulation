# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

CSC 466 project: blackhole / grayhole / depth-spoofing / sinkhole attacks on depth-based routing (DBR) in underwater acoustic sensor networks, simulated with Aqua-Sim NG on ns-3.41. `aqua-sim-ng/` is a vendored copy of Aqua-Sim NG with our own DBR fixes and attack modes; almost all project code lives in three places:

- `aqua-sim-ng/examples/uasn-dbr.cc`: the `UasnDbr` scenario (topology, bad-node selection, metrics, CSV line)
- `aqua-sim-ng/model/aqua-sim-routing-dbr.{h,cc}`: DBR plus `SetAttack()` / `HandleAttack()`
- `scripts/run_experiments.py` and `scripts/analyze.py`: experiment grid runner and averaging/plots

`aqua-sim-ng/model/aqua-sim-attack-model.*` is upstream Aqua-Sim's unrelated DoS attack model; the project's attacks are implemented inside `AquaSimDBR`, not there.

## Project documents

Background (research question, setup, references, log book) lives in [`docs/`](docs/README.md):

- [`docs/project-proposal.pdf`](docs/project-proposal.pdf): the project proposal. This is the initial draft and has some errors.
- [`docs/midterm-update.pdf`](docs/midterm-update.pdf): the midterm update, which came next. It also has some errors.
- [`docs/project-update-3.pdf`](docs/project-update-3.pdf): Update 3, the most recent document.
- [`docs/website.md`](docs/website.md): a text snapshot (2026-12-02) of the project website, live at https://sites.google.com/view/csc466-uasn-blackhole/home, including the log book.

Olivia's reference papers are in [`docs/references/`](docs/references/), indexed with full citations in `docs/README.md`: Yan et al. 2008 (DBR; the file is the whole LNCS volume, DBR is PDF pages 92-106), Martin et al. 2017 (Aqua-Sim NG), Zuba et al. 2013 (depth spoofing), Das et al. 2024 (blackhole/grayhole), He et al. 2022 (RL trust update) and Sun et al. 2026 (sinkhole). Code comments and the README cite attacks by these author names.

When the documents disagree, trust Update 3 over the midterm update, and the midterm update over the proposal. When they disagree with the code, the code is what the simulation actually does.

## Build and run

The module is built inside an ns-3.41 tree, not from this repo. `aqua-sim-ng/` is symlinked into `ns-3.41/src/aqua-sim-ng` (default location `~/ns3-workspace/ns-allinone-3.41/ns-3.41`; ns-3 is not installed in the cloud container). From the ns-3.41 folder:

```bash
./ns3 configure --build-profile=debug --enable-examples --enable-tests --disable-python --disable-werror   # once
./ns3 build -j2                      # after every C++ change
./ns3 run "UasnDbr --attack=blackhole --placement=shallow --fraction=0.1 --RngRun=1"
./ns3 run "UasnDbr --csvHeader"      # print CSV column names
```

New C++ source files must be added to `aqua-sim-ng/CMakeLists.txt` (the `UasnDbr` example target is declared there too). All `UasnDbr` options and their defaults are in the README table and in the `cmd.AddValue` block of `uasn-dbr.cc`.

Experiments (from the repo root; `--ns3-dir` defaults to the path above):

```bash
python3 scripts/run_experiments.py --attacks blackhole --placements random shallow --fractions 0.1 --seeds 1-3 --out results/test.csv
python3 scripts/run_experiments.py ... --extra=--suppressedIsFinal=1   # pass any UasnDbr flag through
python3 scripts/run_experiments.py connectivity --boxes 300x300x500 --ranges 100 120 --seeds 1-20
python3 scripts/analyze.py results/test.csv      # writes <csv dir>/figures/summary.csv + one PNG per attack
```

`run_experiments.py` adds one baseline (`attack=none`) run per seed, skips runs already in the output CSV (resumable), and runs `--jobs 2` in parallel. It reads the CSV header from `UasnDbr --csvHeader`, so the binary must be built first. `analyze.py` drops seeds with `reachable=0` unless `--keep-unreachable`.

## Tests

There is no unit-test suite for the project code. Validation is the hand-built ladder topology in `tests/ladder.csv`; `tests/README.md` lists the exact commands and the expected delivered counts (e.g. one depth spoofer at relay 2 gives 0/50, a silent blackhole there gives 50/50). Re-check those after changing DBR or attack logic. Add `--packets=1 --trace=1` to get one `TRACE` line per DBR decision (QUEUE, SEND, HEAR_SHALLOWER, CANCELLED, SPOOF, BLACKHOLE_DROP). In traces, node address = relay index + 1; source and sink are the last two nodes.

The DBR bug-fix regression check: `UasnDbr --RngRun=1` should deliver 50/50, and `--legacyNewPacketTest=1` (the original Aqua-Sim test) 1/50. Saved outputs are in `results/fix1_*`.

## Things that are easy to get wrong

- **"Depth" is height.** z is height above the seafloor: the source is at z=0, the sink at the top. DBR's "shallower" means larger z. `--spoofZ` and the DBR header depth field are heights.
- **Reproducibility across settings is a design invariant.** For a given `--RngRun`, the node layout must be identical across attacks, placements and fractions, and bad-node sets must nest (the 10% set contains the 5% set). Don't draw extra random numbers before layout/selection in `uasn-dbr.cc` in a way that breaks this.
- Bad nodes are chosen only from relays, never the source or sink. `fraction` (real) can be lower than `fractionAsked` when a band has too few relays.
- **CSV columns are append-only.** New columns go at the end of `CSV_HEADER` and the `CSV,` output line in `uasn-dbr.cc`, and `tests/README.md` / README document them. Old result CSVs have fewer columns, so new results go in a new CSV file.
- Defaults changed on Nov 22: `--equalBands=1 --spoofMargin=10`. Results from before (e.g. `results/blackhole.csv`) need `--equalBands=0 --spoofMargin=-1` to reproduce.
- `--suppressedIsFinal` changes how strong depth spoofing is (0 = original Aqua-Sim, a suppressed node can re-queue on a later deeper copy; 1 = Zuba et al.). Each value needs its own baselines; filter on that column before averaging.
- The suppression counters (`cancelledBySpoof`, `spoofHeardFirst`, ...) are static members of `AquaSimDBR` and use simulation-only knowledge of who is an attacker.
- The holding time uses the real `--range` (DBR `MaxRange` attribute), not the hard-coded `DBR_MAX_RANGE`.
- The broadcast MAC really drops overlapping receptions (~75 ms each), which shows up in small topologies.

## Docs to keep in sync

User-facing behaviour is documented in `README.md` (options table, attack model, CSV columns), `tests/README.md` (validation runs, counters) and `results/README.md` (what each saved file is). Update them with any change to options, defaults, CSV columns or expected test results. The README's setup section clones an older repo name (`uasn-blackhole-attacks-simulation`); this repository is `livycoolcat/uasn-attacks-simulation`.


Commits
All commits in this repository must be done by Olivia or Esme. Do not commit or push changes yourself: make the edits in the working tree, say what changed, and leave the commit to her.
