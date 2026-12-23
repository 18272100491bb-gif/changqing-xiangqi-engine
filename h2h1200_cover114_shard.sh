#!/bin/bash
# r44-nextnet-h2h-1200-cover114 补缺片:只重跑 makeup 的 shard 114(run 51126967210 该片 job 失败,
# 4 局只落盘 1 局:op428 NEW 红/和棋)。本脚本与 h2h1200_makeup_shard.sh 逐字同构,只换了分片表文件名:
# 同 POOLNAME=makeup-s114、同 OUT=out-makeup-s114、同 results 分支 results/r44-nextnet-h2h-1200-makeup-s114。
# 断点续是原生机制:开跑前从 results 分支拉回已落盘的 op428-newr,run_h2h.py 见文件自动跳过,
# 实际只打缺的 3 局(op428 NEW 黑、op429 NEW 红、op429 NEW 黑),逐局增量提交回同一 results 分支。
# 片内 POOL_SIZE=4、GAME_TIME_LIMIT_SEC=14400、MANIFEST=match_manifest_h2h.json 全部与 makeup 同口径,不改。
set -u
S=${1:?shard index (this order only carries 114)}
cd "$(dirname "$0")"
read -r OP0 OP1 RBRANCH <<< "$(python3 -c "
import json
a=json.load(open('h2h1200_cover114_assign.json'))
s=[x for x in a['shards'] if x['shard']==$S]
assert s, 'shard $S not in assign'
x=s[0]; print(x['op_start'], x['op_end'], x['results_branch'])")"
POOLNAME=makeup-s$S
OUT=out-$POOLNAME
OPS=$(seq -s, "$OP0" "$OP1")
echo "H2H1200-C114 shard $S openings $OP0-$OP1 pool $POOLNAME results-branch $RBRANCH start $(date -Is)"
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
echo "H2H1200-C114 shard $S done rc=$RC $(date -Is)"
exit $RC
