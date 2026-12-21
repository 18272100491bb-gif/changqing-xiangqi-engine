#!/bin/bash
set -e
S=$1; TOTAL=$2; PROCS=${3:-4}
for i in 1 2 3; do curl -sL --max-time 120 -o pika.zip https://github.com/official-pikafish/Pikafish/releases/download/Pikafish-2023-03-05/Pikafish.2023-03-05.zip && break; sleep 5; done
echo "cdc80f14a2903826041ceecfb36784f2d5eeb763b6a515c74a76014daf43b769  pika.zip" | sha256sum -c -
mkdir -p pika-elo
python3 -c "import zipfile;z=zipfile.ZipFile('pika.zip');z.extract('Linux/pikafish','pika-elo-tmp');z.extract('pikafish.nnue','pika-elo-tmp')"
mv pika-elo-tmp/Linux/pikafish pika-elo/pikafish; mv pika-elo-tmp/pikafish.nnue pika-elo/pikafish.nnue; chmod +x pika-elo/pikafish
gcc -O3 -shared -fPIC -o bf/engine/_csearch.so bf/engine/csearch.c bf/engine/eval_c.c -Ibf/engine
MODE=$(cat bf/mode.txt); if [ "$MODE" = wave1 ]; then python3 -u bf/bf.py $S $PROCS; else python3 -u bf/wave2.py $MODE $S $TOTAL $PROCS; fi
