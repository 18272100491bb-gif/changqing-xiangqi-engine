#!/bin/bash
# 皮卡鱼自对弈基线分片:参数 池名 开局号列表 片号 并行进程数。
# 1片=1个CI job;全场400局=开局0-399各一局,双边皮卡鱼同口径。
# 产物逐局落在 out-<池名>-s<片号>/。
set -e
POOLNAME=$1; IDXS=$2; S=$3; PROCS=${4:-4}
echo "pikaself shard $S pool $POOLNAME openings $IDXS"
MODE=play MANIFEST=match_manifest_pikaself.json POOL=$POOLNAME IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=100 GAMES=400 POOL_SIZE=$PROCS OUT_DIR=out-$POOLNAME-s$S python3 -u run_pikaself.py
