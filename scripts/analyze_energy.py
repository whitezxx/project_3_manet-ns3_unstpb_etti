#!/usr/bin/env python3
"""
analyze_energy.py -- Extension B: radio energy per protocol (Project 3).

Usage:
    python3 analyze_energy.py <results_dir> <plots_dir> [--warmup 20]

Input : runs made with --energy=phy (run_matrix.sh with EXTRA="--energy=phy"); every run has
        <tag>_energy.csv (t, node, energy_J: cumulative radio energy of each node).
Output: energy_runs.csv, energy_summary.csv, table_energy.tex,
        fig_j_per_pkt, fig_mj_comm_per_pkt, fig_power_node, fig_comm_share (.png and .pdf)

Definitions (measurement window = [warmup, end of run], the same as for the other KPIs):
    E_total   sum over nodes of E_i(end) - E_i(warmup)                                   (J)
    E_idle    energy the radios would use if they were idle the whole window:
              nodes x V x I_idle x window = n x 3 V x 0.273 A x 180 s                      (J)
    E_comm    E_total - E_idle: extra energy for transmitting and receiving              (J)
              (ns-3 default currents: Tx 0.380 A, Rx 0.313 A, idle = CCA busy = 0.273 A)
    j_per_pkt       E_total / data packets delivered                                    (J/packet)
    mj_comm_per_pkt E_comm / data packets delivered                                     (mJ/packet)
    power_node      E_total / (nodes x window)                                          (W)
"""
import argparse
import os

import numpy as np
import pandas as pd

import analyze_matrix as am

V_SUPPLY = 3.0   # BasicEnergySupplyVoltageV (ns-3 default)
I_IDLE = 0.273   # WifiRadioEnergyModel IdleCurrentA (ns-3 default)

am.KPI_INFO.update({
    "j_per_pkt": ("Energy per delivered packet (J)", "Radio energy per delivered data packet"),
    "mj_comm_per_pkt": ("Above idle / delivered pkt (mJ)",
                        "Tx/Rx energy above idle per delivered data packet"),
    "power_node": ("Mean radio power per node (W)", "Mean radio power per node"),
    "comm_share": ("Energy above idle (% of total)", "Share of the radio energy above idle"),
})
am.LOG_KPIS.update({"j_per_pkt", "mj_comm_per_pkt"})


def energy_of_run(base, nodes, warmup):
    e = pd.read_csv(base + "_energy.csv")
    t_end = e["t"].max()
    # last snapshot at or before the warm-up (snapshots every 10 s, so exactly `warmup` for 20/40)
    t_w = e.loc[e["t"] <= warmup, "t"].max()
    e_w = e[e["t"] == t_w].set_index("node")["energy_J"]
    e_end = e[e["t"] == t_end].set_index("node")["energy_J"]
    window = t_end - t_w
    e_total = (e_end - e_w).sum()
    e_idle = nodes * V_SUPPLY * I_IDLE * window
    return e_total, e_idle, window


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("plots")
    ap.add_argument("--warmup", type=float, default=20.0)
    ap.add_argument("--range", type=float, default=100.0)
    args = ap.parse_args()
    os.makedirs(args.plots, exist_ok=True)

    runs = am.load_runs(args.results, args.warmup, args.range)
    rows = []
    for _, r in runs.iterrows():
        base = os.path.join(args.results, f"{r['protocol']}_n{r['nodes']}_s{r['speed']:g}_r{r['run']}")
        e_total, e_idle, window = energy_of_run(base, r["nodes"], args.warmup)
        e_comm = e_total - e_idle
        rows.append({
            "protocol": r["protocol"], "nodes": r["nodes"], "speed": r["speed"], "run": r["run"],
            "received": r["received"], "pdr": r["pdr"], "ctrl_pkts": r["ctrl_pkts"],
            "e_total_J": e_total, "e_idle_J": e_idle, "e_comm_J": e_comm,
            "comm_share": 100.0 * e_comm / e_total,
            "j_per_pkt": e_total / r["received"] if r["received"] else np.nan,
            "mj_comm_per_pkt": 1000.0 * e_comm / r["received"] if r["received"] else np.nan,
            "power_node": e_total / (r["nodes"] * window),
        })
    er = pd.DataFrame(rows).sort_values(["protocol", "nodes", "speed", "run"])
    er.to_csv(os.path.join(args.plots, "energy_runs.csv"), index=False, float_format="%.5f")
    summary = am.summarize(er)
    summary.to_csv(os.path.join(args.plots, "energy_summary.csv"), index=False, float_format="%.5f")

    footnote = ("--energy=phy: PHY-state energy, WifiRadioEnergyModel default currents, 3 V; "
                f"window {args.warmup:g}-200 s; 20 pkt/s offered; seeds 1-5")
    for k in ["j_per_pkt", "mj_comm_per_pkt", "power_node", "comm_share"]:
        am.plot_kpi(summary, k, args.plots, footnote)

    # LaTeX table: every matrix point
    lines = ["\\begin{tabular}{llrrrr}", "\\toprule",
             "Point & Protocol & J / delivered pkt & mJ above idle / pkt & Above idle (\\%) & "
             "Power / node (W) \\\\", "\\midrule"]
    pts = [(25, 0.0), (50, 0.0), (100, 0.0), (50, 1.0), (50, 10.0)]
    for j, (n, s) in enumerate(pts):
        for i, p in enumerate(am.PROTOCOLS):
            r = summary[(summary.protocol == p) & (summary.nodes == n) & (summary.speed == s)]
            if r.empty:
                continue
            r = r.iloc[0]
            first = f"{n} n, {s:g} m/s" if i == 0 else ""
            lines.append(f"{first} & {am.LABEL[p]} & {am.fmt(r.j_per_pkt, r.j_per_pkt_ci, 3)} & "
                         f"{am.fmt(r.mj_comm_per_pkt, r.mj_comm_per_pkt_ci, 1)} & "
                         f"{am.fmt(r.comm_share, r.comm_share_ci, 2)} & "
                         f"{am.fmt(r.power_node, r.power_node_ci, 4)} \\\\")
        if j < len(pts) - 1:
            lines.append("\\midrule")
    lines += ["\\bottomrule", "\\end{tabular}"]
    with open(os.path.join(args.plots, "table_energy.tex"), "w") as f:
        f.write("\n".join(lines) + "\n")

    show = ["protocol", "nodes", "speed", "j_per_pkt", "j_per_pkt_ci", "mj_comm_per_pkt",
            "mj_comm_per_pkt_ci", "comm_share", "power_node", "pdr"]
    print(summary[show].sort_values(["nodes", "speed", "protocol"]).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
