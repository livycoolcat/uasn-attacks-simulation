# Paper figures and tables

Made by `python3 scripts/paper_figures.py` from the runs in `results/final/`. Every figure is a vector PDF (for the paper) and a 300 dpi PNG; every table is LaTeX (`.tex`, needs the `booktabs` package), CSV, and a picture (PDF and PNG). `settings.txt` records the inputs and settings. Several outputs show the same result in different ways: pick the ones the paper needs. The captions below are suggestions; the numbers in them are filled in by the script.

## fig01_delivery_vs_bad_nodes

![fig01_delivery_vs_bad_nodes](fig01_delivery_vs_bad_nodes.png)

**Suggested caption.** Mean delivery ratio against the percentage of bad relays for (a) silent blackholes and (b) depth spoofers, by placement. Each point is the mean over 98 connected layouts; shaded bands are 95% bootstrap intervals over layouts. With no attack the mean is 0.964. The intervals describe each mean on its own: placements are compared on the same layouts in the placement-difference figure, which is the stricter test.

## fig01b_delivery_vs_bad_nodes_errorbars

![fig01b_delivery_vs_bad_nodes_errorbars](fig01b_delivery_vs_bad_nodes_errorbars.png)

**Suggested caption.** Mean delivery ratio against the percentage of bad relays for (a) silent blackholes and (b) depth spoofers, by placement. Each point is the mean over 98 connected layouts; whiskers (points are shifted sideways so they do not overlap) are 95% bootstrap intervals over layouts. With no attack the mean is 0.964. The intervals describe each mean on its own: placements are compared on the same layouts in the placement-difference figure, which is the stricter test.

## fig01c_delivery_vs_bad_nodes_panels

![fig01c_delivery_vs_bad_nodes_panels](fig01c_delivery_vs_bad_nodes_panels.png)

**Suggested caption.** Mean delivery ratio against the percentage of bad relays, one panel per placement (top: silent blackholes, bottom: depth spoofers). The coloured line and its shaded 95% bootstrap interval show the placement named above the panel; grey lines repeat the other three for comparison. 98 layouts.

## fig02_change_from_baseline

![fig02_change_from_baseline](fig02_change_from_baseline.png)

**Suggested caption.** Damage done by each placement: mean change in delivery ratio from each layout's own no-attack run, with 95% bootstrap intervals over the 98 layouts (negative = packets lost to the attack). An interval that reaches 0 means the runs cannot tell that setting from no attack. Intervals are not adjusted for the number of comparisons.

## fig03_placement_differences

![fig03_placement_differences](fig03_placement_differences.png)

**Suggested caption.** Placements compared on the same 98 layouts: mean paired difference in delivery ratio (first placement minus second) with 95% bootstrap intervals. Open markers are comparisons whose interval includes 0, so the runs cannot separate the two placements. For silent blackholes at 20%, shallow minus deep is −0.096 [−0.245, +0.049], an interval that includes 0. Intervals are not adjusted for the number of comparisons.

## fig04_delivery_heatmap

![fig04_delivery_heatmap](fig04_delivery_heatmap.png)

**Suggested caption.** Mean delivery ratio for every placement and percentage of bad relays (darker = fewer packets delivered). Means over 98 layouts; with no attack the mean is 0.964.

## fig05_failure_causes

![fig05_failure_causes](fig05_failure_causes.png)

**Suggested caption.** Why layouts fail (deliver fewer than half of the packets), at 10% and 20% bad relays. Dark: the bad nodes leave no path of honest relays from source to sink, so no routing protocol could deliver through honest nodes. Orange: an honest path still exists and the layout works with no attack, so only the attack's effect on DBR explains the failure. With shallow blackholes at 20%, 47 of the 51 failed layouts have no honest path; with middle spoofers at 20%, 46 of the 70 failed layouts still have one. 3 of the 98 layouts fail with no attack.

## fig06_all_or_nothing

![fig06_all_or_nothing](fig06_all_or_nothing.png)

**Suggested caption.** Outcome of each of the 98 layouts: every one of the 50 packets delivered, some, or none. 90% of these attack runs (2,124 of 2,352) are all or nothing. The more runs are all or nothing, the closer a mean delivery ratio is to the share of layouts that still work.

## fig07_model_choices

![fig07_model_choices](fig07_model_choices.png)

