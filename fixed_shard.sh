#!/bin/bash
# fixed_shard.sh <shard> <pool> <procs>  0-9红 10-19黑(每片4局) 20-23探针
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -ge 20 ]; then python3 -u fixed_nodes_probe.py $((S-20)) $POOLNAME; exit 0; fi
if [ "$S" -lt 10 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-10)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(i) for i in range(k*4,k*4+4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_fixed_nodes.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=20 GAMES=40 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
