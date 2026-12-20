#!/bin/bash
# r44 合体330败+锚点195败转折点满强标注单片(抄ladder-label管线)：皮卡鱼钉死 r43 口径（latest 源码 f1b2208 + latest nnue，
# 哈希对 r43 attest），绝不用 2023 对手二进制。出网全带超时+重试（r43 有片死在 nnue 下载）。
set -e
IDX=$1; TOTAL=$2; PROCS=${3:-2}  # 别信 nproc：CircleCI medium 报 36，make -j36 一分钟 OOM 全挂（2026-12-19 实测）
retry() { local n=1; until "$@"; do [ $n -ge 5 ] && return 1; echo "retry $n: $*"; n=$((n+1)); sleep $((n*5)); done; }
CURL="curl -fL --connect-timeout 15 --max-time 240 --retry 5 --retry-delay 5 --retry-all-errors"
if ! command -v gcc >/dev/null; then retry sudo apt-get update && retry sudo apt-get install -y build-essential curl git; fi
nproc
git init -q pika-src
git -C pika-src remote add origin https://github.com/official-pikafish/Pikafish.git
retry timeout 180 git -C pika-src fetch -q --depth 1 origin f1b2208ba7fb92f72d5e36f40e17ccf1187fbde0
git -C pika-src checkout -q FETCH_HEAD
(cd pika-src/src && make -j4 build ARCH=x86-64 2>&1 | tail -3)
$CURL -o pika-src/src/pikafish.nnue https://github.com/official-pikafish/Networks/releases/download/master-net/pikafish.nnue
echo "071aefc0730e124876a97609a4a75624d62fa5d3155858c9646a1a8272e9e458  pika-src/src/pikafish.nnue" | sha256sum -c -
mkdir -p "out-$IDX"
(git -C pika-src rev-parse HEAD; sha256sum pika-src/src/pikafish.nnue pika-src/src/pikafish; printf 'uci\nquit\n' | ./pika-src/src/pikafish | head -3; echo "shard $IDX/$TOTAL procs $PROCS") > "out-$IDX/attest.txt"
cat "out-$IDX/attest.txt"
PIKAFISH_BIN="$PWD/pika-src/src/pikafish" LABEL_PROCS="$PROCS" OUT_DIR="out-$IDX" python3 -u lossturning/ci_label.py "$IDX" "$TOTAL"
