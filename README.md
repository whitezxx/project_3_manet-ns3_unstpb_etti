# Project 3 -- MANET routing in ns-3: AODV vs OLSR vs DSDV

Data Communications group project, 2026-2027.
Team: Lupu Gabriel-Irinel (simulation, C++), Filimon Alexandra-Elena (instrumentation, batch),
Ermilios Ilias-Alexandros (analysis, report).

## What this repository does

It compares three ad-hoc routing protocols in ns-3.48 (AODV, reactive; OLSR, proactive link-state;
DSDV, proactive distance-vector). All three run on the same topology, traffic and seeds. The
comparison measures packet delivery ratio, end-to-end delay, jitter, normalized routing load and
hop count, under different node densities and speeds.

**Status (final):**

* core matrix complete: 3 protocols x 5 points x 5 seeds = **75 runs**, mean +/- 95 % CI;
* Extension B (radio energy per delivered packet): 75 runs;
* Extension C (bursty traffic, 10 Hz for 3 s every 30 s): 75 runs;
* every number, figure and table is produced from the raw CSV logs by **one command**
  (`reproduce_all.sh`); the raw logs are versioned in `raw_logs/` (compressed `tar.xz`);
* diagnosis of AODV's static losses (ARP dead entries) with an ns-3 debug build: `diag/`.

The final report is in [`report/`](report/), the decision log and all measured details in
[`NOTES.md`](NOTES.md).

## Requirements

* Ubuntu 26.04 (native or WSL2); tested on 12 cores / 24 threads, 15 GB RAM for WSL
* ns-3.48 built with the optimized profile
* Python 3 (tested with 3.14) with pandas, numpy and matplotlib

### Setup from scratch

```bash
# ns-3.48
sudo apt install g++ python3 cmake ninja-build git
mkdir -p ~/project_dc && cd ~/project_dc
git clone https://gitlab.com/nsnam/ns-3-dev.git && cd ns-3-dev
git checkout ns-3.48
./ns3 configure --build-profile=optimized --enable-examples
./ns3 build

# Python packages
sudo apt install python3-pandas python3-numpy python3-matplotlib

# this repository
cd ~/project_dc
git clone https://github.com/whitezxx/project_3_manet-ns3_unstpb_etti.git
cd project_3_manet-ns3_unstpb_etti
```

## Reproduce every result (one command)

```bash
NS3_DIR=~/project_dc/ns-3-dev ./reproduce_all.sh
```

The script links `ns3/manet-compare.cc` into `<ns-3>/scratch/`, builds it once, runs the
four batches (core matrix, energy, burst, ARP diagnostic: 300 simulations, 22 in parallel), checks that every
protocol saw the same flow table at every point and seed, and runs the three analysis scripts.
**About 6-8 minutes** on 12 cores (core matrix alone: 154 s). Peak memory: < 100 MB per
simulation.

| Variable    | Default                 | Meaning |
|-------------|-------------------------|---------|
| `NS3_DIR`   | `~/project_dc/ns-3-dev` | ns-3 directory |
| `JOBS`      | cores - 2               | parallel simulations |
| `SKIP_EXT`  | `0`                     | `1` = core matrix only |
| `FROM_LOGS` | `0`                     | `1` = no simulation, analysis of the logs in `results/` only (16 s) |

The batches are **resumable**: a run is finished only when `<tag>.done` exists; if the batch is
interrupted, run the same command again and only the missing runs are simulated.

### Without simulating: analysis from the versioned raw logs

```bash
mkdir -p results
for a in raw_logs/*.tar.xz; do tar -C results -xJf "$a"; done
(cd raw_logs && sha256sum -c SHA256SUMS)
FROM_LOGS=1 ./reproduce_all.sh
```

### Outputs

