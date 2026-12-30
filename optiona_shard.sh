#!/bin/bash
# optiona只执黑考试分片(A方案判决:新网optiona-s7):参数 池名 开局号列表 片号 输出并行数。
# 1片=1个CI job;片内局数由门的分池方案定(Actions 1局/片、CircleCI 2局/片),
# 全场400局=开局0-399各一局,我方全执黑。产物逐局落在 out-<片号>/。
set -e
POOLNAME=$1; IDXS=$2; S=$3; PROCS=${4:-1}
echo "blackspec shard $S pool $POOLNAME openings $IDXS color black"
MODE=play MANIFEST=match_manifest_optiona.json POOL=$POOLNAME COLOR=black IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=280 GAMES=400 POOL_SIZE=$PROCS OUT_DIR=out-$S python3 -u run_blackspec.py
