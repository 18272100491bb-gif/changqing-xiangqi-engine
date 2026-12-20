#!/bin/bash
# 搜索轮天梯扩样本:480片x4局=1920局。片0-239红 idx320-1279,片240-479黑 idx320-1279。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 480 ]; then echo "shard $S 不在0-479"; exit 2; fi
if [ "$S" -lt 240 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-240)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(320+k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_search2000ext.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=480 GAMES=1280 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
