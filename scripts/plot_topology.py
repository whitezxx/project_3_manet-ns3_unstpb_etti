#!/usr/bin/env python3
"""
plot_topology.py -- network topology figure for the report (Project 3).

Usage:
    python3 plot_topology.py <results_dir> <plots_dir> [--run 1] [--range 100] [--protocol aodv]

Draws, for the static points (25, 50, 100 nodes) of one seed: the nodes at their positions
(_pos.csv, t = 0), the unit-disk links (distance <= range), the connected components (colours) and
the 10 source -> sink pairs (_flows.csv): solid arrow = a path exists, dashed = partitioned.
Positions and flows do not depend on the protocol (fixed RNG streams).
Output: <plots_dir>/fig_topology.png/.pdf
"""
import argparse
import os

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import analyze_matrix as am


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("plots")
    ap.add_argument("--run", type=int, default=1)
    ap.add_argument("--range", type=float, default=100.0)
    ap.add_argument("--protocol", default="aodv")
    args = ap.parse_args()
    os.makedirs(args.plots, exist_ok=True)

    fig, axes = plt.subplots(1, 3, figsize=(13, 4.6))
    cmap = plt.get_cmap("tab20")
    for ax, n in zip(axes, [25, 50, 100]):
        base = os.path.join(args.results, f"{args.protocol}_n{n}_s0_r{args.run}")
        pos = pd.read_csv(base + "_pos.csv")
        pos = pos[pos["t"] == pos["t"].min()].sort_values("node")
        xy = pos[["x", "y"]].to_numpy()
        flows = pd.read_csv(base + "_flows.csv")
        label = am.components(xy, args.range)
        # links
        d2 = ((xy[:, None, :] - xy[None, :, :]) ** 2).sum(axis=2)
        for i, j in zip(*np.nonzero(np.triu(d2 <= args.range ** 2, k=1))):
            ax.plot(xy[[i, j], 0], xy[[i, j], 1], color="0.75", linewidth=0.6, zorder=1)
        # nodes, coloured by component (the largest component first)
        order = pd.Series(label).value_counts().index.tolist()
        colours = [cmap(order.index(c) % 20) for c in label]
        ax.scatter(xy[:, 0], xy[:, 1], s=18, c=colours, edgecolors="k", linewidths=0.4, zorder=3)
        # flows
        reach = 0
        for _, f in flows.iterrows():
            s, t = int(f["src"]), int(f["dst"])
            ok = label[s] == label[t]
            reach += ok
            ax.annotate("", xy=xy[t], xytext=xy[s], zorder=2,
                        arrowprops=dict(arrowstyle="->", color="tab:red" if ok else "tab:purple",
                                        linestyle="-" if ok else "--", linewidth=1.1, alpha=0.85))
        k = n * np.pi * args.range ** 2 / 500.0 ** 2
        nc = len(set(label))
        ax.set_title(f"{n} nodes (k = {k:.1f}): {nc} component{'s' if nc > 1 else ''}, "
                     f"{reach}/{len(flows)} flows with a path", fontsize=9)
        ax.set_xlim(0, 500)
        ax.set_ylim(0, 500)
        ax.set_aspect("equal")
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
    fig.suptitle(f"Static topologies of seed {args.run} (500 m x 500 m, range {args.range:g} m): "
                 "grey = links, colour = connected component, red arrow = flow with a path, "
                 "dashed purple = partitioned flow", fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(args.plots, "fig_topology.png"), dpi=150)
    fig.savefig(os.path.join(args.plots, "fig_topology.pdf"))
    plt.close(fig)


if __name__ == "__main__":
    main()
