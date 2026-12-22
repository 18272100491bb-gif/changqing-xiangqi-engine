#!/bin/bash
# r44-nextnet-h2h-fix4 补跑片:只补 run 50919471689 被取消后缺的 4 局。
# 片 A = 原 s1 段 op109 红黑一对;片 B = 原 s4 段 op124 黑局 + 原 s12 段 op164 黑局(两段串行)。
# 每段并回它自己原来的 results 分支:先把工作 HEAD 挪到该 results 分支尖端(HEAD 推进式,
#   不然新提交跟 results 分支已有的局提交岔开、推送会被非快进拒掉),已落盘的局
#   run_h2h.py 见文件自动跳过,只打缺的那局;新局逐局提交推回同一分支。
# 聚合 results-<pool>.json 由本脚本按 OUT 目录全部局文件重拼(局文件才是账本本体),
#   不让 run_h2h 只含本段开局的小聚合覆盖掉分支上原有的整片聚合。
# 本脚本由 workflow 先拷到 /tmp 再执行(checkout 换树时脚本本体不在树里,原地跑会被换掉)。
set -u
SHARD=${1:?shard A|B}
cd "$(git rev-parse --show-toplevel)"
git config user.email "ci@changqing.local"
git config user.name "h2h-fix4-$SHARD"
mkdir -p fix4-artifacts
push_results() {
  local RBRANCH=$1
  for _ in 1 2 3 4 5; do
    git push -q origin HEAD:"$RBRANCH" && return 0
    sleep 10
  done
  echo "WARN push to $RBRANCH failed after retries $(date -Is)"
  return 1
}
commit_new() {
  local OUT=$1 S=$2
  local f
  for f in "$OUT"/h2h-*.json; do
    [ -e "$f" ] || continue
    if ! git ls-files --error-unmatch "$f" >/dev/null 2>&1; then
      git add "$f" && git commit -q -m "h2h-fix4 s$S ${f##*/}" && push_results "$(rbranch_of "$S")"
      echo "committed $f $(date -Is)"
    fi
  done
}
rbranch_of() {
  python3 -c "
import json
a=json.load(open('h2h400_assign.json'))
print([x for x in a['shards'] if x['shard']==$1][0]['results_branch'])"
}
run_segment() {
  local S=$1 OPS=$2
  local RBRANCH POOLNAME OUT LOG
  RBRANCH=$(rbranch_of "$S")
  POOLNAME=actions-s$S
  OUT=out-$POOLNAME
  LOG=h2hfix4-s$S.log
  echo "FIX4 shard $SHARD segment s$S openings $OPS pool $POOLNAME results-branch $RBRANCH start $(date -Is)"
  git fetch -q origin "$RBRANCH"
  git checkout -q -B fixwork FETCH_HEAD
  echo "restored $(ls "$OUT"/h2h-*.json 2>/dev/null | wc -l) finished games from $RBRANCH"
  MODE=play MANIFEST=match_manifest_h2h.json OPENINGS="$OPS" POOL=$POOLNAME OUT_DIR=$OUT POOL_SIZE=4 GAME_TIME_LIMIT_SEC=14400 \
    python3 -u run_h2h.py > "$LOG" 2>&1 &
  local RUNPID=$!
  while kill -0 $RUNPID 2>/dev/null; do commit_new "$OUT" "$S"; sleep 45; done
  wait $RUNPID; local RC=$?
  commit_new "$OUT" "$S"
  # 聚合按 OUT 全部局文件重拼(格式同 run_h2h:按开局/颜色排序的局对象列表)
  python3 -c "
import json,glob
gs=[json.load(open(f)) for f in glob.glob('$OUT/h2h-*.json')]
gs.sort(key=lambda g:(g['opening_index'],g['new_color']))
json.dump(gs,open('$OUT/results-h2h-$POOLNAME.json','w'),ensure_ascii=False)
print('aggregate rebuilt:',len(gs),'games')"
  cp "$LOG" fix4-artifacts/ 2>/dev/null || true
  cp "$OUT/results-h2h-$POOLNAME.json" "fix4-artifacts/results-h2h-$POOLNAME.json" 2>/dev/null || true
  git add "$LOG" "$OUT/results-h2h-$POOLNAME.json" 2>/dev/null || true
  git commit -q -m "h2h-fix4 s$S segment done rc=$RC" 2>/dev/null || true
  push_results "$RBRANCH" || true
  echo "FIX4 segment s$S done rc=$RC $(date -Is)"
  return $RC
}
case "$SHARD" in
  A) run_segment 1 109 ;;
  B) run_segment 4 124; RC1=$?; run_segment 12 164; RC2=$?; [ $RC1 -eq 0 ] && [ $RC2 -eq 0 ] ;;
  *) echo "unknown shard $SHARD"; exit 2 ;;
esac