| Directory      | Content |
|----------------|---------|
| `results/matrix/`, `results/ext_energy/`, `results/ext_burst/` | raw per-packet CSV logs, one set per run, `logs/<tag>.log` = stdout of each run |
| `plots/matrix/` | `kpis_runs.csv` (one row per run), `kpis_summary.csv` (mean, `_ci` = half-width of the 95 % CI), `fig_<kpi>.png/.pdf` (KPI vs density and vs speed), `fig_pdr_time_*.png` (PDR in 10 s bins: convergence), `fig_ctrl_time.png`, `warmup_sensitivity.csv`, `connectivity.csv`, `table_density.tex`, `table_speed.tex` |
| `plots/energy/` | `energy_runs.csv`, `energy_summary.csv`, `fig_j_per_pkt`, `fig_mj_comm_per_pkt`, `fig_power_node`, `fig_comm_share`, `table_energy.tex` |
| `plots/burst/`  | `burst_vs_cbr.csv`, `fig_burst_vs_cbr`, `fig_burst_position_*` (delay and PDR vs packet index inside a burst), `table_burst.tex` |

### Expected result (core matrix, warm-up 20 s, mean +/- 95 % CI over 5 seeds)

Offered load 10 flows x 2 pkt/s x 128 B = 20 pkt/s (20.48 kbit/s), 200 s simulated, 180 s measured,
3580 packets offered per run.

| Point | Protocol | PDR % | PDR over connected packets % | Delay p95 ms | NRL | Hops |
|-------|----------|------:|-----------------------------:|-------------:|----:|-----:|
| 25 nodes, 0 m/s  | AODV | 36.0 +/- 28.6 | 100.0 | 1.52 | 8.92 | 2.67 |
|                  | OLSR | 36.0 +/- 28.6 | 100.0 | 1.52 | 3.35 | 2.67 |
|                  | DSDV | 35.1 +/- 27.4 |  98.3 | 1.68 | 2.65 | 2.78 |
| 50 nodes, 0 m/s  | AODV | 76.1 +/- 16.8 |  95.6 | 2.90 | 5.85 | 3.83 |
|                  | OLSR | 80.0 +/- 19.6 | 100.0 | 2.40 | 2.58 | 3.78 |
|                  | DSDV | 76.3 +/- 20.1 |  95.1 | 3.43 | 7.13 | 4.21 |
| 100 nodes, 0 m/s | AODV | 94.7 +/- 5.4  |  94.7 | 4.36 | 15.13 | 3.87 |
|                  | OLSR | 100.0 +/- 0.0 | 100.0 | 3.71 | 4.38 | 3.68 |
|                  | DSDV | 99.4 +/- 0.3  |  99.4 | 9.41 | 30.25 | 4.27 |
| 50 nodes, 1 m/s  | AODV | 87.1 +/- 6.0  |  93.4 | 7.16 | 8.75 | 3.03 |
|                  | OLSR | 81.7 +/- 9.6  |  87.6 | 5.88 | 2.54 | 2.65 |
|                  | DSDV | 76.0 +/- 11.1 |  81.3 | 6.46 | 9.86 | 2.82 |
| 50 nodes, 10 m/s | AODV | 59.3 +/- 5.4  |  61.5 | 218.9 | 26.32 | 3.08 |
|                  | OLSR | 22.7 +/- 5.7  |  24.0 | 18.2 | 9.97 | 1.88 |
|                  | DSDV | 21.8 +/- 5.8  |  23.1 | 22.4 | 34.72 | 1.72 |

The large CIs of the static 25/50-node points come from network partitions (the share of flows
with a path depends on the seed); "PDR over connected packets" removes them. Explanations of the
results: `NOTES.md` and the report.

## Midterm baseline (one command, kept for the record)

```bash
NS3_DIR=~/project_dc/ns-3-dev ./run_midterm.sh   # 50 nodes, static, seed 1 -> plots/midterm/
```

| Protocol | Sent | Received | PDR % | Delay p50 (ms) | Delay p95 (ms) | Jitter (ms) | NRL  |
|----------|-----:|---------:|------:|---------------:|---------------:|------------:|-----:|
| AODV     | 3580 |     3217 |  89.9 |           1.92 |           2.32 |        0.51 | 4.14 |
| OLSR     | 3580 |     3222 |  90.0 |           1.92 |           2.32 |        0.10 | 2.30 |
| DSDV     | 3580 |     3148 |  87.9 |           1.92 |           3.12 |        8.46 | 6.34 |

