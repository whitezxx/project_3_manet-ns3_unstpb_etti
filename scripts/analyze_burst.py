#!/usr/bin/env python3
"""
analyze_burst.py -- Extension C: bursty traffic vs CBR (Project 3).

Usage:
    python3 analyze_burst.py <burst_results> <cbr_results> <plots_dir> [--warmup 20]
                             [--per-burst 30]

Input : <burst_results>  runs made with --traffic=burst (10 pkt/s for 3 s every 30 s per flow)
        <cbr_results>    the core matrix (2 pkt/s CBR per flow), same points and seeds
Output: burst_runs.csv, burst_summary.csv     KPIs of the burst runs (same definitions as the matrix)
        burst_vs_cbr.csv, table_burst.tex     burst vs CBR, mean +/- 95 % CI
        fig_burst_vs_cbr.png/.pdf             PDR, p95 delay and NRL: CBR (solid) vs burst (dashed)
        fig_burst_position_<point>.png/.pdf   PDR and mean delay vs packet index inside a burst

Offered load: CBR 10 flows x 2 pkt/s = 20 pkt/s for the whole run; burst 10 flows x 10 pkt/s
= 100 pkt/s during 3 s every 30 s (10 pkt/s on average). The flows start within [1, 2] s, so the
bursts of the 10 flows overlap. The NRL is therefore not directly comparable (fewer packets
delivered per control packet); PDR and delay are.
"""
import argparse
import glob
import os

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import analyze_matrix as am

POINTS = [(25, 0.0), (50, 0.0), (100, 0.0), (50, 1.0), (50, 10.0)]


def position_in_burst(results, nodes, speed, warmup, per_burst):
    """Per protocol: PDR and mean delay of the j-th packet of a burst (j = 0..per_burst-1),
    pooled over bursts, flows and seeds (only flows with a path, so partitions do not hide
    the effect)."""
    out = {}
    for p in am.PROTOCOLS:
        txs, rxs = [], []
        for txf in sorted(glob.glob(os.path.join(results, f"{p}_n{nodes}_s{speed:g}_r*_tx.csv"))):
            base = txf[: -len("_tx.csv")]
            run = int(base.rsplit("_r", 1)[1])
            tx = pd.read_csv(txf)
            rx = pd.read_csv(base + "_rx.csv")
            flows = pd.read_csv(base + "_flows.csv")
            snaps = am.connectivity(base, (nodes, speed, run), 100.0)
            tx = tx[tx["t_tx"] >= warmup].copy()
            tx["conn"] = am.connected_mask(tx, flows, snaps)
            tx = tx[tx["conn"]]
            tx["run"] = run
            rx = rx[rx["t_tx"] >= warmup].copy()
            rx["run"] = run
            txs.append(tx)
            rxs.append(rx)
        if not txs:
            continue
        tx = pd.concat(txs)
        rx = pd.concat(rxs)
        tx["j"] = tx["seq"] % per_burst
        m = tx.merge(rx[["run", "flow", "seq", "delay_ms"]], on=["run", "flow", "seq"], how="left")
        g = m.groupby("j")
        out[p] = pd.DataFrame({"pdr": 100.0 * g["delay_ms"].count() / g.size(),
                               "delay": g["delay_ms"].mean()})
    return out


def plot_position(pos, nodes, speed, plots):
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for p, d in pos.items():
        axes[0].plot(d.index, d["pdr"], marker=am.MARKER[p], color=am.COLOR[p], label=am.LABEL[p],
                     markersize=4)
        axes[1].plot(d.index, d["delay"], marker=am.MARKER[p], color=am.COLOR[p], label=am.LABEL[p],
                     markersize=4)
    axes[0].set_ylabel("PDR (%)")
    axes[1].set_ylabel("Mean delay (ms) -- log scale")
    axes[1].set_yscale("log")
    for ax in axes:
        ax.set_xlabel("Packet index inside the burst (0 = first, 100 ms apart)")
        ax.grid(True, alpha=0.3, which="both")
    axes[0].legend()
    fig.suptitle(f"Bursty traffic, {nodes} nodes, {speed:g} m/s: packets with a path, "
                 "pooled over bursts, flows and 5 seeds")
    fig.tight_layout()
    name = f"fig_burst_position_n{nodes}_s{speed:g}"
    fig.savefig(os.path.join(plots, name + ".png"), dpi=150)
    fig.savefig(os.path.join(plots, name + ".pdf"))
    plt.close(fig)


