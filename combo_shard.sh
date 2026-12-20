#!/bin/bash
# r44锚点2000档:80片x4局=320局。片0-39红 idx0-159,片40-79黑 idx0-159。
# 同天梯配置(对手2000档go nodes120000/强迫首着/裁判),我方=原装r44:small-net2,威胁关,将军排序关。
set -e
S=$1; POOLNAME=$2; PROCS=$3
if [ "$S" -lt 0 ] || [ "$S" -ge 80 ]; then echo "shard $S 不在0-79"; exit 2; fi
if [ "$S" -lt 40 ]; then COLOR=red; K=$S; else COLOR=black; K=$((S-40)); fi
IDXS=$(python3 -c "k=$K;print(','.join(str(k*4+i) for i in range(4)))")
echo "shard $S color $COLOR idxs $IDXS pool $POOLNAME"
MODE=play MANIFEST=match_manifest_combo2000.json POOL=$POOLNAME COLOR=$COLOR IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=80 GAMES=160 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_fixed_nodes.py
