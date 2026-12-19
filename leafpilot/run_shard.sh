#!/bin/bash
set -e
IDX=$1; TOTAL=$2; PROCS=${3:-2}
if ! command -v gcc >/dev/null; then sudo apt-get update && sudo apt-get install -y build-essential; fi
(cd leafpilot/engine && gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I .)
mkdir -p "out-$IDX"
OUT_DIR="$PWD/out-$IDX" python3 -u leafpilot/sample_shard.py "$IDX" "$TOTAL" "$PROCS"
