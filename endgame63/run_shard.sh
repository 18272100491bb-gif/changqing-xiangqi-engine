#!/bin/bash
# 63局残局转折点单片：编咱引擎(f1ece84)+皮卡鱼钉死 f1b2208+同版nnue（抄 ladderlabel/run_shard.sh），
# 然后重演+深度24标注。出网带超时重试。
set -e
IDX=$1; PROCS=${2:-3}  # 别信 nproc：CircleCI medium 报 36
retry() { local n=1; until "$@"; do [ $n -ge 5 ] && return 1; echo "retry $n: $*"; n=$((n+1)); sleep $((n*5)); done; }
CURL="curl -fL --connect-timeout 15 --max-time 240 --retry 5 --retry-delay 5 --retry-all-errors"
if ! command -v gcc >/dev/null; then retry sudo apt-get update && retry sudo apt-get install -y build-essential curl git; fi
nproc
gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I.
git init -q pika-src
git -C pika-src remote add origin https://github.com/official-pikafish/Pikafish.git
retry timeout 180 git -C pika-src fetch -q --depth 1 origin f1b2208ba7fb92f72d5e36f40e17ccf1187fbde0
git -C pika-src checkout -q FETCH_HEAD
(cd pika-src/src && make -j4 build ARCH=x86-64 2>&1 | tail -3)
$CURL -o pika-src/src/pikafish.nnue https://github.com/official-pikafish/Networks/releases/download/master-net/pikafish.nnue
echo "071aefc0730e124876a97609a4a75624d62fa5d3155858c9646a1a8272e9e458  pika-src/src/pikafish.nnue" | sha256sum -c -
mkdir -p "out-$IDX"
(git -C pika-src rev-parse HEAD; git rev-parse HEAD; sha256sum pika-src/src/pikafish.nnue; echo "shard $IDX procs $PROCS") > "out-$IDX/attest.txt"
cat "out-$IDX/attest.txt"
PIKAFISH_BIN="$PWD/pika-src/src/pikafish" python3 -u endgame63/run_shard.py "$IDX" "$PROCS"
