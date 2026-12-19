#!/bin/bash
# baseline_shard.sh <shard 0-79> <pool> <procs>  0-39红 40-79黑,每片4局连续idx(含四首着)
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 40 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-40)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(i) for i in range(k*4,k*4+4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME procs $PROCS"
MODE=play MANIFEST=match_manifest_baseline320.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=80 GAMES=160 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_r44_ladder.py
