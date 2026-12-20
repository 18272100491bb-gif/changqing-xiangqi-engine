#!/bin/bash
set -e
IDX=$1; TOTAL=$2; PROCS=${3:-2}
if ! command -v gcc >/dev/null; then sudo apt-get update && sudo apt-get install -y build-essential; fi
(cd humanleaf/engine && gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I .)
mkdir -p "out-$IDX"
(gcc --version|head -1; python3 -V; sha256sum humanleaf/roots.json.gz humanleaf/sample_roots.py humanleaf/engine/small-net2.bin; echo "shard $IDX/$TOTAL procs $PROCS") > "out-$IDX/attest.txt"
cat "out-$IDX/attest.txt"
OUT_DIR="$PWD/out-$IDX" python3 -u humanleaf/sample_shard.py "$IDX" "$TOTAL" "$PROCS"
