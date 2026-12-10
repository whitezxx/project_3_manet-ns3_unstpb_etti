#!/usr/bin/env python3
"""
analyze_matrix.py -- KPIs, 95 % confidence intervals and plots for the core matrix (Project 3).

Usage:
    python3 analyze_matrix.py <results_dir> <plots_dir> [--warmup 20] [--range 100]
                              [--warmup-study 20 40]

Input : the CSV logs written by manet-compare.cc for every run in <results_dir>
        (<tag>_tx.csv, _rx.csv, _ctrl.csv, _hops.csv, _pos.csv, _flows.csv, _summary.csv),
        tag = <protocol>_n<nodes>_s<speed>_r<run>.
Output (in <plots_dir>):
    kpis_runs.csv            one row per run (every KPI of that run)
    kpis_summary.csv         one row per protocol and matrix point: mean, 95 % CI, n of every KPI
    table_density.tex, table_speed.tex   LaTeX tables (mean +/- CI) for the report
    warmup_sensitivity.csv   KPIs with every warm-up of --warmup-study
    connectivity.csv         per run and flow: share of offered packets sent while a path existed
    fig_<kpi>.png/.pdf       KPI vs density (left) and vs speed (right), error bars = 95 % CI
    fig_pdr_time_<point>.png PDR per 10 s bin (convergence), mean over seeds
    fig_ctrl_time.png        control packets per second, 50 nodes static, seed 1

KPI definitions (computed per run, after the warm-up, then averaged over seeds):
    pdr          data packets received / data packets offered by the sources (%)
    pdr_conn     same, only packets sent while source and sink were connected in the
                 unit-disk graph (distance <= range) -- removes the effect of partitions (%)
    conn_share   offered packets sent while a path existed / all offered packets (%)
    delay_*      end-to-end delay t_rx - t_tx (ms): mean, p50, p95 (p99 only if >= 1000 samples)
    jitter       mean |d_i - d_(i-1)| over consecutive received packets of a flow, mean over flows (ms)
    nrl          routing control packets transmitted (all nodes, forwards included) / data packets delivered
    nrl_bytes    routing control bytes (IP level) / data bytes delivered (UDP payload, 128 B/packet)
    ctrl_kbps    routing control bit rate on the channel (kbit/s, IP level)
    hops         mean hop count of the delivered packets, from the IP TTL at the sink
    thr_flow     mean throughput per flow (kbit/s, UDP payload)
"""
import argparse
import glob
import os
import re
from collections import deque

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")  # write files, no window
import matplotlib.pyplot as plt

PROTOCOLS = ["aodv", "olsr", "dsdv"]
LABEL = {"aodv": "AODV", "olsr": "OLSR", "dsdv": "DSDV"}
COLOR = {"aodv": "tab:blue", "olsr": "tab:green", "dsdv": "tab:red"}
MARKER = {"aodv": "o", "olsr": "s", "dsdv": "^"}
TAG = re.compile(r"(?P<protocol>[a-z]+)_n(?P<nodes>\d+)_s(?P<speed>[\d.]+)_r(?P<run>\d+)_summary\.csv$")

# Student t quantile t_{0.975, df} for df = 1..10 (no SciPy needed)
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
        9: 2.262, 10: 2.228}

# KPI -> (axis label, title) for the plots
KPI_INFO = {
    "pdr": ("PDR (%)", "Packet delivery ratio"),
    "pdr_conn": ("PDR, connected packets (%)", "PDR excluding partitions"),
    "delay_mean": ("Mean delay (ms)", "Mean end-to-end delay"),
    "delay_p95": ("Delay p95 (ms)", "95th percentile of the end-to-end delay"),
    "jitter": ("Jitter (ms)", "Jitter"),
    "nrl": ("NRL (control pkts / delivered pkt)", "Normalized routing load"),
    "nrl_bytes": ("Control bytes / delivered data byte", "Normalized routing load in bytes"),
    "ctrl_kbps": ("Control traffic (kbit/s)", "Routing control bit rate"),
    "hops": ("Mean hop count", "Average hop count"),
    "thr_flow": ("Throughput per flow (kbit/s)", "Mean throughput per flow"),
}
TABLE_KPIS = ["pdr", "pdr_conn", "delay_mean", "delay_p95", "jitter", "nrl", "hops"]
# KPIs that span several orders of magnitude -> logarithmic y axis
LOG_KPIS = {"delay_mean", "delay_p95", "jitter"}