These runs are bit-identical to seed 1 of the 50-node static point of the core matrix.

## Layout

| Path                          | Content                                                        | Owner |
|-------------------------------|----------------------------------------------------------------|-------|
| `ns3/manet-compare.cc`        | ns-3 scenario program (linked into `<ns-3>/scratch/`)          | Lupu Gabriel-Irinel |
| `run_matrix.sh`               | parallel, resumable batch for one matrix (75 runs)             | Filimon Alexandra-Elena |
| `reproduce_all.sh`            | one command: four batches + all analyses                       | Filimon Alexandra-Elena |
| `diag/investigate_aodv_arp.sh`, `diag/aodv_n50_s0_r5_evidence.log` | debug build + NS_LOG diagnosis of the AODV outages, log excerpts | Lupu Gabriel-Irinel |
| `scripts/compare_arp_diag.py` | default vs ARP DeadTimeout 1 s comparison                       | Ermilios Ilias-Alexandros |
| `run_midterm.sh`              | midterm baseline (build + 3 runs + analysis)                   | Filimon Alexandra-Elena |
| `scripts/analyze_matrix.py`   | core-matrix KPIs, 95 % CIs, partitions, warm-up study, figures, LaTeX tables | Ermilios Ilias-Alexandros |
| `scripts/analyze_energy.py`   | Extension B analysis                                           | Ermilios Ilias-Alexandros |
| `scripts/analyze_burst.py`    | Extension C analysis                                           | Ermilios Ilias-Alexandros |
| `scripts/analyze_midterm.py`  | midterm KPIs and plots                                         | Ermilios Ilias-Alexandros |
| `raw_logs/`                   | raw logs of the four batches (`tar.xz`) + `SHA256SUMS`         | Filimon Alexandra-Elena |
| `NOTES.md`                    | decisions, sanity checks, results, measured run times          | all |
| `roadmap/`, `slides/`, `report/` | roadmap, midterm + final slides (`slides/final.pptx`), final report (LaTeX + `report/main.pdf`) | all |

## Scenario program: `manet-compare.cc`

```bash
./ns3 run "manet-compare --protocol=aodv --nodes=50 --speed=0 --run=1 --outDir=results"
```

| Parameter       | Default   | Meaning |
|-----------------|-----------|---------|
| `--protocol`    | `aodv`    | `aodv`, `olsr` or `dsdv` |
| `--nodes`       | `50`      | number of nodes |
| `--speed`       | `0`       | RandomWaypoint speed in m/s (0 = static) |
| `--pause`       | `2`       | RandomWaypoint pause time in s |
| `--run`         | `1`       | RngRun (seed index); RngSeed is fixed to 12345 |
| `--time`        | `200`     | simulated time in s |
| `--flows`       | `10`      | number of UDP flows |
| `--pktSize`     | `128`     | UDP payload size in bytes |
| `--pktRate`     | `2`       | packets/s per flow (CBR) |
| `--range`       | `100`     | radio range in m |
| `--outDir`      | `results` | output directory (must exist) |
| `--posInterval` | `1`       | position log period in s (mobile runs) |
| `--traffic`     | `cbr`     | `cbr`, or `burst` (Extension C) |
| `--burstRate`, `--burstOn`, `--burstPeriod` | `10`, `3`, `30` | burst: packets/s, duration (s), period (s) |
| `--energy`      | `none`    | `phy` = radio energy from the PHY state trace (Extension B); `model` = ns-3 `WifiRadioEnergyModel` (validation only, see below) |
| `--initialEnergy` | `10000` | J per node, `--energy=model` only |

The area (500 m x 500 m) is fixed in the code, so density changes only with the number of nodes.
`--traffic` and `--energy` do not change the random streams: the data logs of the extension runs
are identical to the core matrix where the traffic is the same.

### Output files

Every file name starts with the tag `<protocol>_n<nodes>_s<speed>_r<run>`, e.g. `aodv_n50_s0_r1`.

