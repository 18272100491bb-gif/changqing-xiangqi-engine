#!/bin/bash
# 合流15%生产网"没变差的门":64片x4局=256局。片0-31红 idx320-447,片32-63黑 idx320-447。
# idx跟天梯640局(0-319)零重叠,同seed_base所以种子也不重叠;同idx红黑同强迫首着(idx%4),成对交换。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 64 ]; then echo "shard $S 不在0-63"; exit 2; fi
if [ "$S" -lt 32 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-32)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(320+k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_join15gate.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=64 GAMES=128 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
