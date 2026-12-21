#!/bin/bash
# 攻势特征天梯512局:128片x4局。片0-63红 idx1280-1535,片64-127黑 idx1280-1535。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 128 ]; then echo "shard $S 不在0-127"; exit 2; fi
if [ "$S" -lt 64 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-64)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(1280+k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_initiative2000.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=128 GAMES=1536 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
