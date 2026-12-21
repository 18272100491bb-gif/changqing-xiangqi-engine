#!/bin/bash
# 攻势天梯续跑256局:64片x4局。片0-31红 idx1536-1663,片32-63黑 idx1536-1663。
# 同 idx 红黑同强迫首着(idx%4四首着),成对交换红黑;每色128局、每色每首着32局。
# manifest 沿用 match_manifest_initiative2000.json 原文件一字不动(对手/裁判/引擎哈希/指纹全同512局那场)。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 64 ]; then echo "shard $S 不在0-63"; exit 2; fi
if [ "$S" -lt 32 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-32)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(1536+k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_initiative2000.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=64 GAMES=1664 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
