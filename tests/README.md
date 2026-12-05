# Validation tests (hand-built topologies)

These check the attack code on a topology small enough to follow packet by
packet. `--trace=1` prints one `TRACE` line per DBR decision (QUEUE, SEND,
HEAR_SHALLOWER ... CANCELLED, SPOOF, BLACKHOLE_DROP, and LOST with `--loss`).
Node addresses in the
trace are relay index + 1 (relay 0 in the file is node 1); the source and sink
are the last two nodes.

## ladder.csv

Two columns (L at x=70, R at x=130), four layers. Adjacent layers hear each
other; layers two apart do not. Every layer has two candidate forwarders, so
DBR has redundancy at every hop: this is the case where a silent blackhole
should be hidden by DBR and a depth spoofer should not.

```
      SINK (z=300)
   L4(240)  R4(245)      nodes 7, 8
   L3(180)  R3(185)      nodes 5, 6
   L2(120)  R2(125)      nodes 3, 4
   L1(60)   R1(65)       nodes 1, 2
      SOURCE (z=0)
```

Run from the ns-3.41 folder:

```bash
L="--positions=$HOME/ns3-workspace/uasn-blackhole-attacks-simulation/tests/ladder.csv --width=200 --length=200 --depth=300 --range=100"
./ns3 run "UasnDbr $L"                                          # 50/50
./ns3 run "UasnDbr $L --attack=blackhole  --badList=2"          # silent at L2: 50/50 (hidden)
./ns3 run "UasnDbr $L --attack=blackhole  --badList=2,3"        # silent at L2+R2 (a cut): 0/50
./ns3 run "UasnDbr $L --attack=depthspoof --badList=2"          # ONE spoofer at L2: 0/50
./ns3 run "UasnDbr $L --attack=depthspoof --badList=6"          # spoofer next to the sink: 50/50
./ns3 run "UasnDbr $L --attack=depthspoof --badList=2 --packets=1 --trace=1"
```

Expected results (checked on ns-3.41, Nov 20):

| Run | Delivered | What the trace shows |
|---|---|---|
| no attack | 50/50 | both nodes of each layer forward; L2 loses both layer-1 copies to a collision |
| silent L2 | 50/50 | L2 drops, R2 forwards as before |
| silent L2+R2 | 0/50 | nothing crosses layer 2 |
| spoof L2 | 0/50 | L2 sends a copy claiming z=195 (10 m above R3, its shallowest neighbour; z=220 with `--spoofMargin=-1`); L3 and R3 had the packet queued and CANCEL it |
| spoof L4 | 50/50 | the spoofed copy collides at R4, so R4 still reaches the sink |

Things this test shows that matter for the report:

- **Collisions are real.** The broadcast MAC loses packets whose receptions
  overlap (each one lasts about 75 ms). On the ladder L2 never gets a copy, so
  silencing it changes nothing.
- **Same-depth nodes do not suppress each other.** With `DBR_MAX_DELAY = 0.2`
  and delta = R/2, the holding times of two nodes 5 m apart in depth differ by
  about 40 ms, which is less than the transmission time plus propagation, so
  both forward.
- **The spoofer reacts to any copy it hears, even one from a shallower node**
  (on the ladder, L2 first hears the packet from R2). It then kills the packet
  one layer further up.

## Counters printed by every run (also in the CSV)

| Column | Meaning |
|---|---|
| `cancelledBySpoof` | an honest node had the packet queued and cancelled it because of a spoofed copy |
| `spoofHeardFirst` | the spoofed copy arrived before the node had queued the packet |
| `cancelledHonest` | normal DBR suppression (cancelled by an honest shallower copy) |
| `requeuedAfterSuppress` | a node that had been suppressed later heard a deeper copy and queued the packet again |
| `requeueBlocked` | the same, but blocked because `--suppressedIsFinal=1` |

These counters use simulation-only knowledge (which nodes are attackers); no
real node could compute them.

## `--suppressedIsFinal`

Aqua-Sim's DBR only remembers packets a node has *sent*. A node that cancelled
a packet will queue it again if it later hears a copy from a deeper node.
Zuba et al. (2013) describe DBR as deciding on the *first* reception, so a
suppressed node stays quiet. `--suppressedIsFinal=1` gives that behaviour.
The default (0) is Aqua-Sim's original behaviour. The choice changes how strong
depth spoofing is (see `results/pilot_depthspoof.csv`), so report which one
you used, or both.

## `--loss` (random packet loss)