# ----------------------------------------------------------------------------- connectivity
def components(xy, rng):
    """Connected components of the unit-disk graph: label per node."""
    n = len(xy)
    d2 = ((xy[:, None, :] - xy[None, :, :]) ** 2).sum(axis=2)
    adj = d2 <= rng * rng
    label = -np.ones(n, dtype=int)
    c = 0
    for s in range(n):
        if label[s] >= 0:
            continue
        label[s] = c
        q = deque([s])
        while q:
            u = q.popleft()
            for v in np.nonzero(adj[u] & (label < 0))[0]:
                label[v] = c
                q.append(v)
        c += 1
    return label


_conn_cache = {}


def connectivity(base, key, rng):
    """{snapshot time: component label per node}. Positions do not depend on the protocol
    (fixed RNG streams), so the result is cached per (nodes, speed, run)."""
    if key in _conn_cache:
        return _conn_cache[key]
    pos = pd.read_csv(base + "_pos.csv")
    snaps = {}
    for t, g in pos.groupby("t"):
        g = g.sort_values("node")
        snaps[float(t)] = components(g[["x", "y"]].to_numpy(), rng)
    _conn_cache[key] = snaps
    return snaps


def connected_mask(tx, flows, snaps):
    """Boolean per offered packet: source and sink in the same component at the last
    position snapshot before the send time."""
    times = np.array(sorted(snaps))
    idx = np.searchsorted(times, tx["t_tx"].to_numpy(), side="right") - 1
    idx = np.clip(idx, 0, len(times) - 1)
    src = flows.set_index("flow")["src"].reindex(tx["flow"]).to_numpy()
    dst = flows.set_index("flow")["dst"].reindex(tx["flow"]).to_numpy()
    labels = np.stack([snaps[t] for t in times])  # snapshots x nodes
    return labels[idx, src] == labels[idx, dst]


# ----------------------------------------------------------------------------- one run
def kpis_of_one_run(base, meta, warmup, rng, conn_rows=None):
    tx = pd.read_csv(base + "_tx.csv")      # flow, seq, t_tx, bytes
    rx = pd.read_csv(base + "_rx.csv")      # flow, seq, t_tx, t_rx, delay_ms, bytes
    ctrl = pd.read_csv(base + "_ctrl.csv")  # t, node, port, bytes
    hops = pd.read_csv(base + "_hops.csv")  # flow, seq, t_tx, t_rx, ttl, hops
    flows = pd.read_csv(base + "_flows.csv")
    summ = pd.read_csv(base + "_summary.csv").iloc[0]
    sim_time = float(summ["sim_time"])

    # warm-up: packets SENT before `warmup` are ignored in tx and rx; control from `warmup` on
    tx = tx[tx["t_tx"] >= warmup].copy()
    rx = rx[rx["t_tx"] >= warmup].copy()
    hops = hops[hops["t_tx"] >= warmup]
    ctrl = ctrl[ctrl["t"] >= warmup]
    measured = sim_time - warmup

    sent, received = len(tx), len(rx)
    # _rx.csv "bytes" is the size seen by PacketSink AFTER it removed the 20 B SeqTsSizeHeader
    # (108 for a 128 B packet): take the UDP payload size of each packet from _tx.csv instead.
    rx = rx.drop(columns="bytes").merge(tx[["flow", "seq", "bytes"]], on=["flow", "seq"], how="left")
    rx = rx.sort_values(["flow", "seq"])
    jitter_per_flow = rx.groupby("flow")["delay_ms"].apply(lambda d: d.diff().abs().mean())
    data_bytes_rx = rx["bytes"].sum()

    # connectivity of each offered packet
    snaps = connectivity(base, (meta["nodes"], meta["speed"], meta["run"]), rng)
    tx["conn"] = connected_mask(tx, flows, snaps)
    conn_keys = set(zip(tx.loc[tx["conn"], "flow"], tx.loc[tx["conn"], "seq"]))
    rx_conn = sum((f, s) in conn_keys for f, s in zip(rx["flow"], rx["seq"]))
    n_conn = int(tx["conn"].sum())
    if conn_rows is not None:
        for f, g in tx.groupby("flow"):
            conn_rows.append({**meta, "flow": int(f), "offered": len(g),
                              "conn_share": 100.0 * g["conn"].mean(),
                              "received": int((rx["flow"] == f).sum())})

    thr = rx.groupby("flow")["bytes"].sum().reindex(flows["flow"], fill_value=0) * 8 / measured / 1000

    out = {
        "sent": sent,
        "received": received,
        "pdr": 100.0 * received / sent if sent else np.nan,
        "conn_share": 100.0 * n_conn / sent if sent else np.nan,
        "pdr_conn": 100.0 * rx_conn / n_conn if n_conn else np.nan,
        "delay_mean": rx["delay_ms"].mean(),
        "delay_p50": rx["delay_ms"].quantile(0.50),
        "delay_p95": rx["delay_ms"].quantile(0.95),
        "delay_p99": rx["delay_ms"].quantile(0.99) if received >= 1000 else np.nan,
        "jitter": jitter_per_flow.mean(),
        "ctrl_pkts": len(ctrl),
        "ctrl_bytes": int(ctrl["bytes"].sum()),
        "ctrl_kbps": ctrl["bytes"].sum() * 8 / measured / 1000,
        "nrl": len(ctrl) / received if received else np.nan,
        "nrl_bytes": ctrl["bytes"].sum() / data_bytes_rx if data_bytes_rx else np.nan,
        "hops": hops["hops"].mean(),
        "hops_max": hops["hops"].max(),
        "thr_flow": thr.mean(),
        "dead_flows": int(len(flows) - rx["flow"].nunique()),
        "partitioned_flows": int(len(flows) - tx.loc[tx["conn"], "flow"].nunique()),
        "src_drops_total": int(summ["src_drops"]),
        "wall_s": float(summ["wall_s"]),
        "offered_pps": sent / measured,
        "measured_s": measured,
    }
    return out


