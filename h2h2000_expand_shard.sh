#!/bin/bash
# r44-nextnet-h2h-2000-expand 第三段扩量分片:200 片,每片 2 开局 x 红黑 2 色 = 4 局(一片一轮,同 makeup 片型),
# 覆盖 op600-999(共 800 局),累计 1200 -> 2000,按 manifest 第三段门槛(累计 >=+15 判胜 / <=+1 无效)判。
# op0-599 已在第一/二段打完(stage1 op0-199、makeup op200-499、Actions 半段 op500-599),本单不碰。
# 本脚本与 h2h1200_makeup_shard.sh 逐字同构,只换分片表文件名/池名/日志前缀。
# 逐局落盘(run_h2h.py 原生:每局 atomic 写 h2h-<pool>-op<idx>-new<r|b>.json,已落盘自动跳过)
# + 逐局增量提交:监督循环每 45 秒把新落盘的局提交推到本片 results 分支,巡检随时看得见。
# job 结束再走 upload-artifact 兜底。
# 片内 POOL_SIZE=4 照冒烟实测(Actions runner 4 核,冒烟同口径逐字节一致);断点续:开跑前先从
# 本片 results 分支把已提交的局拉回 OUT_DIR,run_h2h.py 见文件自动跳过。
set -u
S=${1:?shard index 0-199}
cd "$(dirname "$0")"
read -r OP0 OP1 RBRANCH <<< "$(python3 -c "
import json
a=json.load(open('h2h2000_expand_assign.json'))
s=[x for x in a['shards'] if x['shard']==$S]
assert s, 'shard $S not in assign'
x=s[0]; print(x['op_start'], x['op_end'], x['results_branch'])")"
POOLNAME=expand-s$S
OUT=out-$POOLNAME
OPS=$(seq -s, "$OP0" "$OP1")
echo "H2H2000-EX shard $S openings $OP0-$OP1 pool $POOLNAME results-branch $RBRANCH start $(date -Is)"
git config user.email "ci@changqing.local"
git config user.name "h2h2000ex-s$S"
mkdir -p "$OUT"
# 断点续:拉回本片已提交的局(首次跑 results 分支不存在,跳过)
if git fetch -q origin "$RBRANCH" 2>/dev/null; then
  git checkout -q FETCH_HEAD -- "$OUT" 2>/dev/null || true
  echo "restored $(ls "$OUT"/h2h-*.json 2>/dev/null | wc -l) finished games from $RBRANCH"
fi
push_results() {
  for _ in 1 2 3 4 5; do
    git push -q origin HEAD:"$RBRANCH" && return 0
    sleep 10
  done
  echo "WARN push to $RBRANCH failed after retries $(date -Is)"
  return 1
}
commit_new() {
  local f
  for f in "$OUT"/h2h-*.json; do
    [ -e "$f" ] || continue
    if ! git ls-files --error-unmatch "$f" >/dev/null 2>&1; then
      git add "$f" && git commit -q -m "h2h2000ex s$S ${f##*/}" && push_results
      echo "committed $f $(date -Is)"
    fi
  done
}
MODE=play MANIFEST=match_manifest_h2h.json OPENINGS="$OPS" POOL=$POOLNAME OUT_DIR=$OUT POOL_SIZE=4 GAME_TIME_LIMIT_SEC=14400 \
  python3 -u run_h2h.py > "h2h2000ex-s$S.log" 2>&1 &
RUNPID=$!
while kill -0 $RUNPID 2>/dev/null; do commit_new; sleep 45; done
wait $RUNPID; RC=$?
commit_new
git add "h2h2000ex-s$S.log" "$OUT/results-h2h-$POOLNAME.json" 2>/dev/null || true
git commit -q -m "h2h2000ex s$S done rc=$RC" 2>/dev/null || true
push_results || true
echo "H2H2000-EX shard $S done rc=$RC $(date -Is)"
exit $RC
