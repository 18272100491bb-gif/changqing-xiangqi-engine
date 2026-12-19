#!/bin/bash
# r44 天梯胜局标注单片：现编钉死版本的皮卡鱼，验哈希，留 attest，再标。
# 版本和网络哈希对败/和那批的 attest（f1b2208b + latest nnue）。
# 出网全带超时和重试，别让一次抖动挂一整片。
set -e
IDX=$1; TOTAL=$2; PROCS=${3:-2}
retry() { local n=1; until "$@"; do [ $n -ge 5 ] && return 1; echo "重试 $n: $*"; n=$((n+1)); sleep $((n*5)); done; }
if ! command -v gcc >/dev/null; then
  if command -v sudo >/dev/null; then retry sudo apt-get update && retry sudo apt-get install -y build-essential curl git
  else retry apt-get update && retry apt-get install -y build-essential curl git; fi
fi
# 编译并行封顶 4：有的机器报的核数虚高，-j 太大直接 OOM
git init -q pika-src
git -C pika-src remote add origin https://github.com/official-pikafish/Pikafish.git
retry timeout 180 git -C pika-src fetch -q --depth 1 origin f1b2208ba7fb92f72d5e36f40e17ccf1187fbde0
git -C pika-src checkout -q FETCH_HEAD
(cd pika-src/src && make -j4 build ARCH=x86-64 2>&1 | tail -3)
curl -fL --connect-timeout 15 --max-time 240 --retry 5 --retry-delay 5 --retry-all-errors \
  -o pika-src/src/pikafish.nnue https://github.com/official-pikafish/Networks/releases/download/master-net/pikafish.nnue
echo "071aefc0730e124876a97609a4a75624d62fa5d3155858c9646a1a8272e9e458  pika-src/src/pikafish.nnue" | sha256sum -c -
mkdir -p "out-$IDX"
{ git -C pika-src rev-parse HEAD
  sha256sum pika-src/src/pikafish.nnue pika-src/src/pikafish
  printf 'uci\nquit\n' | ./pika-src/src/pikafish | head -3
  echo "shard $IDX/$TOTAL procs $PROCS"
} > "out-$IDX/attest.txt"
cat "out-$IDX/attest.txt"
PIKAFISH_BIN="$PWD/pika-src/src/pikafish" LABEL_PROCS="$PROCS" OUT_DIR="out-$IDX" \
  python3 -u ladderwins/ci_label.py "$IDX" "$TOTAL"
