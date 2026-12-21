#!/bin/bash
# 攻击特征版+黑库v3 天梯512局:续256局64片x4。片0-31红 idx1920-2047,片32-63黑 idx1920-2047。
# 同idx红黑同强迫首着(idx%4四首着),成对交换红黑;每色128局、每色每首着32局。
# 对手/裁判/引擎配置逐字照768局那场,唯一改动 black_book_path=v3。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 64 ]; then echo "shard $S 不在0-63"; exit 2; fi
if [ "$S" -lt 32 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-32)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(1920+k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_initiative_v3.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=64 GAMES=2048 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
