#!/bin/bash
# r44-nextnet-h2h-1200-makeup Actions 补跑分片:150 片,每片 2 开局 x 红黑 2 色 = 4 局(一片一轮,同已完成半段片型),
# 覆盖 op200-499(共 600 局)。原 CNB 单 r44-nextnet-h2h-1200-cnb 的环境 2026-12-22 约 21:42 被回收,产物全失,搬回 Actions 补跑。
# op0-199 第一段已打完、op500-599 已由 run 51046890189 在 Actions 跑完,本单不碰。本脚本只认 h2h1200_makeup_assign.json 里本片的段。
# 逐局落盘(run_h2h.py 原生:每局 atomic 写 h2h-<pool>-op<idx>-new<r|b>.json,已落盘自动跳过)
# + 逐局增量提交:监督循环每 45 秒把新落盘的局提交推到本片 results 分支,巡检随时看得见,
#   不再整片跑完才传(冒烟 83 分钟零可见的教训)。job 结束再走 upload-artifact 兜底。
# 片内 POOL_SIZE=4 照冒烟实测(Actions runner 4 核,冒烟同口径逐字节一致);纯串行 10 局 x ~4900s
#   约 13.6 小时会撞 GitHub 托管 runner 360 分钟硬上限,整片报废,所以片内 4 路并行、逐局落盘上传。
# 断点续:开跑前先从本片 results 分支把已提交的局拉回 OUT_DIR,run_h2h.py 见文件自动跳过。
set -u
S=${1:?shard index 0-149}
cd "$(dirname "$0")"
read -r OP0 OP1 RBRANCH <<< "$(python3 -c "
import json
a=json.load(open('h2h1200_makeup_assign.json'))
s=[x for x in a['shards'] if x['shard']==$S]
assert s, 'shard $S not in assign'
x=s[0]; print(x['op_start'], x['op_end'], x['results_branch'])")"
POOLNAME=makeup-s$S
OUT=out-$POOLNAME
OPS=$(seq -s, "$OP0" "$OP1")
echo "H2H1200-MK shard $S openings $OP0-$OP1 pool $POOLNAME results-branch $RBRANCH start $(date -Is)"
git config user.email "ci@changqing.local"
git config user.name "h2h1200mk-s$S"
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
      git add "$f" && git commit -q -m "h2h1200mk s$S ${f##*/}" && push_results
      echo "committed $f $(date -Is)"
    fi
  done
}
MODE=play MANIFEST=match_manifest_h2h.json OPENINGS="$OPS" POOL=$POOLNAME OUT_DIR=$OUT POOL_SIZE=4 GAME_TIME_LIMIT_SEC=14400 \
  python3 -u run_h2h.py > "h2h1200mk-s$S.log" 2>&1 &
RUNPID=$!
while kill -0 $RUNPID 2>/dev/null; do commit_new; sleep 45; done
wait $RUNPID; RC=$?
commit_new
git add "h2h1200mk-s$S.log" "$OUT/results-h2h-$POOLNAME.json" 2>/dev/null || true
git commit -q -m "h2h1200mk s$S done rc=$RC" 2>/dev/null || true
push_results || true
echo "H2H1200-MK shard $S done rc=$RC $(date -Is)"
exit $RC
