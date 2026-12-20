#!/bin/bash
# 搜索轮2000档天梯:160片x4局=640局。片0-79红 idx0-319,片80-159黑 idx0-319。
# 同 idx 红黑同强迫首着(idx%4四首着),成对交换红黑;每色每首着80局。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 160 ]; then echo "shard $S 不在0-159"; exit 2; fi
if [ "$S" -lt 80 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-80)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_search2000.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=160 GAMES=320 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
