# NOTES -- decisions, sanity checks, measured times

Working log of the project. Every decision that affects the results is recorded here with its
reason. Raw logs are not versioned (`results/` is in `.gitignore`); every number below can be
regenerated with the scripts.

## Environment

| Item           | Value                                     |
|----------------|-------------------------------------------|
| ns-3           | 3.48, `--build-profile=optimized`         |
| OS             | Ubuntu 26.04 on WSL2                      |
| Python         | 3.14.4                                    |
| Libraries      | pandas 2.3.3, numpy 2.3.5, matplotlib 3.10.7+dfsg1| 
| Batch machine  | AMD Ryzen AI 9 HX 370 (12 cores), 32 GB RAM |

## Decisions

| Date       | Who                       | Decision | Why |
|------------|---------------------------|----------|-----|
| 2026-11-05 | Lupu Gabriel-Irinel       | Custom CBR sender (`CbrSend`) instead of `OnOffApplication` | With OnOff, OLSR offered 3431 packets vs 3954 for AODV/DSDV: OnOff stops generating packets while the source has no route, so the offered load depended on the protocol. CbrSend offers exactly 2 packets/s per flow for every protocol; packets without a route at the source are counted in `src_drops`. |
| 2026-11-05 | Lupu Gabriel-Irinel       | Fixed RNG streams (`AssignStreams`, `SetStream`) | Same positions, Wi-Fi randomness and source/sink pairs for all protocols at the same `--run`. Streams: Wi-Fi 100000, positions 200000, mobility 300000, flow pairs 400000, start times 400001. Verified: `diff` of `_flows.csv` is empty. |
| 2026-11-05 | Lupu Gabriel-Irinel       | Send time carried in the packet (`SeqTsSizeHeader`) | Delay is measured on one clock (simulated time) at the application layer, per packet, with sequence numbers for jitter and loss analysis. |
| 2026-11-05 | Lupu Gabriel-Irinel       | `RangePropagationLossModel`, MaxRange = 100 m | Exact 100 m range as in the guideline defaults: two nodes are neighbours if and only if they are within 100 m, so connectivity can be checked from the positions alone. |
| 2026-11-05 | Filimon Alexandra-Elena   | Control packets counted at IPv4 `Tx` of every node, by UDP port (654/698/269) | The same method for all three protocols, independent of their internal traces. Counts originated and forwarded transmissions, i.e. the real load on the channel. |
| 2026-11-06 | Ermilios Ilias-Alexandros | Warm-up filter by *send* time | A packet sent before the warm-up is excluded from both `tx` and `rx`, even if it arrives later; otherwise PDR could exceed the share of packets offered after the warm-up. |
| 2026-11-06 | Ermilios Ilias-Alexandros | Warm-up 20 s (guideline: 10-20 % of the run = 20-40 s) | To be confirmed: DSDV still loses packets until ~60 s. Compare `--warmup 20` and `--warmup 40` on 5 seeds and decide. |
| 2026-11-06 | all                       | Hop count from IP TTL at reception (planned) instead of FlowMonitor `avgHops` | FlowMonitor ignores the warm-up and `timesForwarded` also counts forwards of packets that were lost later. |
| 2026-12-10 | Lupu Gabriel-Irinel       | Hop count implemented: `Ipv4L3Protocol/LocalDeliver` trace on every node, data ports only, `hops = DefaultTtl + 1 - TTL` (DefaultTtl = 64, read from the attribute) -> `_hops.csv` (flow, seq, t_tx, t_rx, ttl, hops) | Every forwarder decrements the TTL by one, so the TTL at the destination gives the path length of each delivered packet. `t_tx` comes from `SeqTsSizeHeader`, so the same warm-up filter as for `_rx.csv` applies. |
| 2026-12-10 | Lupu Gabriel-Irinel       | Position log `_pos.csv` (t, node, x, y): once at t = 0 for static runs, every 1 s (`--posInterval`) for mobile runs | Needed to classify flows as reachable or partitioned (BFS on the 100 m unit-disk graph), so that partitioned seeds are reported and not discarded. |
| 2026-12-10 | Ermilios Ilias-Alexandros | **Warm-up stays at 20 s** for all results; 40 s is reported as a sensitivity check (`warmup_sensitivity.csv`) | Measured on the 75 runs: 20 s -> 40 s changes the mean PDR by at most 1.9 pp (DSDV, 50 nodes, 1 m/s) and AODV/OLSR by at most 0.7 pp; p95 delay and NRL change by < 7 % except AODV at 10 m/s (p95 219 -> 188 ms, inside its CI). Only the DSDV *mean* delay and jitter depend on it (50 nodes static: 31.1 -> 14.4 ms), because DSDV buffers packets while its routes settle (`fig_pdr_time_n50_s0`: DSDV reaches its final PDR only at ~80 s). A longer warm-up would hide this slow convergence, which is a property of DSDV, not a measurement error; the guideline default (first 20 s of 200 s) is kept, the same for every protocol. |
| 2026-12-10 | Ermilios Ilias-Alexandros | Partition classification: for every offered packet, BFS on the unit-disk graph (distance <= 100 m) at the last position snapshot before its send time. New KPIs `conn_share` (% of offered packets with a path) and `pdr_conn` (PDR over those packets only) | `RangePropagationLossModel` makes connectivity a pure function of positions. Separates losses caused by the topology (no path exists) from losses caused by the routing protocol. No seed is discarded: the plain PDR is still reported. For mobile runs the 1 s snapshot is an approximation. |
| 2026-12-10 | Ermilios Ilias-Alexandros | Statistics: KPI computed per run, then mean +/- t_{0.975,n-1} s / sqrt(n) over the 5 seeds; delay p50/p95 are per-run percentiles averaged over seeds; p99 only from runs with >= 1000 delivered packets; delay and jitter plotted on a log axis | The seed is the independent replication, not the packet. Delay spans 1 ms to 2.5 s between points. |
| 2026-12-10 | Ermilios Ilias-Alexandros | Data bytes delivered taken from `_tx.csv` (128 B), not from the `bytes` column of `_rx.csv` | Found while writing the report: `PacketSink`'s `RxWithSeqTsSize` trace passes the packet after removing the 20 B `SeqTsSizeHeader`, so `_rx.csv` logs 108 B. `thr_flow` and `nrl_bytes` were 16 % too low / too high; PDR, delay, jitter, NRL in packets and `ctrl_kbps` were not affected. |
| 2026-12-10 | Filimon Alexandra-Elena   | `run_matrix.sh`: builds once, then calls the binary directly with `xargs -P` (default: cores - 2 = 22 parallel runs); a run counts as finished only when `<tag>.done` exists (written after exit code 0), unfinished runs are deleted and repeated; slowest points first | `./ns3 run` in parallel would re-check the build on every call. The `.done` marker makes the batch resumable after a crash or a closed WSL session without mixing partial logs into the analysis. After the batch, the script checks that the `_flows.csv` of the three protocols are identical at every point and seed. |

