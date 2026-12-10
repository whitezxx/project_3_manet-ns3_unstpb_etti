#!/usr/bin/env bash
# run_matrix.sh -- core experiment matrix of Project 3, in parallel and resumable.
#
#   NS3_DIR=~/project_dc/ns-3-dev ./run_matrix.sh
#
# Matrix (one factor at a time, the 50-node static point is shared):
#   density sweep  {25, 50, 100} nodes at 0 m/s
#   speed sweep    {1, 10} m/s at 50 nodes
#   x 3 protocols (aodv, olsr, dsdv) x 5 seeds (RngRun 1..5)  = 75 runs
#
# Resumable: a run is finished when <tag>.done exists. Unfinished runs (killed batch,
# crash) are deleted and repeated; finished runs are skipped. Delete OUT to start over.
#
# Environment variables (defaults in brackets):
#   NS3_DIR    ns-3 directory                         [~/project_dc/ns-3-dev]
#   OUT        output directory                       [<repo>/results/matrix]
#   JOBS       parallel simulations                   [number of cores - 2]
#   SEEDS      RngRun values                          ["1 2 3 4 5"]
#   PROTOCOLS  protocols                              ["aodv olsr dsdv"]
#   POINTS     "nodes:speed" matrix points            ["25:0 50:0 100:0 50:1 50:10"]
#   EXTRA      extra arguments for every run          [""]   e.g. "--energy=1"
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
NS3_DIR="${NS3_DIR:-$HOME/project_dc/ns-3-dev}"
OUT="${OUT:-$REPO/results/matrix}"
JOBS="${JOBS:-$(( $(nproc) > 2 ? $(nproc) - 2 : 1 ))}"
SEEDS="${SEEDS:-1 2 3 4 5}"
PROTOCOLS="${PROTOCOLS:-aodv olsr dsdv}"
POINTS="${POINTS:-25:0 50:0 100:0 50:1 50:10}"
EXTRA="${EXTRA:-}"

# 1) our program must be the one in scratch/ (symbolic link to the repository file)
if [ ! -e "$NS3_DIR/scratch/manet-compare.cc" ]; then
  ln -s "$REPO/ns3/manet-compare.cc" "$NS3_DIR/scratch/manet-compare.cc"
  echo "[matrix] linked scratch/manet-compare.cc -> $REPO/ns3/manet-compare.cc"
fi
if [ "$(readlink -f "$NS3_DIR/scratch/manet-compare.cc")" != "$(readlink -f "$REPO/ns3/manet-compare.cc")" ]; then
  echo "[matrix] ERROR: $NS3_DIR/scratch/manet-compare.cc is not the repository file" >&2
  exit 1
fi

# 2) build once; the parallel runs call the binary directly (no rebuild, no lock contention)
cd "$NS3_DIR"
./ns3 build manet-compare
BIN="$(ls -t "$NS3_DIR"/build/scratch/ns3.*-manet-compare-* | head -n 1)"
echo "[matrix] binary: $BIN"

mkdir -p "$OUT/logs"

# 3) one simulation: run, keep stdout in logs/, mark as done only if it exits with 0
run_one() {
  local p="$1" n="$2" s="$3" r="$4"
  local tag="${p}_n${n}_s${s}_r${r}"
  if [ -e "$OUT/$tag.done" ]; then
    return 0
  fi
  rm -f "$OUT/${tag}"_*                              # leftovers of an interrupted run
  if "$BIN" --protocol="$p" --nodes="$n" --speed="$s" --run="$r" --outDir="$OUT" $EXTRA \
       > "$OUT/logs/$tag.log" 2>&1; then
    touch "$OUT/$tag.done"
    echo "[matrix] done  $tag  ($(tail -n 1 "$OUT/logs/$tag.log" | grep -o 'wall=.*'))"
  else
    echo "[matrix] FAILED $tag (see $OUT/logs/$tag.log)" >&2
    return 1
  fi
}
export -f run_one
export OUT BIN EXTRA

# 4) job list; the slowest points (100 nodes, 10 m/s) first, so the batch ends evenly
jobs_file="$(mktemp)"
for pt in $POINTS; do
  n="${pt%%:*}"; s="${pt##*:}"
  for r in $SEEDS; do
    for p in $PROTOCOLS; do
      echo "$p $n $s $r"
    done
  done
done | sort -k2,2nr -k3,3nr > "$jobs_file"
total=$(wc -l < "$jobs_file")
todo=0
while read -r p n s r; do
  [ -e "$OUT/${p}_n${n}_s${s}_r${r}.done" ] || todo=$((todo + 1))
done < "$jobs_file"
echo "[matrix] $total runs in the matrix, $todo to do, $JOBS in parallel, output: $OUT"

start=$(date +%s)
status=0
xargs -P "$JOBS" -L 1 bash -c 'run_one "$@"' _ < "$jobs_file" || status=$?
rm -f "$jobs_file"
echo "[matrix] batch time: $(( $(date +%s) - start )) s"

# 5) fairness check: at the same point and seed every protocol must see the same flow table
bad=0
for pt in $POINTS; do
  n="${pt%%:*}"; s="${pt##*:}"
  for r in $SEEDS; do
    ref=""
    for p in $PROTOCOLS; do
      f="$OUT/${p}_n${n}_s${s}_r${r}_flows.csv"
      [ -e "$f" ] || continue
      if [ -z "$ref" ]; then ref="$f"
      elif ! cmp -s "$ref" "$f"; then
        echo "[matrix] ERROR: flow tables differ: $ref vs $f" >&2; bad=1
      fi
    done
  done
done
[ "$bad" -eq 0 ] && echo "[matrix] flow tables identical across protocols for every point and seed"

if [ "$status" -ne 0 ] || [ "$bad" -ne 0 ]; then
  echo "[matrix] some runs failed; run the script again to repeat only the missing ones" >&2
  exit 1
fi
