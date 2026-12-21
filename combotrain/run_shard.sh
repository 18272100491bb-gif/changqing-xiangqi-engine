#!/bin/bash
set -e
IDX=$1
gcc -O3 -shared -fPIC -o combotrain/engine/_csearch.so combotrain/engine/csearch.c combotrain/engine/eval_c.c -Icombotrain/engine
mkdir -p "out-$IDX"
python3 -u combotrain/exam_shard.py $IDX 12 "out-$IDX/exam-$IDX.json" | tee "out-$IDX/exam-$IDX.log"
ls -lh "out-$IDX"