## Sanity checks (seed 1)

| Test | Expected | Result |
|------|----------|--------|
| 2 nodes, 1 flow, range 1000 m, 30 s | PDR 100 %, delay ~2 ms | tx=56 rx=56, PDR 100 % |
| Control ports | only the port of the selected protocol | aodv: 654, olsr: 698, dsdv: 269 |
| Same flows for all protocols | `diff` of `_flows.csv` empty | identical |
| rx <= tx per flow | always | yes |
| Offered load after warm-up | 10 flows x 2 pkt/s x 179 s (20 s to 199 s) = 3580 | 3580 for all three protocols |
| Hop count, 2 nodes in range (30 s) | every packet 1 hop (TTL 64) | 56/56 packets with hops = 1 |
| Hop log complete | one `_hops.csv` line per received packet | 50 nodes, seed 1: 3553 / 3430 / 3303 lines = `app_rx` (AODV / OLSR / DSDV) |
| Regression after adding hop and position logs | `_tx`, `_rx`, `_ctrl`, `_flows` unchanged | `cmp`: identical to the midterm logs for all three protocols |

## Midterm baseline (50 nodes, static, seed 1, warm-up 20 s)

Offered load 20 packets/s (20.48 kbps), 200 s simulated, 180 s measured.

| Protocol | Sent | Received | PDR % | p50 ms | p95 ms | Jitter ms | NRL  |
|----------|-----:|---------:|------:|-------:|-------:|----------:|-----:|
| AODV     | 3580 |     3217 |  89.9 |   1.92 |   2.32 |      0.51 | 4.14 |
| OLSR     | 3580 |     3222 |  90.0 |   1.92 |   2.32 |      0.10 | 2.30 |
| DSDV     | 3580 |     3148 |  87.9 |   1.92 |   3.12 |      8.46 | 6.34 |

