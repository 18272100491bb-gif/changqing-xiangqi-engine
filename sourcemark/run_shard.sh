#!/bin/bash
set -e
IDX=$1
retry() { local n=1; until "$@"; do [ $n -ge 4 ] && return 1; echo "retry $n"; n=$((n+1)); sleep $((n*10)); done; }
retry python3 -m pip install -q --disable-pip-version-check numpy==2.5.5
retry python3 -m pip install -q --disable-pip-version-check torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
read ARM SEED <<< "$(python3 -c "import json; t=json.load(open('sourcemark/tasks.json'))[$IDX]; print(t['arm'],t['seed'])")"
echo "shard $IDX arm $ARM seed $SEED $(python3 --version) nproc=$(nproc)"
mkdir -p "out-$IDX"
python3 -u sourcemark/train_sm.py --arm "$ARM" --seed "$SEED" --data sourcemark/slim.npz --out "out-$IDX/$ARM-s$SEED.npz" | tee "out-$IDX/$ARM-s$SEED.log"
ls -lh "out-$IDX"
