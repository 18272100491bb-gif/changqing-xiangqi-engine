#!/bin/bash
# r45 bugfix 筛选分片:参数 池名 片号 并行数 清单 派工文件 比赛id。
# 本片打哪些开局由派工文件(bugfix_assign.json)里本池本片的段决定;
# 每开局红黑各一局(NEW 臂轮流执红/执黑),逐局落盘 out-<池名>-s<片号>/,
# CI 侧把整个目录收成 artifact(路径与本脚本写盘目录逐字一致)。
set -e
cd "$(dirname "$0")"
POOLNAME=$1; S=$2; PROCS=$3; MANIFEST=$4; ASSIGN=$5; MID=$6
OPS=$(python3 -c "
import json
a=json.load(open('$ASSIGN'))
sh=[x for x in a['shards'] if x['pool']=='$POOLNAME' and x['shard']==$S]
assert sh, 'shard $POOLNAME/$S not in assign'
print(','.join(str(o) for o in sh[0]['openings']))")
OUT=out-$POOLNAME-s$S
echo "bugfix shard pool=$POOLNAME shard=$S openings=$OPS procs=$PROCS manifest=$MANIFEST id=$MID start $(date -Is)"
MODE=play MANIFEST=$MANIFEST OPENINGS="$OPS" POOL=$POOLNAME-s$S OUT_DIR=$OUT POOL_SIZE=$PROCS GAME_TIME_LIMIT_SEC=14400 \
  python3 -u run_bugfix_h2h.py
echo "bugfix shard $POOLNAME/$S done $(date -Is)"
ls "$OUT"