Whole-run totals from `*_summary.csv` (0-200 s, **no warm-up cut**, so they differ from the table
above; `ctrl_bytes` = IP packet size, IP + UDP headers included):

| Protocol | app_tx | app_rx | PDR % (whole run) | src_drops | ctrl_pkts | ctrl_bytes | ctrl pkt/s | ctrl kbps | B / ctrl pkt | NRL (whole run) | wall_s |
|----------|-------:|-------:|------:|----------:|----------:|-----------:|------:|-----:|------:|-----:|-----:|
| AODV     | 3954 | 3553 | 89.9 | 0   | 15113 |   740712 |  75.6 | 29.6 |  49.0 | 4.25 | 3.72 |
| OLSR     | 3954 | 3430 | 86.7 | 524 |  8080 |  1172060 |  40.4 | 46.9 | 145.1 | 2.36 | 4.30 |
| DSDV     | 3954 | 3303 | 83.5 | 0   | 22284 |  1536312 | 111.4 | 61.5 |  68.9 | 6.75 | 4.16 |

Derived columns: ctrl pkt/s = ctrl_pkts / 200 s; ctrl kbps = ctrl_bytes x 8 / 200 s;
B / ctrl pkt = ctrl_bytes / ctrl_pkts; NRL = ctrl_pkts / app_rx.

* Offered over the whole run: 3954 packets = 10 flows x ~395 (start in [1, 2] s, stop at 199 s).
* **Control traffic is larger than the data traffic.** All three protocols send more control bytes
  than the data offered at the same (IP) level: 20 pkt/s x 156 B (128 B + 28 B IP/UDP) = 24.96 kbps.
  AODV 1.2x, OLSR 1.9x, DSDV 2.5x. (Control counts every transmission, forwarded ones included;
  data is counted once, at the source.)
* **Fewest packets is not the same as fewest bytes.** OLSR sends the fewest control packets but the
  largest ones (145 B: HELLO with neighbour lists + TC). AODV packets are small (49 B), so AODV has
  the lowest control byte rate. -> Report the NRL in bytes as well as in packets.
* **Only OLSR has source drops (524).** AODV and DSDV report 0, probably because their ns-3
  implementations queue packets at the source while no route exists, whereas OLSR rejects them.
  Flow 2 (unreachable destination) alone accounts for ~395 packets, so ~130 OLSR drops would
  come from convergence. *Hypothesis -- to verify from `_tx.csv` / `_rx.csv` per flow.*
* `wall_s` (3.7-4.3 s) is the simulation alone; the 5-6 s below includes the `./ns3 run` launcher.

Observations:

* Flow 2 (node 23 -> node 1) delivers 0 packets for all three protocols: node 1 is unreachable
  (partition). Without flow 2: AODV 99.9 %, OLSR 96.4 % (whole run), DSDV 92.8 %.
* Losses over time (whole run, without flow 2): OLSR loses only in 0-20 s (convergence);
  DSDV loses 181 in 0-20 s, 57 in 20-40 s, 10 in 40-60 s -> converges more slowly than the warm-up.
* Control traffic: DSDV has peaks every ~15 s (periodic full table dumps); OLSR is flat
  (~50 packets/s: HELLO + TC); AODV ~50-100 packets/s (HELLO every second from each node + RREQ).
