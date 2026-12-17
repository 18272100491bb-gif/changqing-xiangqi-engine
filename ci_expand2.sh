#!/usr/bin/env bash
# 第41轮标签扩量第二批（GitLab 突发池）：生成 / 抽取 / 标注三段入口。
#
# 口径与第一批（labels/r41-expand1，CircleCI）逐项相同，只改三件事：
#   1) 种子换新区间：试点 SEED=20261240（局号 0-1599）、第一批
#      202612411（0-4799），本批 202630000 起，与两者都不重叠；
#   2) 抽取去重同时对试点和第一批（仓库里只放 FEN 的 sha256[:16]
#      哈希集，不放标签大文件）；
#   3) 产物目录与日志全部带分片号。第一批 20 个标注 job 的产物
#      destination 同名互相覆盖，这回在脚本层就堵死：每个 job 只写
#      expand2-out/<段>-shard<N>/，日志也同目录同名唯一。
#
# 用法（GitLab job 里调用，本地冒烟同法）：
#   bash ci_expand2.sh gen     # 读 GAMES / SHARD（分片号）
#   bash ci_expand2.sh extract # 合并全部 gen 分片后抽取去重
#   bash ci_expand2.sh label   # 读 SHARD，标注自己的那一片
#
# 变量：GAMES 总局数（默认 4800；冒烟填 20）、SHARD 分片号。
# 分片总数写死在本文件并与 .gitlab-ci.yml 的 parallel matrix 对齐，
# 改一处必须改另一处。分片约定与全仓一致（下标 % 总数 == 分片号）。
set -euo pipefail

GAMES="${GAMES:-4800}"
GEN_SHARDS=32
LABEL_SHARDS=24
SEED=202630000
OUT="expand2-out"

case "$GAMES" in
  ''|*[!0-9]*) echo "GAMES must be a positive integer, got: $GAMES" >&2; exit 1 ;;
esac
if [ "$GAMES" -lt 1 ] || [ "$GAMES" -gt 20000 ]; then
  echo "GAMES out of sane range (1-20000): $GAMES" >&2; exit 1
fi

# 工具链：镜像 python:3.12 自带 gcc/curl 时跳过 apt，缺什么补什么。
# apt 失败重试三次（上游抖动是第一批 CircleCI 上的实测教训）。
ensure_toolchain() {
  if command -v gcc >/dev/null && command -v g++ >/dev/null \
     && command -v make >/dev/null && command -v curl >/dev/null \
     && command -v git >/dev/null; then
    return
  fi
  for attempt in 1 2 3; do
    if apt-get update && apt-get install -y --fix-missing \
         build-essential git curl; then
      return
    fi
    echo "apt attempt $attempt failed; retrying in 15s"
    sleep 15
  done
  echo "toolchain install failed after 3 attempts" >&2
  exit 1
}

build_cengine() {
  gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I.
  gcc -O3 -shared -fPIC -o _cboard.so cboard.c eval_c.c -I.
  sha256sum csearch.c eval_c.c eval_tables.h cengine.py
}

# 皮卡鱼构建与第一批 setup-pikafish 同法（clone --depth 1、make
# ARCH=x86-64、Networks latest NNUE）。缓存命中时 Pikafish/ 已在，
# 三步各自跳过。
setup_pikafish() {
  if [ ! -x Pikafish/src/pikafish ]; then
    rm -rf Pikafish
    git clone --depth 1 https://github.com/official-pikafish/Pikafish.git
    (cd Pikafish/src && make -j2 build ARCH=x86-64)
  fi
  if [ ! -s Pikafish/src/pikafish.nnue ] \
     || [ "$(stat -c%s Pikafish/src/pikafish.nnue)" -lt 40000000 ]; then
    curl -fL -o Pikafish/src/pikafish.nnue \
      https://github.com/official-pikafish/Networks/releases/latest/download/pikafish.nnue
  fi
  ls -la Pikafish/src/pikafish Pikafish/src/pikafish.nnue
}

