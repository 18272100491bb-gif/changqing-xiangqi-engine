#!/bin/bash
# cnball-s7候选网+黑库v3 天梯384局:96片x4局。片0-47红 idx1920-2111,片48-95黑 idx1920-2111。
# 同idx红黑同强迫首着(idx%4四首着),成对交换红黑;每色192局、每色每首着48局。
# 对手/裁判/引擎配置逐字照v3-512那场,唯一改动 nnue_weights=cnball-s7-net.bin,黑库v3留着。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 96 ]; then echo "shard $S 不在0-95"; exit 2; fi
if [ "$S" -lt 48 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-48)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(1920+k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_cnball.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=96 GAMES=2112 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
