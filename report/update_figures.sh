#!/usr/bin/env bash
# update_figures.sh -- copy the figures and LaTeX tables used by the report from plots/.
# Run after reproduce_all.sh; the report never contains hand-made numbers or plots.
set -euo pipefail
R="$(cd "$(dirname "$0")" && pwd)"
P="$R/../plots"
mkdir -p "$R/figures" "$R/tables"
cp "$P"/matrix/table_density.tex "$P"/matrix/table_speed.tex "$P"/energy/table_energy.tex \
   "$P"/burst/table_burst.tex "$P"/diag/arp_diag.tex "$R/tables/"
for f in matrix/fig_topology matrix/fig_pdr matrix/fig_pdr_conn matrix/fig_delay_p95 \
         matrix/fig_delay_mean matrix/fig_jitter matrix/fig_nrl matrix/fig_nrl_bytes \
         matrix/fig_ctrl_kbps matrix/fig_ctrl_time matrix/fig_pdr_time_n50_s0 \
         matrix/fig_pdr_time_n50_s10 energy/fig_mj_comm_per_pkt energy/fig_j_per_pkt \
         burst/fig_burst_vs_cbr burst/fig_burst_position_n50_s0; do
  cp "$P/$f.pdf" "$R/figures/"
done
echo "figures and tables copied to $R"
