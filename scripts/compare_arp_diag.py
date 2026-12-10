#!/usr/bin/env python3
"""
compare_arp_diag.py -- diagnostic: effect of the ARP dead-entry timeout on the core matrix.

Usage:
    python3 compare_arp_diag.py <core_results> <diag_results> <plots_dir>

<core_results>  the core matrix (ns-3 defaults: ArpCache::DeadTimeout = 100 s)
<diag_results>  the same 75 runs with --ns3::ArpCache::DeadTimeout=1s (run_matrix.sh, EXTRA)
Output: <plots_dir>/arp_diag.csv, arp_diag.tex -- PDR and PDR over connected packets, mean +/- 95 % CI,
        default vs DeadTimeout = 1 s, per protocol and point.

Why: in 50-node seed 5, AODV delivered nothing to node 10 from 1.9 s to 105.6 s although the
network is static and connected. NS_LOG (debug build) showed that the ARP requests of node 22 for
node 10 collided four times with those of node 25 (both triggered by the same RREQ; the ARP
retries are not jittered), the ARP entry was marked dead and every packet to node 10 was dropped
by ARP for DeadTimeout = 100 s. This script measures how much of each protocol's loss over
connected packets comes from this mechanism. The diagnostic runs are not part of the results.
"""
import os
import sys

import numpy as np
import pandas as pd

import analyze_matrix as am

core, diag, plots = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(plots, exist_ok=True)
a = am.summarize(am.load_runs(core, 20.0, 100.0))
b = am.summarize(am.load_runs(diag, 20.0, 100.0))
keys = ["protocol", "nodes", "speed"]
m = a[keys + ["pdr", "pdr_ci", "pdr_conn", "pdr_conn_ci", "nrl"]].merge(
    b[keys + ["pdr", "pdr_ci", "pdr_conn", "pdr_conn_ci", "nrl"]], on=keys, suffixes=("_default", "_dt1"))
m["delta_pdr_conn"] = m["pdr_conn_dt1"] - m["pdr_conn_default"]
m = m.sort_values(["nodes", "speed", "protocol"])
m.to_csv(os.path.join(plots, "arp_diag.csv"), index=False, float_format="%.3f")

order = [(25, 0.0), (50, 0.0), (100, 0.0), (50, 1.0), (50, 10.0)]
lines = ["\\begin{tabular}{llrrr}", "\\toprule",
         "Point & Protocol & PDR\\(_\\text{conn}\\) default (\\%) & PDR\\(_\\text{conn}\\) DeadTimeout 1 s (\\%) & \\(\\Delta\\) (pp) \\\\",
         "\\midrule"]
for j, (n, s) in enumerate(order):
    for i, p in enumerate(am.PROTOCOLS):
        r = m[(m.protocol == p) & (m.nodes == n) & (m.speed == s)]
        if r.empty:
            continue
        r = r.iloc[0]
        first = f"{n} n, {s:g} m/s" if i == 0 else ""
        lines.append(f"{first} & {am.LABEL[p]} & {am.fmt(r.pdr_conn_default, r.pdr_conn_ci_default, 1)} & "
                     f"{am.fmt(r.pdr_conn_dt1, r.pdr_conn_ci_dt1, 1)} & {r.delta_pdr_conn:+.1f} \\\\")
    if j < len(order) - 1:
        lines.append("\\midrule")
lines += ["\\bottomrule", "\\end{tabular}"]
with open(os.path.join(plots, "arp_diag.tex"), "w") as f:
    f.write("\n".join(lines) + "\n")

print(m[keys + ["pdr_default", "pdr_dt1", "pdr_conn_default", "pdr_conn_dt1", "delta_pdr_conn",
                "nrl_default", "nrl_dt1"]].round(2).to_string(index=False))