| File             | Columns |
|------------------|---------|
| `_tx.csv`        | `flow, seq, t_tx, bytes` -- one line per data packet offered by a source |
| `_rx.csv`        | `flow, seq, t_tx, t_rx, delay_ms, bytes` -- one line per data packet received |
| `_hops.csv`      | `flow, seq, t_tx, t_rx, ttl, hops` -- one line per data packet delivered (IP layer of the sink) |
| `_ctrl.csv`      | `t, node, port, bytes` -- one line per routing control packet transmitted by any node |
| `_pos.csv`       | `t, node, x, y` -- positions at t = 0 (static) or every second (mobile) |
| `_flows.csv`     | `flow, src, dst, start` -- source/sink pairs and start times of this run |
| `_energy.csv`    | `t, node, energy_J` -- cumulative radio energy per node every 10 s (`--energy` only) |
| `_flowmon.xml`   | raw FlowMonitor output |
| `_flowmon.csv`   | FlowMonitor per-flow stats (data flows only) |
| `_summary.csv`   | `protocol, nodes, speed, run, sim_time, flows, app_tx, app_rx, src_drops, ctrl_pkts, ctrl_bytes, wall_s, traffic, energy_mode, energy_J` |

## Scenario (guideline defaults)

* Area 500 m x 500 m, radio range 100 m (`RangePropagationLossModel`).
* 802.11g ad-hoc, fixed 6 Mbps (`ConstantRateWifiManager`, `ErpOfdmRate6Mbps`).
* 10 CBR/UDP flows of 128 B at 2 packets/s between random source/sink pairs (fixed per seed).
  Sources start at a random time in [1, 2] s and stop at 199 s.
* Offered load: 20 packets/s in total, 20.48 kbps at the UDP payload level.
* Mobility: static, or RandomWaypoint with pause 2 s.
* 200 s simulated, first 20 s discarded (warm-up).
* Density as neighbours per node `k = n*pi*r^2/A`: 25 nodes ~ 3, 50 ~ 6, 100 ~ 13.
* Matrix (one factor at a time): {25, 50, 100} nodes at 0 m/s and {1, 10} m/s at 50 nodes,
  RngRun 1-5.

## Measurement rules

* **One clock.** Every timestamp is ns-3 simulated time. The send time travels in the packet
  (`SeqTsSizeHeader`), so the delay is `t_rx - t_tx` on the same clock.
* **Same conditions for every protocol.** All random variables (Wi-Fi, positions, mobility, flow
  pairs, start times) use fixed RNG streams. At equal `--run`, AODV, OLSR and DSDV see the same
  topology and the same traffic; `run_matrix.sh` checks the flow tables after every batch.
* **Constant offered load.** A custom sender (`CbrSend`) generates exactly `pktRate` packets/s per
  flow, whatever the routing state. If the source has no route, the packet is lost and counted in
  `src_drops`. `OnOffApplication` is not used, because it stops generating while no route exists,
  which would make the offered load depend on the protocol.
* **Warm-up 20 s.** Data packets *sent* before the warm-up are ignored, both in `tx` and in `rx`.
  Control packets transmitted before the warm-up are ignored. A 40 s warm-up changes the PDR by at
  most 1.9 pp (`warmup_sensitivity.csv`); only DSDV's mean delay depends on it (slow convergence,
  reported as a result).
* **Control overhead.** Counted at the IPv4 `Tx` trace of every node by UDP destination port
  (AODV 654, OLSR 698, DSDV 269). This includes originated and forwarded transmissions.

## KPI definitions

* **PDR (%)** = data packets received / data packets offered by the sources (after the warm-up).
  Packets dropped at the source for lack of a route count as lost.
* **PDR over connected packets (%)** = the same, only over the packets sent while source and sink
  were connected in the unit-disk graph (distance <= 100 m, BFS on the position log). Separates
  losses caused by partitions from losses caused by the protocol.
* **End-to-end delay (ms)** = receive time - send time from the packet header. Mean, p50 and p95;
  p99 only when a run has at least 1000 samples.
* **Jitter (ms)** = mean |d_i - d_(i-1)| over consecutive received packets of a flow, then averaged
  over flows.
* **Normalized routing load (NRL)** = routing control packets transmitted by all nodes / data
  packets delivered. Also in bytes (`nrl_bytes`) and as control bit rate (`ctrl_kbps`).