cmd="${1:-}"
case "$cmd" in
  pikafish)
    ensure_toolchain
    setup_pikafish
    sha256sum Pikafish/src/pikafish Pikafish/src/pikafish.nnue \
      | tee expand2-pikafish-sha256.txt
    git -C Pikafish rev-parse HEAD | tee -a expand2-pikafish-sha256.txt
    ;;
  gen)
    SHARD="${SHARD:?SHARD is required}"
    ensure_toolchain
    build_cengine
    dest="$OUT/gen-shard$SHARD"
    mkdir -p "$dest/games"
    # 本片应产局数：局号 0..GAMES-1 里 % GEN_SHARDS == SHARD 的个数。
    # 冒烟 GAMES=20 时 20 号以后的片应产 0 局，这是正常的，靠
    # shard-info.txt 占位保证产物目录不空。
    expected=$(( (GAMES - 1 - SHARD + GEN_SHARDS) / GEN_SHARDS ))
    if [ "$SHARD" -ge "$GAMES" ]; then expected=0; fi
    echo "gen shard $SHARD/$GEN_SHARDS: GAMES=$GAMES expected=$expected seed=$SEED"
    GEN_GAMES="$GAMES" GEN_SHARD_TOTAL="$GEN_SHARDS" \
    GEN_SHARD_INDEX="$SHARD" GEN_NODES=100000 GEN_SEED="$SEED" \
    GEN_OUTDIR="$dest/games" \
      python3 r41_gen.py 2>&1 | tee "$dest/gen-shard$SHARD.log"
    got=$(find "$dest/games" -maxdepth 1 -name 'game-*.json' | wc -l)
    echo "shard=$SHARD games_total=$GAMES expected=$expected got=$got seed=$SEED" \
      > "$dest/shard-info.txt"
    if [ "$got" -ne "$expected" ]; then
      echo "gen shard $SHARD produced $got games, expected $expected" >&2
      exit 1
    fi
    ;;
  extract)
    dest="$OUT/extract"
    mkdir -p "$dest/games-all"
    # GitLab 把上一 stage 全部 job 的产物都下载下来；各片目录互不
    # 重叠，这里才合并。局号全局唯一，cp -n 后数总数，少一盘就停。
    found=0
    for d in "$OUT"/gen-shard*/games; do
      [ -d "$d" ] || continue
      found=$((found + 1))
      find "$d" -maxdepth 1 -name 'game-*.json' \
        -exec cp -n -t "$dest/games-all/" {} +
    done
    got=$(find "$dest/games-all" -maxdepth 1 -name 'game-*.json' | wc -l)
    echo "extract: $found gen shard dirs, $got games (GAMES=$GAMES)"
    if [ "$got" -ne "$GAMES" ]; then
      echo "expected $GAMES games after merge, got $got" >&2
      exit 1
    fi
    EXTRACT_GAMES_DIR="$dest/games-all" \
    EXTRACT_OUTDIR="$dest" \
    EXTRACT_SRC="expand2-r41" \
    EXTRACT_PRIOR="pilot=label-r41/pilot-fen-hashes.txt,expand1=label-r41/expand1-fen-hashes.txt" \
      python3 r41_extract.py 2>&1 | tee "$dest/extract.log"
    test -s "$dest/positions-all.json"
    test -s "$dest/extract-stats.json"
    # 对局本体不进 extract 产物（gen 各片产物里已有），免得一份数据
    # 存两遍还对不上号。
    rm -rf "$dest/games-all"
    ;;
  label)
    SHARD="${SHARD:?SHARD is required}"
    ensure_toolchain
    setup_pikafish
    dest="$OUT/label-shard$SHARD"
    mkdir -p "$dest"
    test -s "$OUT/extract/positions-all.json"
    CALIB_POS="$OUT/extract/positions-all.json" \
    LABEL_DEPTH=10 LABEL_RECHECK=0 \
    LABEL_SHARD_INDEX="$SHARD" LABEL_SHARD_TOTAL="$LABEL_SHARDS" \
    CALIB_TAG="r41expand2-" \
      python3 label_calib.py 2>&1 | tee "$dest/label-shard$SHARD.log"
    mv "calib-labels-r41expand2-shard$SHARD.json" "$dest/"
    python3 - "$dest/calib-labels-r41expand2-shard$SHARD.json" "$SHARD" <<'PYEOF'
import json, sys
rows = json.load(open(sys.argv[1]))
bad = [r for r in rows if not r.get('fen') or r.get('cp_red10') is None]
print(f"label shard {sys.argv[2]}: {len(rows)} rows, {len(bad)} bad")
if bad:
    sys.exit(1)
PYEOF
    ;;
  *)
    echo "usage: bash ci_expand2.sh pikafish|gen|extract|label" >&2
    exit 1
    ;;
esac