* With one seed, the AODV/OLSR difference in PDR (0.1 pp) is not significant.

## Core matrix results (5 seeds, warm-up 20 s, mean +/- 95 % CI)

Produced by `scripts/analyze_matrix.py results/matrix plots/matrix` (full table: `kpis_summary.csv`).

| Point | Protocol | PDR % | PDR conn % | Delay mean ms | p95 ms | NRL | Hops |
|-------|----------|------:|-----------:|--------------:|-------:|----:|-----:|
| 25 n, 0 m/s | AODV | 36.0 +/- 28.6 | 100.0 | 1.15 | 1.52 | 8.92 | 2.67 |
|             | OLSR | 36.0 +/- 28.6 | 100.0 | 1.04 | 1.52 | 3.35 | 2.67 |
|             | DSDV | 35.1 +/- 27.4 | 98.3 | 16.02 | 1.68 | 2.65 | 2.78 |
| 50 n, 0 m/s | AODV | 76.1 +/- 16.8 | 95.6 | 1.83 | 2.90 | 5.85 | 3.83 |
|             | OLSR | 80.0 +/- 19.6 | 100.0 | 1.49 | 2.40 | 2.58 | 3.78 |
|             | DSDV | 76.3 +/- 20.1 | 95.1 | 31.11 | 3.43 | 7.13 | 4.21 |
| 100 n, 0 m/s | AODV | 94.7 +/- 5.4 | 94.7 | 3.28 | 4.36 | 15.13 | 3.87 |
|             | OLSR | 100.0 +/- 0.0 | 100.0 | 1.96 | 3.71 | 4.38 | 3.68 |
|             | DSDV | 99.4 +/- 0.3 | 99.4 | 12.05 | 9.41 | 30.25 | 4.27 |
| 50 n, 1 m/s | AODV | 87.1 +/- 6.0 | 93.4 | 16.19 | 7.16 | 8.75 | 3.03 |
|             | OLSR | 81.7 +/- 9.6 | 87.6 | 3.60 | 5.88 | 2.54 | 2.65 |
|             | DSDV | 76.0 +/- 11.1 | 81.3 | 44.11 | 6.46 | 9.86 | 2.82 |
| 50 n, 10 m/s | AODV | 59.3 +/- 5.4 | 61.5 | 80.94 | 218.90 | 26.32 | 3.08 |
|             | OLSR | 22.7 +/- 5.7 | 24.0 | 12.72 | 18.23 | 9.97 | 1.88 |
|             | DSDV | 21.8 +/- 5.8 | 23.1 | 15.73 | 22.39 | 34.72 | 1.72 |

Observations (to be explained in the report):

* **Static: the topology decides the PDR, not the protocol.** At 25 and 50 nodes the huge CIs come
  from partitions (25 nodes: only 10-60 % of the flows have a path, depending on the seed). Over
  connected packets, every protocol delivers 95-100 %. OLSR is the only one at 100 % at every
  density.
* **Density raises the control load.** NRL grows with n for all protocols; DSDV is the worst at
  100 nodes (NRL 30, 314 kbit/s of control traffic = 15x the data), OLSR the best (4.4).
* **Mobility separates the protocols.** At 10 m/s a path exists for ~95 % of the packets, but
  OLSR and DSDV deliver only ~23 %, mostly over short routes (mean 1.7-1.9 hops vs 3.1 for AODV):
  their tables are refreshed by periodic messages (ns-3.48 defaults: OLSR HELLO 2 s, TC 5 s,
  neighbour hold 6 s; DSDV full update 15 s) and the next hop is often already out of range.
  AODV reacts to link breaks: `aodv-routing-protocol.cc` connects to the Wi-Fi MAC `DroppedMpdu`
  trace, so a failed unicast (retries exhausted) -> link break -> RERR -> new RREQ.
  AODV delivers 59 %, at the price of NRL 26 and a p95 delay of 219 ms (packets buffered
  during route discovery).