Every copy a node receives from the channel is lost with probability `--loss`
before DBR sees it, at every node including the sink (see the main README).
The value is recorded in the last CSV column, `loss`. Checks, with `$L` as
above:

```bash
./ns3 run "UasnDbr $L --loss=0"                          # 50/50, tx=400
./ns3 run "UasnDbr $L --loss=1"                          # 0/50,  tx=50
./ns3 run "UasnDbr $L --loss=0.1"                        # 41/50, tx=384
./ns3 run "UasnDbr $L --loss=0.3 --packets=1 --trace=1"  # LOST lines
./ns3 run "UasnDbr --relays=1 --width=5000 --length=5000 --depth=90 --packets=2000 --loss=0.1"   # 1814/2000
./ns3 run "UasnDbr --RngRun=1 --equalBands=0"            # 50/50, tx=1890 (as before the option existed)
./ns3 run "UasnDbr --RngRun=1 --equalBands=0 --loss=0.1" # 46/50, tx=2039
```

Expected results (checked on ns-3.41, Dec 2026):

| Run | Delivered | What it shows |
|---|---|---|
| ladder, `--loss=0` | 50/50 | the output is the same as without the flag |
| ladder, `--loss=1` | 0/50 | `tx=50`: only the source transmits, every copy is lost |
| ladder, `--loss=0.1` | 41/50 | the same every time for one `--RngRun` |
| ladder, `--loss=0.3`, 1 packet, trace | 1/1 | two `LOST` lines (node 4 loses the copy from node 1, node 5 the copy from node 8); both nodes had already heard the packet from another node, so it is still delivered |
| one hop, `--loss=0.1` | 1814/2000 | the only relay is out of range (`relaysInRangeOfSource=0`), so the sink hears the source directly and each packet has one chance: 90.7% delivered, expected 90% |
| seed 1, old layout, no loss | 50/50 | `tx=1890`, identical to `results/fix1_after.txt` |
| seed 1, old layout, `--loss=0.1` | 46/50 | `tx=2039` |

With no loss, 1,400 runs (all four attacks, both `--suppressedIsFinal` values,
old and new layouts) gave exactly the same CSV lines as before the option was
added, apart from the new `loss` column.

## `--maxHold` (DBR holding time) and the `honestPath` column

`--maxHold` is the longest time a node holds a packet before forwarding it
(see the main README). `honestPath` and `badInRangeOfSource` are CSV columns,
also printed for every run that has bad nodes. Checks, with `$L` as above:

```bash
./ns3 run "UasnDbr --RngRun=1 --equalBands=0 --maxHold=0.8"      # 50/50, tx=1890
./ns3 run "UasnDbr --RngRun=1 --equalBands=0 --maxHold=0.1333"   # 48/50, tx=3476
./ns3 run "UasnDbr $L --maxHold=0.1333"                          # 0/50,  tx=150
./ns3 run "UasnDbr $L --maxHold=0.1333 --packets=1 --trace=1"
./ns3 run "UasnDbr $L --attack=blackhole --badList=2"            # honestPath=yes
./ns3 run "UasnDbr $L --attack=blackhole --badList=2,3"          # honestPath=no
```

Expected results (checked on ns-3.41, Dec 2026):

| Run | Delivered | What it shows |
|---|---|---|
| seed 1, old layout, `--maxHold=0.8` | 50/50 | `tx=1890`: the output is the same as without the flag |
| seed 1, old layout, `--maxHold=0.1333` | 48/50 | `tx=3476`: with the DBR paper's shorter holding time fewer copies are cancelled, so far more are sent |
| ladder, `--maxHold=0.1333` | 0/50 | `tx=150`: only the source, L1 and R1 send. The trace shows L1 and R1 holding the packet for 0.053 and 0.047 s and sending 3.7 ms apart (0.32 and 0.28 s, 37 ms apart, with the default), and no layer-2 node receives either copy |
| ladder, silent L2 | 50/50 | `honestPath=yes`: R2 still gives an honest path |
| ladder, silent L2+R2 | 0/50 | `honestPath=no`: the bad nodes cut every upward path |

The ladder puts the two nodes of a layer only 5 m apart in depth, so at the
paper's holding time they send almost together and the ladder fails with no
attacker at all. Use the ladder tests with the default `--maxHold` only.

With the default `--maxHold`, the same 1,400 runs as above gave exactly the
same CSV lines as before the option was added, apart from the new columns.
`--maxHold=0.1332` and `0.2668` gave exactly the same results, run for run, as
the scratch patch used for the Update 3 review (2,600 runs each), and the
`honestPath` and `badInRangeOfSource` columns match that patch's columns.