**Suggested caption.** How the results depend on the model choices: mean change in delivery ratio from each layout's own no-attack run (95% bootstrap intervals) in the 4 setups. Every setup is compared with its own no-attack runs (mean delivery ratio: default 0.964, suppression is final 0.923, paper's hold time 0.894, 10% packet loss 0.926). Between setups, the change for one placement and fraction differs by at most 0.07 for silent blackholes and by up to 0.61 for depth spoofers.

## fig08_half_in_band_vs_double_random

![fig08_half_in_band_vs_double_random](fig08_half_in_band_vs_double_random.png)

**Suggested caption.** Silent blackholes in one depth band against twice as many placed at random, on the same 98 layouts (mean paired difference in delivery ratio, 95% bootstrap intervals). For 10% in the shallow band against 20% at random the difference is −0.002 [−0.094, +0.088]. Of the 6 pairs, the interval includes 0 in 6 for the shallow band, 3 for the middle band, 2 for the deep band. The pairs share layouts and bad nodes, so they are not independent tests, and the intervals are not adjusted for the number of comparisons.

## fig09_spoofers_carry_packets

![fig09_spoofers_carry_packets](fig09_spoofers_carry_packets.png)

**Suggested caption.** Shallow depth spoofers carry the packets themselves. Light bars: layouts in which the bad nodes leave no path of honest relays from source to sink. Dark bars: how many of those still deliver at least half of the packets under depth spoofing (35 of 47 at 20%). With silent blackholes at the same nodes none of them delivers. 98 layouts.

## tab01_parameters

![tab01_parameters](tab01_parameters.png)

LaTeX: [`tab01_parameters.tex`](tab01_parameters.tex), cells: [`tab01_parameters.csv`](tab01_parameters.csv)

**Suggested caption.** Simulation parameters. The first rows describe the default setup. Each variant changes one setting and has its own no-attack runs.

## tab02_main_results

![tab02_main_results](tab02_main_results.png)

LaTeX: [`tab02_main_results.tex`](tab02_main_results.tex), cells: [`tab02_main_results.csv`](tab02_main_results.csv)

**Suggested caption.** Delivery ratio under attack, and its change from each layout's own no-attack run. Means over 98 connected layouts. 95% CI: percentile bootstrap over layouts (10,000 resamples), not adjusted for the number of comparisons. With no attack the mean delivery ratio is 0.964 and 3 layouts fail. Failed: layouts that deliver fewer than half of the packets. p: exact McNemar test on failed / not failed against the no-attack runs.

## tab03_delivery_grid

![tab03_delivery_grid](tab03_delivery_grid.png)

LaTeX: [`tab03_delivery_grid.tex`](tab03_delivery_grid.tex), cells: [`tab03_delivery_grid.csv`](tab03_delivery_grid.csv)

**Suggested caption.** Mean delivery ratio for every placement and percentage of bad relays. Means over 98 connected layouts. With no attack the mean delivery ratio is 0.96.

## tab04_placement_differences

![tab04_placement_differences](tab04_placement_differences.png)

LaTeX: [`tab04_placement_differences.tex`](tab04_placement_differences.tex), cells: [`tab04_placement_differences.csv`](tab04_placement_differences.csv)

**Suggested caption.** Placements compared on the same layouts (A minus B). Means over 98 connected layouts. 95% CI: percentile bootstrap over layouts (10,000 resamples), not adjusted for the number of comparisons. A negative difference means that placement A delivers less, so it does more damage. p: exact McNemar test on failed / not failed.

## tab05_model_choices

![tab05_model_choices](tab05_model_choices.png)

LaTeX: [`tab05_model_choices.tex`](tab05_model_choices.tex), cells: [`tab05_model_choices.csv`](tab05_model_choices.csv)

**Suggested caption.** Mean delivery ratio in the four setups. Means over 98 connected layouts. Each setup changes one setting of the default setup and is compared with its own no-attack runs.

## tab06_failure_causes

![tab06_failure_causes](tab06_failure_causes.png)

LaTeX: [`tab06_failure_causes.tex`](tab06_failure_causes.tex), cells: [`tab06_failure_causes.csv`](tab06_failure_causes.csv)

**Suggested caption.** Why layouts fail at 20% bad relays. Counts of the 98 connected layouts; 3 fail with no attack. Failed: fewer than half of the packets delivered. No honest path: the bad nodes leave no path of honest relays from source to sink. All sink (source) nbrs bad: every relay in range of the sink (source) is bad. Cut layouts: layouts with no honest path, failed or not; Cut, delivers: those that still deliver at least half of the packets.