* **DSDV mean delay >> p95** (50 nodes static: 31 ms vs 3.4 ms): a few packets wait in the DSDV
  queue for a route for seconds; the mean is dominated by them, the p95 is not.
* **DSDV takes longer routes** in static networks (max 10-13 hops vs 6-8): stale routes from
  the periodic updates.
* **AODV outages in connected static networks: ARP dead entries (confirmed, see below).** 50 nodes
  seed 5: flows 2 and 5 (both to node 10) deliver nothing until 105.6 s; the AODV routes are valid
  the whole time. Cause: ARP, not AODV -- section "AODV outage: diagnosis".

## AODV outage: diagnosis (2026-12-10, Lupu and Ermilios)

Reproduce: `diag/investigate_aodv_arp.sh`; log excerpts: `diag/aodv_n50_s0_r5_evidence.log`.

**Method.** Logging is compiled out of the optimized ns-3 build, so a separate debug tree was built
(`git worktree` of ns-3.48 in `~/project_dc/ns-3-debug`, only the needed modules, 187 s). The
debug binary reproduces the core-matrix run bit by bit (`cmp` of `_tx/_rx/_ctrl/_hops`). The run
was repeated with `NS_LOG` for AODV (30 MB), ARP and the Wi-Fi PHY.

**Findings (50 nodes, static, seed 5).**

