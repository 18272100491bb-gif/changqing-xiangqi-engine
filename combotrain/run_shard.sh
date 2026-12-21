#!/bin/bash
set -e
IDX=$1
retry() { local n=1; until "$@"; do [ $n -ge 4 ] && return 1; echo "retry $n"; n=$((n+1)); sleep $((n*10)); done; }
retry python3 -m pip install -q --disable-pip-version-check numpy==2.5.5
retry python3 -m pip install -q --disable-pip-version-check torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
read ARM SEED SCRIPT DATA <<< "$(python3 -c "import json; t=json.load(open('combotrain/tasks.json'))[$IDX]; print(t['arm'],t['seed'],t.get('script','train_combo.py'),t.get('data','slim1.npz'))")"
echo "shard $IDX arm $ARM seed $SEED $SCRIPT $DATA $(python3 --version)"
mkdir -p "out-$IDX"
python3 -u combotrain/$SCRIPT --arm "$ARM" --seed "$SEED" --data combotrain/$DATA --out "out-$IDX/$ARM-s$SEED.npz" | tee "out-$IDX/$ARM-s$SEED.log"
ls -lh "out-$IDX"
