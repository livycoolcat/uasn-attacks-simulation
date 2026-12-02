# Project website

Live site: https://sites.google.com/view/csc466-uasn-blackhole/home

Below is a text snapshot of the site taken on 2026-12-02. The live site is the source of truth; this copy can go stale.
The Proposal, Updates and Final Report pages mostly embed PDFs. The proposal, midterm update and Update 3 PDFs are in this folder.

---

## Home

**Blackhole Attacks in Depth-Based Routing for UASNs: Comparing Node Placement Against Attack Density**

Esme Smith & Olivia Whitelaw | CSC 466 | Fall 2026

### Where vs. How Many: Blackhole Attacks on Underwater Sensor Networks

Does where bad nodes sit in an underwater network matter as much as how many there are?

**The problem:**
Not every part of the seafloor can be wired like the NEPTUNE observatory off Vancouver Island. Where cable is too expensive, too deep or too remote, underwater acoustic sensor networks (UASNs) send data as sound instead. Packets hop from node to node up to a sink at the surface. In depth-based routing (DBR), each node passes packets to shallower nodes. That leaves the network trusting its relays, and a compromised relay can quietly break it.

**The attacks we tested:**
- Silent blackhole: a relay drops every packet and sends nothing.
- Depth spoofing: a relay pretends to be shallower than it is, so its neighbours throw away their copies of the packet.

**The setup:**
- 100 relays in a 300 × 300 × 500 m box, with a source on the seafloor and a sink at the surface
- Bad nodes spread at random or packed into one depth band (shallow, middle or deep)
- 5%, 10% and 20% bad nodes, each case run over 100 random layouts
- Simulated in Aqua-Sim NG on ns-3.41. Before testing, we fixed DBR bugs.

**Where we're at:**
- ✅ Simulator set up and DBR fixed (Oct)
- ✅ Attack code and metrics scripts (Nov 4)
- ✅ First full results (Update 3)
- ⏳ Adding random packet loss and running the final experiments (Nov 21–30)
- ⏳ Final report (Dec 4)

## GitHub

GitHub repo: https://github.com/livycoolcat/uasn-attacks-simulation

## Log Book

### Up next
- Nov 24–30: Final runs for both attacks.
- Nov 21–23: Add random packet loss, and compare each layout with its own run that has no attackers.
- Dec 1–4: Final graphs, analysis and report.

### Nov 20: Update 3 submitted

### Nov 18–20: Experiment redesign
- Split the silent blackhole and depth spoofing into separate experiments.
- Dropped the 30% case and made all depth bands the same size (34/33/33).
- Added a test of the silent blackhole in 2% steps.
- Fixed two more DBR bugs.
- Key result: 10% shallow blackholes did as much damage as 20% placed at random.

### Nov 17: Midterm update submitted
- Each run either delivered every packet or none, so we moved to 100 seeds.

### Nov 17: First experiments
- Connectivity check: the 300 × 300 × 500 m box at 100 m range was connected on 20 of 20 seeds.
- Ran sample blackhole experiments at 5, 10, 20 and 30% bad nodes, then extended them from 20 to 100 seeds.

### Nov 9: Update 2 submitted

### Nov 4: Attacks and scripts
- Added four attack modes: blackhole, grayhole, depth spoofing and sinkhole.
- Added depth-band placement (random, shallow, middle or deep). Each seed always gives the same layout.
- Wrote scripts to run every experiment and graph the results.
- Added an option that switches back to the original buggy DBR, to show the fix: 1 of 50 packets delivered before, 50 of 50 after.
- Started saving results in the repo.

### Oct 26: Update 1 submitted

### Oct 19: Simulator added and DBR fixed
- Added Aqua-Sim NG to the repo as its own commit, so our changes are easy to see.
- Switched from DDBR to plain DBR, since DDBR crashed on new packets.
- Built the baseline scenario: 100 relays in a 300 × 300 × 500 m box, 100 m range.
- Fixed the DBR bugs: flooding had been compiled in instead of DBR, only the first packet got through, duplicate copies were never cancelled, and some delays came out negative.
- Result: 50 of 50 packets delivered on 9 of 10 seeds. Seed 7 had no relay near the sink.

### Oct 13–18: Setup
- Set up an Ubuntu 22.04 VM and built ns-3.41.

### Oct 9: Proposal submitted
- We proposed testing whether placement or number of bad nodes matters more in depth-based routing (DBR), using Aqua-Sim NG.

## Updates

Embedded PDFs: Update 1, Update 2, Midterm Update, Update 3.

## Proposal / Final Report

Embedded documents only (no page text).