def load_runs(results, warmup, rng, conn_rows=None):
    rows = []
    for path in sorted(glob.glob(os.path.join(results, "*_summary.csv"))):
        m = TAG.search(os.path.basename(path))
        if not m:
            continue
        base = path[: -len("_summary.csv")]
        meta = {"protocol": m["protocol"], "nodes": int(m["nodes"]),
                "speed": float(m["speed"]), "run": int(m["run"])}
        rows.append({**meta, **kpis_of_one_run(base, meta, warmup, rng, conn_rows)})
    if not rows:
        raise SystemExit(f"no runs in {results}")
    return pd.DataFrame(rows).sort_values(["protocol", "nodes", "speed", "run"])


# ----------------------------------------------------------------------------- statistics
def ci95(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n == 0:
        return np.nan, np.nan, 0
    if n == 1:
        return x[0], np.nan, 1
    return x.mean(), T975.get(n - 1, 1.96) * x.std(ddof=1) / np.sqrt(n), n


def summarize(runs):
    kpis = [c for c in runs.columns if c not in ("protocol", "nodes", "speed", "run")]
    rows = []
    for (p, n, s), g in runs.groupby(["protocol", "nodes", "speed"]):
        row = {"protocol": p, "nodes": n, "speed": s, "seeds": len(g)}
        for k in kpis:
            mean, half, cnt = ci95(g[k])
            row[k] = mean
            row[k + "_ci"] = half
        rows.append(row)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- plots
def sweep(summary, p, kind):
    """Rows of the density sweep (speed 0) or the speed sweep (50 nodes)."""
    d = summary[summary["protocol"] == p]
    if kind == "density":
        return d[d["speed"] == 0].sort_values("nodes"), "nodes"
    return d[d["nodes"] == 50].sort_values("speed"), "speed"


def plot_kpi(summary, kpi, plots, footnote):
    ylabel, title = KPI_INFO[kpi]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, kind in zip(axes, ["density", "speed"]):
        for i, p in enumerate(PROTOCOLS):
            d, x = sweep(summary, p, kind)
            if d.empty:
                continue
            xs = np.arange(len(d)) + (i - 1) * 0.06  # small offset so the bars do not overlap
            y = d[kpi].to_numpy()
            ci = np.nan_to_num(d[kpi + "_ci"].to_numpy())
            # on a log axis the lower bar is clipped at 5 % of the mean (CI can cross zero)
            lower = np.minimum(ci, 0.95 * y) if kpi in LOG_KPIS else ci
            ax.errorbar(xs, y, yerr=[lower, ci], label=LABEL[p], color=COLOR[p],
                        marker=MARKER[p], capsize=4, linewidth=1.5)
            ax.set_xticks(np.arange(len(d)))
            if kind == "density":
                ax.set_xticklabels([f"{int(v)}\n(k={v * np.pi * 100**2 / 500**2:.1f})" for v in d[x]])
            else:
                ax.set_xticklabels([f"{v:g}" for v in d[x]])
        ax.set_xlabel("Number of nodes (neighbours per node k), 0 m/s" if kind == "density"
                      else "RandomWaypoint speed (m/s), 50 nodes")
        ax.grid(True, alpha=0.3, which="both")
        if kpi in LOG_KPIS:
            ax.set_yscale("log")
    axes[0].set_ylabel(ylabel + (" -- log scale" if kpi in LOG_KPIS else ""))
    axes[0].legend()
    fig.suptitle(title + " -- mean and 95 % CI over 5 seeds")
    fig.text(0.5, 0.005, footnote, ha="center", fontsize=8, color="0.3")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(os.path.join(plots, f"fig_{kpi}.png"), dpi=150)
    fig.savefig(os.path.join(plots, f"fig_{kpi}.pdf"))
    plt.close(fig)


def plot_pdr_time(results, plots, nodes, speed, bin_s=10):
    """PDR per 10 s bin of send time, mean over seeds: shows the route convergence."""
    fig, ax = plt.subplots(figsize=(7, 3.5))
    for p in PROTOCOLS:
        per_seed = []
        for txf in glob.glob(os.path.join(results, f"{p}_n{nodes}_s{speed:g}_r*_tx.csv")):
            base = txf[: -len("_tx.csv")]
            tx = pd.read_csv(txf)
            rx = pd.read_csv(base + "_rx.csv")
            b_tx = (tx["t_tx"] // bin_s).value_counts().sort_index()
            b_rx = (rx["t_tx"] // bin_s).value_counts().reindex(b_tx.index, fill_value=0)
            per_seed.append(100.0 * b_rx / b_tx)
        if not per_seed:
            continue
        m = pd.concat(per_seed, axis=1).mean(axis=1)
        ax.plot(m.index * bin_s + bin_s / 2, m.values, marker=MARKER[p], color=COLOR[p],
                label=LABEL[p])
    ax.axvline(20, color="0.4", linestyle="--", linewidth=1)
    ax.text(21, ax.get_ylim()[0] + 2, "warm-up 20 s", fontsize=8, color="0.3")
    ax.set_xlabel("Send time (s), 10 s bins")
    ax.set_ylabel("PDR (%)")
    ax.set_title(f"PDR over time, {nodes} nodes, {speed:g} m/s (mean over seeds)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(plots, f"fig_pdr_time_n{nodes}_s{speed:g}.png"), dpi=150)
    fig.savefig(os.path.join(plots, f"fig_pdr_time_n{nodes}_s{speed:g}.pdf"))
    plt.close(fig)


def plot_ctrl_time(results, plots, nodes=50, speed=0, run=1):
    fig, ax = plt.subplots(figsize=(7, 3.5))
    for p in PROTOCOLS:
        f = os.path.join(results, f"{p}_n{nodes}_s{speed:g}_r{run}_ctrl.csv")
        if not os.path.exists(f):
            continue
        c = pd.read_csv(f)
        per_s = c["t"].astype(int).value_counts().sort_index()
        ax.plot(per_s.index, per_s.values, color=COLOR[p], label=LABEL[p], linewidth=1)
    ax.set_xlabel("Simulated time (s)")
    ax.set_ylabel("Control packets / s (all nodes)")
    ax.set_title(f"Routing control traffic, {nodes} nodes, {speed:g} m/s, seed {run}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(plots, "fig_ctrl_time.png"), dpi=150)
    fig.savefig(os.path.join(plots, "fig_ctrl_time.pdf"))
    plt.close(fig)


# ----------------------------------------------------------------------------- LaTeX tables
def fmt(m, h, digits):
    if np.isnan(m):
        return "--"
    if np.isnan(h):
        return f"{m:.{digits}f}"
    return f"{m:.{digits}f} $\\pm$ {h:.{digits}f}"


def latex_table(summary, kind, path):
    digits = {"pdr": 1, "pdr_conn": 1, "delay_mean": 2, "delay_p95": 2, "jitter": 2, "nrl": 2,
              "hops": 2}
    head = {"pdr": "PDR (\\%)", "pdr_conn": "PDR$_\\text{conn}$ (\\%)", "delay_mean": "Delay (ms)",
            "delay_p95": "p95 (ms)", "jitter": "Jitter (ms)", "nrl": "NRL", "hops": "Hops"}
    xcol = "nodes" if kind == "density" else "speed"
    lines = ["\\begin{tabular}{ll" + "r" * len(TABLE_KPIS) + "}", "\\toprule",
             ("Nodes" if kind == "density" else "Speed (m/s)") + " & Protocol & "
             + " & ".join(head[k] for k in TABLE_KPIS) + " \\\\", "\\midrule"]
    pts = sorted(set(sweep(summary, "aodv", kind)[0][xcol]))
    for j, v in enumerate(pts):
        for i, p in enumerate(PROTOCOLS):
            d, _ = sweep(summary, p, kind)
            r = d[d[xcol] == v]
            if r.empty:
                continue
            r = r.iloc[0]
            first = f"{v:g}" if i == 0 else ""
            lines.append(first + " & " + LABEL[p] + " & "
                         + " & ".join(fmt(r[k], r[k + "_ci"], digits[k]) for k in TABLE_KPIS)
                         + " \\\\")
        if j < len(pts) - 1:
            lines.append("\\midrule")
    lines += ["\\bottomrule", "\\end{tabular}"]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("plots")
    ap.add_argument("--warmup", type=float, default=20.0)
    ap.add_argument("--range", type=float, default=100.0, help="radio range for the BFS (m)")
    ap.add_argument("--warmup-study", type=float, nargs="*", default=[20.0, 40.0])
    args = ap.parse_args()
    os.makedirs(args.plots, exist_ok=True)

    conn_rows = []
    runs = load_runs(args.results, args.warmup, args.range, conn_rows)
    runs.to_csv(os.path.join(args.plots, "kpis_runs.csv"), index=False, float_format="%.4f")
    pd.DataFrame(conn_rows).to_csv(os.path.join(args.plots, "connectivity.csv"), index=False,
                                   float_format="%.2f")
    summary = summarize(runs)
    summary.to_csv(os.path.join(args.plots, "kpis_summary.csv"), index=False, float_format="%.4f")

    # sanity numbers printed next to every result
    measured = runs["measured_s"].iloc[0]
    footnote = (f"10 CBR/UDP flows x 2 pkt/s x 128 B = 20 pkt/s (20.48 kbit/s); 200 s simulated, "
                f"first {args.warmup:g} s discarded ({measured:g} s measured); seeds 1-5")
    for kpi in KPI_INFO:
        plot_kpi(summary, kpi, args.plots, footnote)
    for (n, s) in sorted(set(zip(runs["nodes"], runs["speed"]))):
        plot_pdr_time(args.results, args.plots, n, s)
    plot_ctrl_time(args.results, args.plots)
    latex_table(summary, "density", os.path.join(args.plots, "table_density.tex"))
    latex_table(summary, "speed", os.path.join(args.plots, "table_speed.tex"))

    # warm-up sensitivity
    ws = []
    for w in args.warmup_study:
        s = summarize(load_runs(args.results, w, args.range))
        s.insert(0, "warmup", w)
        ws.append(s)
    pd.concat(ws).to_csv(os.path.join(args.plots, "warmup_sensitivity.csv"), index=False,
                         float_format="%.4f")

    # console summary
    show = ["protocol", "nodes", "speed", "seeds", "pdr", "pdr_ci", "pdr_conn", "delay_mean",
            "delay_p95", "jitter", "nrl", "hops", "wall_s"]
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(summary[show].sort_values(["nodes", "speed", "protocol"]).round(2).to_string(index=False))
    print(f"\n{len(runs)} runs; outputs in {args.plots}")


if __name__ == "__main__":
    main()
