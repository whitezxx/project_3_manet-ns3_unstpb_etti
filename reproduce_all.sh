#!/usr/bin/env bash
# reproduce_all.sh -- one command for every result of the final report.
#
#   NS3_DIR=~/project_dc/ns-3-dev ./reproduce_all.sh
#
# 1. core matrix: 3 protocols x 5 points x 5 seeds = 75 runs      -> results/matrix
# 2. Extension B (energy, --energy=phy): the same 75 runs         -> results/ext_energy
# 3. Extension C (bursty traffic, --traffic=burst): 75 runs        -> results/ext_burst
# 4. diagnostic: core matrix with ArpCache::DeadTimeout = 1 s       -> results/diag_arp_dt1
#    (explains AODV's static losses; NOT part of the main results)
# 5. analysis: KPIs, 95 % CIs, figures and LaTeX tables           -> plots/{matrix,energy,burst,diag}
#
# Every step is resumable: finished runs are skipped (see run_matrix.sh), so the script can be
# run again after an interruption. About 8 minutes on 12 cores; RAM < 2 GB.
#
# Environment variables:
#   NS3_DIR   ns-3 directory            [~/project_dc/ns-3-dev]
#   JOBS      parallel simulations      [cores - 2]
#   SKIP_EXT  1 = core matrix only      [0]
#   FROM_LOGS 1 = no simulation, only the analysis of the logs in results/
#             (e.g. after unpacking raw_logs/*.tar.xz)    [0]
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
export NS3_DIR="${NS3_DIR:-$HOME/project_dc/ns-3-dev}"
SKIP_EXT="${SKIP_EXT:-0}"
FROM_LOGS="${FROM_LOGS:-0}"
cd "$REPO"
start=$(date +%s)

if [ "$FROM_LOGS" != "1" ]; then
  echo "=== 1/5 core matrix"
  OUT="$REPO/results/matrix" ./run_matrix.sh
  if [ "$SKIP_EXT" != "1" ]; then
    echo "=== 2/5 Extension B: energy"
    OUT="$REPO/results/ext_energy" EXTRA="--energy=phy" ./run_matrix.sh
    echo "=== 3/5 Extension C: bursty traffic"
    OUT="$REPO/results/ext_burst" EXTRA="--traffic=burst" ./run_matrix.sh
    echo "=== 4/5 diagnostic: ARP dead timeout 1 s"
    OUT="$REPO/results/diag_arp_dt1" EXTRA="--ns3::ArpCache::DeadTimeout=1s" ./run_matrix.sh
  fi
fi

echo "=== 5/5 analysis"
python3 scripts/analyze_matrix.py results/matrix plots/matrix
(cd scripts && python3 plot_topology.py ../results/matrix ../plots/matrix)
if [ "$SKIP_EXT" != "1" ]; then
  python3 scripts/analyze_energy.py results/ext_energy plots/energy
  python3 scripts/analyze_burst.py results/ext_burst results/matrix plots/burst
  (cd scripts && python3 compare_arp_diag.py ../results/matrix ../results/diag_arp_dt1 ../plots/diag)
fi

echo "=== done in $(( $(date +%s) - start )) s"
echo "figures and tables: plots/matrix, plots/energy, plots/burst, plots/diag"
