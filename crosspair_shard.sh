#!/bin/bash
# 交叉配对只执黑分片:参数 池名 清单 开局号列表 片号 并行进程数 臂名。
# 1片=1个CI job,片内4局(并行4进程);全场每臂400局=开局0-399各一局,
# 两臂(nextsp/cnball)同开局集 openings-crosspair.json,我方全执黑。
# 产物逐局落在 out-<臂名>-s<片号>/。
set -e
POOLNAME=$1; MANIFEST=$2; IDXS=$3; S=$4; PROCS=${5:-4}; ARM=$6
echo "crosspair shard $S pool $POOLNAME arm $ARM manifest $MANIFEST openings $IDXS color black"
MODE=play MANIFEST=$MANIFEST POOL=$POOLNAME COLOR=black IDXS=$IDXS SHARD_INDEX=$S SHARD_TOTAL=100 GAMES=400 POOL_SIZE=$PROCS OUT_DIR=out-$ARM-s$S python3 -u run_blackspec.py
