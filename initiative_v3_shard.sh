#!/bin/bash
# 攻击特征版+黑库v3 天梯512局:128片x4局。片0-63红 idx1664-1919,片64-127黑 idx1664-1919。
# 同idx红黑同强迫首着(idx%4四首着),成对交换红黑;每色256局、每色每首着64局。
# 对手/裁判/引擎配置逐字照768局那场,唯一改动 black_book_path=v3。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 128 ]; then echo "shard $S 不在0-127"; exit 2; fi
if [ "$S" -lt 64 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-64)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(1664+k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_initiative_v3.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=128 GAMES=1920 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