* **Average hop count** = `DefaultTtl + 1 - TTL` of every data packet at its sink
  (`Ipv4L3Protocol/LocalDeliver`), after the warm-up. FlowMonitor's `avgHops` is not used: it
  ignores the warm-up and counts forwards of packets that were lost later.
* **Throughput per flow (kbit/s)** = UDP payload bytes received per flow / 180 s.
* **Energy (Extension B)** = radio energy E = V x sum(I_state x duration) per node (ns-3
  `WifiRadioEnergyModel` default currents, 3 V); reported per delivered packet, total and above
  the idle level.

**Statistics:** every KPI is computed per run, then mean +/- t_{0.975,4} s / sqrt(5) over the 5
seeds (t = 2.776). Percentiles are per-run values averaged over the seeds.

## Known limitations

* **Partitions.** With 100 m range, the 25- and 50-node networks are often partitioned (25 nodes:
  10-60 % of the flows have a path). Such seeds are reported, not discarded; see "PDR over
  connected packets".
* **Energy module.** `--energy=model` (ns-3 `WifiRadioEnergyModel`) grows in memory during the run
  (cancelled "switch to off" events stay in the scheduler); 22 parallel runs exhausted the WSL
  memory. `--energy=phy` computes the same energy (validated: identical on 6 runs) with constant
  memory and is used for Extension B.
* **ARP dead entries (ns-3 default `ArpCache::DeadTimeout` = 100 s).** AODV's losses in connected
  static networks (e.g. 50 nodes, seed 5: no packet to node 10 until 105.6 s) come from ARP
  requests that collide repeatedly, after which ARP drops every packet to that neighbour for 100 s.
  Diagnosed with a debug build and `NS_LOG` (`diag/`, `NOTES.md`); with a 1 s dead timeout AODV
  reaches 99.4-99.8 % over connected packets. The results keep the ns-3 defaults.
* **Mixed runs.** The analysis scripts use *every* run in the results directory. Use a new
  directory for a different experiment.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `permission denied: ./reproduce_all.sh` | `chmod +x *.sh` |
| `scratch/manet-compare.cc is not the repository file` | another copy is linked in `<ns-3>/scratch/`: remove it, the script creates the link again |
| A batch was interrupted | run the same command again; finished runs are skipped |
| WSL becomes unresponsive during a batch | lower the parallelism, e.g. `JOBS=8 ./reproduce_all.sh`; never batch with `--energy=model` |
| `cannot write to ... (does the directory exist?)` | create `--outDir` first; the scripts do this automatically |
| `/bin/bash^M: bad interpreter` | Windows line endings: `sed -i 's/\r$//' *.sh` |
| `*:Zone.Identifier` files appear | they come from copying files from Windows into WSL; delete them and do not commit them |

## Contributions

* **Lupu Gabriel-Irinel** -- simulation (C++). Scenario program `ns3/manet-compare.cc`:
  topology, Wi-Fi PHY/MAC, mobility, protocol selection, custom CBR sender, fixed RNG streams,
  command-line parameters, hop count from TTL, position log, bursty traffic generator
  (Extension C), radio-energy accounting (Extension B) including the diagnosis of the
  `WifiRadioEnergyModel` memory growth and the validated `--energy=phy` replacement; sanity and
  regression tests.
* **Filimon Alexandra-Elena** -- instrumentation and batch. Per-packet CSV traces,
  control-packet counting, CSV log format, `run_midterm.sh`, parallel resumable `run_matrix.sh`
  with the flow-table check, `reproduce_all.sh`, raw-log archive, measured run times, README.
* **Ermilios Ilias-Alexandros** -- analysis and report. `analyze_midterm.py`,
  `analyze_matrix.py` (KPIs, 95 % CIs, partition classification, warm-up sensitivity, figures,
  LaTeX tables), `analyze_energy.py`, `analyze_burst.py`, interpretation of the results.
* **All** -- report, slides, roadmap, decision log in `NOTES.md`.

The commit history (`git log`) and the decision log in `NOTES.md` document who did what.