1. AODV works: node 9 (flow 2) has a route to 10.0.0.11 from 2.14 s; the packets are forwarded
   9 -> 16 -> 22 and 23 -> 1 -> 22 (flow 5), and node 22 has a valid route to node 10 (its
   neighbour at 91.7 m, refreshed by node 10's HELLOs every second). No RERR is ever sent.
2. At 1.389379 s one RREQ for node 10 reaches nodes 22 and 25 at the same instant (62 ns apart,
   both neighbours of node 10, 44.9 m from each other). Both answer with a gratuitous RREP and
   both need ARP at that same instant (node 22 for 10.0.0.11, node 25 for 10.0.0.21).
3. The first ARP request of node 22 is lost in the burst of ARP/RREP traffic of that moment. The
   ARP retries are **not jittered**: one wait-reply timer per ARP cache fires exactly 1 s after the
   first lookup (`ArpCache::HandleWaitReplyTimeout`, `WaitReplyTimeout` = 1 s), so the retries of
   nodes 22 and 25 start at x.389379098 and x.389379036 s, 62 ns apart, at 2.39, 3.39 and 4.39 s.
   The medium is idle, so both transmit at once (DCF: no back-off after an idle DIFS) and node 10
   receives two signals of equal power 147 ns apart (= 62 ns + (91.7 - 66.2) m / c): SNR 0 dB,
   both dropped ("PHY preamble detection failed"). Broadcast frames are neither acknowledged nor
   retransmitted by the MAC.
4. After `MaxRetries` = 3 the entry is marked **dead** at 5.39 s, and ARP silently drops every
   packet to 10.0.0.11 for `DeadTimeout` = **100 s** (402 drops at node 22). At 105.43 s the entry
   expires, a new request is answered in 1 ms and both flows recover (first packet 105.64 s).
5. Nobody notices: the drop happens in ARP, before the MAC, so AODV gets no `DroppedMpdu` and sends
   no RERR; node 10's HELLOs are broadcasts (no ARP) and keep node 22's route alive; FlowMonitor
   only watches IPv4 drops, hence "no drop, no TTL expiry".
6. Side finding: the first ARP request is jittered by `MilliSeconds(UniformRandomVariable[0, 10])`;
   `MilliSeconds` takes an integer, so the jitter has only 10 values (0-9 ms, measured on 93
   requests) and two nodes triggered by the same broadcast pick the same value with p = 1/10.

**Causal test.** Same run, optimized build, `--ns3::ArpCache::DeadTimeout=1s` (no RNG involved):
PDR after warm-up 90.45 % -> 100.00 %, flows 2 and 5 deliver from 20.1 s.

**Whole matrix with DeadTimeout = 1 s** (diagnostic batch `results/diag_arp_dt1`, 75 runs, 123 s;
`scripts/compare_arp_diag.py`; **not** used for the results, which keep the ns-3 defaults):

| Point | PDR conn % AODV default -> 1 s | OLSR | DSDV |
|-------|-------------------------------:|-----:|-----:|
| 25 n, 0 m/s  | 99.99 -> 99.99 | 100.00 -> 100.00 | 98.34 -> 98.34 |
| 50 n, 0 m/s  | 95.55 -> **99.80** | 100.00 -> 100.00 | 95.10 -> 95.10 |
| 100 n, 0 m/s | 94.68 -> **99.39** | 99.98 -> 99.98 | 99.42 -> 99.42 |
| 50 n, 1 m/s  | 93.41 -> 97.01 | 87.60 -> 87.77 | 81.28 -> 80.49 |
| 50 n, 10 m/s | 61.52 -> 65.41 | 24.03 -> 25.15 | 23.05 -> 23.78 |

* Practically all of AODV's loss over connected packets in static networks is this ARP effect;
  OLSR and DSDV are not affected when static (DSDV's static losses are its slow convergence).
* AODV is exposed because its RREQ flood makes several neighbours of the destination answer at the
  same instant, which synchronises their ARP lookups; OLSR and DSDV do not create such bursts.
* Under mobility ARP accounts for 3.6-3.9 pp of AODV's loss; the protocol ranking at 10 m/s is
  unchanged (AODV 65 % vs 23-25 %).
* Interpretation for the report: this is an interaction of the ns-3 ARP model (fixed retry timer,
  integer jitter, 100 s dead timeout) with AODV's synchronised replies, not a property of the AODV
  algorithm. With a short dead timeout the same collisions cost about 1 s instead of 100 s.

## Closed questions (2026-12-10, Ermilios)

**Delay floor.** Median delay vs hop count over all static runs after the warm-up (joining
`_rx.csv` and `_hops.csv`): 1 hop 0.336 ms, then exactly +0.396 ms per hop (2: 0.732, 3: 1.128,
4: 1.525, 5: 1.921, 6: 2.317 ms), identical for the three protocols. It matches 802.11g ERP-OFDM
at 6 Mbps with an idle channel: data frame 128 + 8 UDP + 20 IP + 8 LLC + 24 MAC + 4 FCS = 192 B ->
16 + 1536 + 6 bits = 65 OFDM symbols x 4 us = 260 us + 20 us preamble/SIGNAL + 6 us signal
extension = 286 us; first hop = DIFS (10 + 2 x 20 us long slot = 50 us) + 286 us = 336 us; each
further hop adds SIFS 10 + ACK 50 (14 B -> 6 symbols + 20 + 6 us) + DIFS 50 + 286 = 396 us. So
the p50 of 1.92 ms at the midterm baseline is simply the 5-hop path without queueing or backoff;
the protocols differ only in the tail (p95) and in the hop count.

**Source drops.** Only OLSR drops packets at the source (25 220 over the matrix; AODV and DSDV 0).
Per run, OLSR's `src_drops` = packets of the flows that never deliver (partitioned destination)
+ 3 to 190 more (route not yet known / lost). AODV and DSDV accept the packet in their own request
queue while they look for a route and drop it later inside the routing module, so the socket
`Send` never fails. The PDR is not affected (every offered packet is counted), only where the
packet is lost.

**Control packet size** (mean IP bytes, after the warm-up): AODV 48-50 B, DSDV 64-69 B, OLSR 81 B
(25 nodes) to 275 B (100 nodes: HELLO with all neighbours + TC). Fewest packets != fewest bytes.

## Extension B -- radio energy (`--energy=phy`, 75 runs, `scripts/analyze_energy.py`)

Decision (2026-12-10, Lupu): the first batch with the ns-3 energy module (`BasicEnergySource` +
`WifiRadioEnergyModel`) froze WSL: 13.5 GB of the 15 GB of the WSL VM with 22 parallel runs (about
0.6 GB per run on average, growing during the run); `wsl --terminate Ubuntu` was needed. Cause, from `wifi-radio-energy-model.cc` (lines
295-297): at every PHY state change the model cancels and re-schedules its "switch to off" event at
the battery-depletion time (remaining energy / power, ~8000 s for 1e4 J); a cancelled ns-3 event
stays in the scheduler until its time, which is never reached in a 200 s run. Measured: 50 nodes,
60 s: 190 MB with the model vs 56 MB without. Fix: `--energy=phy` computes exactly the same sum,
E = V x sum(I_state x duration), from the `WifiPhyStateHelper` `State` trace with the model's default
currents. Validation (50 nodes, seed 3, 60 s, AODV/OLSR/DSDV x 0 and 10 m/s = 6 runs): per-node
energy identical to `--energy=model` in all 6 significant digits written; 100 nodes, 200 s: 64 MB.
Data logs with `--energy=phy` are identical to the core matrix (`cmp`).

Results (window 20-200 s, mean over 5 seeds):

| Point | Protocol | J / delivered pkt | mJ above idle / pkt | above idle % of total |
|-------|----------|------------------:|--------------------:|----------------------:|
| 25 n, 0 m/s | AODV / OLSR / DSDV | 4.47 / 4.46 / 4.50 | 4.96 / 2.93 / 2.13 | 0.13 / 0.09 / 0.07 |
| 50 n, 0 m/s | AODV / OLSR / DSDV | 2.78 / 2.66 / 2.82 | 4.84 / 5.25 / 6.53 | 0.17 / 0.20 / 0.24 |
| 100 n, 0 m/s | AODV / OLSR / DSDV | 4.37 / 4.14 / 4.17 | 13.5 / 20.5 / 32.5 | 0.31 / 0.50 / 0.78 |
| 50 n, 1 m/s | AODV / OLSR / DSDV | 2.38 / 2.55 / 2.76 | 7.43 / 8.23 / 11.6 | 0.31 / 0.33 / 0.42 |
| 50 n, 10 m/s | AODV / OLSR / DSDV | 3.51 / 9.47 / 9.87 | 18.2 / 31.2 / 42.7 | 0.52 / 0.33 / 0.43 |

* **Idle listening dominates**: every radio draws 0.273 A x 3 V = 0.819 W just by listening; Tx/Rx
  add less than 1 % (power per node 0.820-0.825 W at every point). J per delivered packet is
  therefore ~ (n x 0.819 W x 180 s) / delivered packets: it follows the PDR and the node count,
  not the protocol (e.g. 10 m/s: OLSR/DSDV ~9.5 J vs AODV 3.5 J only because they deliver less).
* **Energy above idle separates the protocols**: it is the cost of the control traffic and of the
  forwarding. DSDV is the most expensive whenever the network is dense or mobile (100 nodes: 32.5 mJ
  per packet vs 13.5 mJ for AODV); AODV is the cheapest except in the sparse 25-node network, where
  its HELLOs (1 s) cost more than the OLSR/DSDV updates for the few packets that are delivered.
* With a real MAC power-save (sleep 0.033 A) the idle share would fall and the protocol
  differences would matter much more -- out of scope (ad-hoc 802.11 in ns-3 has no PSM).

## Extension C -- bursty traffic (`--traffic=burst`, 75 runs, `scripts/analyze_burst.py`)

Each flow sends 10 pkt/s for 3 s every 30 s (30 packets per burst, 100 ms apart), first burst at
the random start time of the flow. The 10 flows start within [1, 2] s, so their bursts overlap:
100 pkt/s on the channel during 3 s, then 27 s of silence (average 10 pkt/s, half the CBR load).
Same points, seeds and warm-up as the core matrix; 1800 packets offered per run after the warm-up.

| Point | Protocol | PDR CBR -> burst (%) | p95 delay CBR -> burst (ms) |
|-------|----------|---------------------:|----------------------------:|
| 50 n, 0 m/s | AODV | 76.1 -> 76.9 | 2.9 -> 504 |
|             | OLSR | 80.0 -> 79.9 | 2.4 -> 2.4 |
|             | DSDV | 76.3 -> 75.5 | 3.4 -> 3.3 |
| 100 n, 0 m/s | AODV | 94.7 -> 88.0 | 4.4 -> 479 |
|             | OLSR | 100.0 -> 99.6 | 3.7 -> 2.8 |
|             | DSDV | 99.4 -> 98.0 | 9.4 -> 9.3 |
| 50 n, 10 m/s | AODV | 59.3 -> 59.1 | 219 -> 1116 |
|             | OLSR | 22.7 -> 20.7 | 18.2 -> 13.9 |
|             | DSDV | 21.8 -> 23.9 | 22.4 -> 7.8 |

* **Bursts hurt the reactive protocol.** AODV's p95 delay grows by two orders of magnitude at
  every point (0.2-1.1 s): the 27 s silence is longer than the AODV `ActiveRouteTimeout` (3 s, ns-3
  default), so the route has expired when the next burst starts and the first packets wait in the
  queue for a new route discovery. `fig_burst_position_n50_s0`: the first packet of a burst waits
  ~410 ms on average, the delay falls packet by packet and reaches the CBR value (~1.5 ms) after
  ~20 packets (2 s); PDR dips to 91 % around the 4th packet. At 100 nodes the RREQ floods of the 10
  flows coincide and PDR drops from 94.7 % to 88.0 %.
* **Proactive protocols do not care**: OLSR keeps its routes during the silence, its PDR and p95
  are unchanged (OLSR: 1.5 ms after the 3rd packet). DSDV: the first ~6 packets of a burst wait
  100-300 ms, afterwards ~1.7 ms; its p95 is unchanged because these are 20 % of the packets of
  a few flows only. Cause not verified (hypothesis: buffered packets of routes that were
  invalidated during the silence, DSDV `SettlingTime` 5 s).
* NRL rises for every protocol only because fewer data packets are delivered for the same
  periodic control traffic (control kbit/s is unchanged for OLSR/DSDV, lower for AODV since it
  only sends RREQs when there is traffic).

## Measured run times (WSL2, ns-3.48 optimized)

Single runs (nothing else running):

| Run | Wall time | RAM |
|-----|-----------|-----|
| 50 nodes static | 5-6 s (`./ns3 run`); 3.7-4.3 s simulation only (`wall_s`) | ~43 MB |
| 50 nodes, 10 m/s (AODV) | ~18-20 s | |
| 100 nodes static (OLSR) | ~33 s | |

Core matrix (`run_matrix.sh`, 75 runs, 22 in parallel on 12 cores / 24 threads): **154 s for the
whole batch**. Mean `wall_s` per run during the batch (inflated by the parallel load, so these are
upper bounds for a single run):

| Point | AODV | OLSR | DSDV |
|-------|-----:|-----:|-----:|
| 25 nodes, 0 m/s | 4 s | 3 s | 3 s |
| 50 nodes, 0 m/s | 16 s | 15 s | 19 s |
| 50 nodes, 1 m/s | 39 s | 26 s | 34 s |
| 50 nodes, 10 m/s | 69 s | 25 s | 31 s |
| 100 nodes, 0 m/s | 86 s | 93 s | 152 s |

The initial roadmap estimated 375 min serial; the matrix fits in under 3 minutes. Raw logs of the
matrix: 73 MB. The wall time of every run is in `_summary.csv` (`wall_s`).

## Open issues

| Issue | Owner | Target |
|-------|-------|--------|
| `analyze_midterm.py`: `dead_flows` assumes 10 flows; read the number from `_summary.csv` | Ermilios | week 8 |

## Progress log

| Week | What was done |
|------|---------------|
| 3-4  | Initial roadmap; ns-3.48 built; reference example `manet-routing-compare` run and analysed (P0). |
| 7    | Scenario program, per-packet logging, control counting, midterm script and analysis (P1, P2); baseline results; updated roadmap. |
