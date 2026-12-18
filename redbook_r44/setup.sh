#!/bin/bash
set -e
# 出网拉取全带短超时+重试：2026-12-19 GitLab 三片死在准备阶段出网超时、一局未下
retry() { local n=1; until "$@"; do [ $n -ge 5 ] && return 1; echo "retry $n: $*"; n=$((n+1)); sleep $((n*5)); done; }
CURL="curl -fL --connect-timeout 15 --max-time 240 --retry 5 --retry-delay 5 --retry-all-errors"
if ! command -v gcc >/dev/null; then retry sudo apt-get update && retry sudo apt-get install -y build-essential curl git; fi
nproc
gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I.
git init -q Pikafish && cd Pikafish
git remote add origin https://github.com/official-pikafish/Pikafish.git
retry timeout 180 git fetch -q --depth 1 origin f1b2208ba7fb92f72d5e36f40e17ccf1187fbde0
git checkout -q FETCH_HEAD
cd src && make -j4 build ARCH=x86-64 2>&1 | tail -3
$CURL -o pikafish.nnue https://github.com/official-pikafish/Networks/releases/download/master-net/pikafish.nnue
echo "071aefc0730e124876a97609a4a75624d62fa5d3155858c9646a1a8272e9e458  pikafish.nnue" | sha256sum -c -
cd ../..
if [ "$1" = elo ]; then
  $CURL -o pika.zip https://github.com/official-pikafish/Pikafish/releases/download/Pikafish-2023-03-05/Pikafish.2023-03-05.zip
  echo "cdc80f14a2903826041ceecfb36784f2d5eeb763b6a515c74a76014daf43b769  pika.zip" | sha256sum -c -
  mkdir -p pika-elo
  python3 -c "
import zipfile
z=zipfile.ZipFile('pika.zip')
z.extract('Linux/pikafish','pika-elo-tmp'); z.extract('pikafish.nnue','pika-elo-tmp')
"
  mv pika-elo-tmp/Linux/pikafish pika-elo/pikafish; mv pika-elo-tmp/pikafish.nnue pika-elo/pikafish.nnue; chmod +x pika-elo/pikafish
fi
