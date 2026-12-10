#!/usr/bin/env bash
# investigate_aodv_arp.sh -- reproduce the diagnosis of the AODV outage (50 nodes, static, seed 5).
#
#   NS3_DIR=~/project_dc/ns-3-dev ./diag/investigate_aodv_arp.sh
#
# 1. builds a separate ns-3.48 DEBUG tree (git worktree ~/project_dc/ns-3-debug; logging is compiled
#    out of the optimized build used for the results), only the modules we need (~3 min, 12 jobs);
# 2. checks that the debug binary reproduces the core-matrix run bit by bit;
# 3. runs it three times with NS_LOG: AODV (to 110 s), ARP (to 110 s), Wi-Fi PHY (to 6 s);
#    the raw logs (~30 MB + 3 MB + 60 MB) stay in /tmp/aodvdbg, the excerpts go to
#    diag/aodv_n50_s0_r5_evidence.log;
# 4. causal test with the optimized binary: the same run with ArpCache::DeadTimeout = 1 s;
# 5. the whole core matrix with DeadTimeout = 1 s (diagnostic batch, NOT part of the results)
#    -> results/diag_arp_dt1, compared by scripts/compare_arp_diag.py -> plots/diag/.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
NS3_DIR="${NS3_DIR:-$HOME/project_dc/ns-3-dev}"
DBG="${DBG:-$HOME/project_dc/ns-3-debug}"
D=/tmp/aodvdbg
RUN="--protocol=aodv --nodes=50 --speed=0 --run=5"

# 1. debug build
if [ ! -d "$DBG" ]; then
  git -C "$NS3_DIR" worktree add --detach "$DBG" ns-3.48
fi
cd "$DBG"
[ -e scratch/manet-compare.cc ] || ln -s "$REPO/ns3/manet-compare.cc" scratch/manet-compare.cc
./ns3 configure --build-profile=debug --disable-examples --disable-tests --disable-python \
  --enable-modules="aodv;olsr;dsdv;wifi;mobility;internet;applications;flow-monitor;energy;network;core"
./ns3 build -j 12 manet-compare
BIN="$DBG/build/scratch/ns3.48-manet-compare-debug"

# 2. same results as the core matrix
rm -rf "$D"; mkdir -p "$D/plain" "$D/log" "$D/arp" "$D/phy"
"$BIN" $RUN --outDir="$D/plain" > /dev/null
for f in tx rx ctrl hops; do
  cmp -s "$D/plain/aodv_n50_s0_r5_$f.csv" "$REPO/results/matrix/aodv_n50_s0_r5_$f.csv" \
    && echo "[diag] $f identical to the core matrix" || { echo "[diag] $f DIFFERENT"; exit 1; }
done

# 3. logged runs
NS_LOG="AodvRoutingProtocol=level_logic|prefix_time|prefix_node:AodvRequestQueue=level_logic|prefix_time|prefix_node" \
  "$BIN" $RUN --time=110 --outDir="$D/log" 2> "$D/aodv.log" > /dev/null
NS_LOG="ArpL3Protocol=level_logic|prefix_time|prefix_node" \
  "$BIN" $RUN --time=110 --outDir="$D/arp" 2> "$D/arp.log" > /dev/null
NS_LOG="PhyEntity=level_debug|prefix_time|prefix_node:WifiPhy=level_debug|prefix_time|prefix_node:InterferenceHelper=level_debug|prefix_time|prefix_node" \
  "$BIN" $RUN --time=6 --outDir="$D/phy" 2> "$D/phy.log" > /dev/null
echo "[diag] logs in $D: $(du -sh $D | cut -f1)"
echo "[diag] dead-entry ARP drops at node 22 for node 10: $(grep -c 'node=22, dead entry for 10.0.0.11 valid -- drop' $D/arp.log)"

# 4. causal test (optimized build)
OPT="$(ls -t "$NS3_DIR"/build/scratch/ns3.*-manet-compare-optimized | head -n 1)"
mkdir -p "$D/dt1"
"$OPT" $RUN --outDir="$D/dt1" --ns3::ArpCache::DeadTimeout=1s

# 5. diagnostic batch + comparison
cd "$REPO"
OUT="$REPO/results/diag_arp_dt1" EXTRA="--ns3::ArpCache::DeadTimeout=1s" ./run_matrix.sh
(cd scripts && python3 compare_arp_diag.py ../results/matrix ../results/diag_arp_dt1 ../plots/diag)
