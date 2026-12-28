#!/bin/bash
# 只执黑专项:400片x1局,片号=开局号(0-399),我方全执黑。
# 对手皮卡鱼UCI_Elo2000钉节点120000,开局=openings-h2h.json 12半步前缀。
set -e
S=$1; POOLNAME=$2; PROCS=${3:-1}
if [ "$S" -lt 0 ] || [ "$S" -ge 400 ]; then echo "shard $S 不在0-399"; exit 2; fi
echo "blackspec shard $S opening $S color black pool $POOLNAME"
MODE=play MANIFEST=match_manifest_blackspec.json POOL=$POOLNAME COLOR=black IDXS=$S SHARD_INDEX=$S SHARD_TOTAL=400 GAMES=400 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_blackspec.py