def plot_vs_cbr(both, plots):
    kpis = [("pdr", "PDR (%)", False), ("delay_p95", "Delay p95 (ms)", True),
            ("pdr_conn", "PDR, connected packets (%)", False)]
    labels = [f"{n} n\n{s:g} m/s" for n, s in POINTS]
    fig, axes = plt.subplots(1, len(kpis), figsize=(13, 3.8))
    for ax, (k, ylabel, logy) in zip(axes, kpis):
        for i, p in enumerate(am.PROTOCOLS):
            for traffic, style in [("cbr", "-"), ("burst", "--")]:
                d = both[(both.protocol == p) & (both.traffic == traffic)]
                y, ci = [], []
                for n, s in POINTS:
                    r = d[(d.nodes == n) & (d.speed == s)]
                    y.append(r[k].iloc[0] if not r.empty else np.nan)
                    ci.append(r[k + "_ci"].iloc[0] if not r.empty else np.nan)
                y = np.array(y)
                ci = np.nan_to_num(np.array(ci))
                lower = np.minimum(ci, 0.95 * y) if logy else ci
                xs = np.arange(len(POINTS)) + (i - 1) * 0.08 + (0.03 if traffic == "burst" else 0)
                ax.errorbar(xs, y, yerr=[lower, ci], color=am.COLOR[p], marker=am.MARKER[p],
                            linestyle=style, capsize=3, markersize=4,
                            label=f"{am.LABEL[p]} {traffic.upper()}")
        ax.set_xticks(np.arange(len(POINTS)))
        ax.set_xticklabels(labels, fontsize=8)
        ax.set_ylabel(ylabel + (" -- log scale" if logy else ""))
        if logy:
            ax.set_yscale("log")
        ax.grid(True, alpha=0.3, which="both")
    axes[0].legend(fontsize=7, ncol=2)
    fig.suptitle("CBR (2 pkt/s, solid) vs bursty traffic (10 pkt/s for 3 s every 30 s, dashed): "
                 "mean and 95 % CI over 5 seeds")
    fig.tight_layout()
    fig.savefig(os.path.join(plots, "fig_burst_vs_cbr.png"), dpi=150)
    fig.savefig(os.path.join(plots, "fig_burst_vs_cbr.pdf"))
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("burst")
    ap.add_argument("cbr")
    ap.add_argument("plots")
    ap.add_argument("--warmup", type=float, default=20.0)
    ap.add_argument("--range", type=float, default=100.0)
    ap.add_argument("--per-burst", type=int, default=30, help="packets per burst (10 Hz x 3 s)")
    args = ap.parse_args()
    os.makedirs(args.plots, exist_ok=True)

    burst = am.load_runs(args.burst, args.warmup, args.range)
    burst.to_csv(os.path.join(args.plots, "burst_runs.csv"), index=False, float_format="%.4f")
    sb = am.summarize(burst)
    sb.to_csv(os.path.join(args.plots, "burst_summary.csv"), index=False, float_format="%.4f")
    sc = am.summarize(am.load_runs(args.cbr, args.warmup, args.range))
    sb["traffic"], sc["traffic"] = "burst", "cbr"
    both = pd.concat([sc, sb], ignore_index=True)
    both.to_csv(os.path.join(args.plots, "burst_vs_cbr.csv"), index=False, float_format="%.4f")

    plot_vs_cbr(both, args.plots)
    for n, s in POINTS:
        pos = position_in_burst(args.burst, n, s, args.warmup, args.per_burst)
        if pos:
            plot_position(pos, n, s, args.plots)
            if (n, s) == (50, 0.0):
                pd.concat(pos, axis=1).to_csv(os.path.join(args.plots, "burst_position_n50_s0.csv"),
                                              float_format="%.3f")

    # LaTeX table
    lines = ["\\begin{tabular}{llrrrrrr}", "\\toprule",
             " & & \\multicolumn{2}{c}{PDR (\\%)} & \\multicolumn{2}{c}{PDR$_\\text{conn}$ (\\%)} & "
             "\\multicolumn{2}{c}{Delay p95 (ms)} \\\\",
             "Point & Protocol & CBR & Burst & CBR & Burst & CBR & Burst \\\\", "\\midrule"]
    for j, (n, s) in enumerate(POINTS):
        for i, p in enumerate(am.PROTOCOLS):
            c = sc[(sc.protocol == p) & (sc.nodes == n) & (sc.speed == s)]
            b = sb[(sb.protocol == p) & (sb.nodes == n) & (sb.speed == s)]
            if c.empty or b.empty:
                continue
            c, b = c.iloc[0], b.iloc[0]
            first = f"{n} n, {s:g} m/s" if i == 0 else ""
            cells = []
            for k, dg in [("pdr", 1), ("pdr_conn", 1), ("delay_p95", 1)]:
                cells += [am.fmt(c[k], c[k + "_ci"], dg), am.fmt(b[k], b[k + "_ci"], dg)]
            lines.append(f"{first} & {am.LABEL[p]} & " + " & ".join(cells) + " \\\\")
        if j < len(POINTS) - 1:
            lines.append("\\midrule")
    lines += ["\\bottomrule", "\\end{tabular}"]
    with open(os.path.join(args.plots, "table_burst.tex"), "w") as f:
        f.write("\n".join(lines) + "\n")

    show = ["traffic", "protocol", "nodes", "speed", "sent", "pdr", "pdr_ci", "pdr_conn",
            "delay_mean", "delay_p95", "jitter", "nrl", "ctrl_kbps"]
    print(both[show].sort_values(["nodes", "speed", "protocol", "traffic"]).round(2)
          .to_string(index=False))


if __name__ == "__main__":
    main()
