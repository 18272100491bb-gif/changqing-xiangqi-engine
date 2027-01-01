#!/bin/bash
# nextsp本人天梯1536局:384片x4局。片0-191红 idx2112-2879,片192-383黑 idx2112-2879。
# 同idx红黑同强迫首着(idx%4四首着),成对交换红黑;每色768局、每色每首着192局。
# 对手/裁判/引擎配置逐字照r44-cnball-ladder384那场,唯一改动 nnue_weights=nextsp-s7-net.bin
# (参赛配置,见match_manifest_h2h.json NEW臂)。idx段与cnball的1920-2111不重叠,接着走。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 384 ]; then echo "shard $S 不在0-383"; exit 2; fi
if [ "$S" -lt 192 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-192)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(2112+k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_nextsp_ladder1536.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=384 GAMES=2880 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
