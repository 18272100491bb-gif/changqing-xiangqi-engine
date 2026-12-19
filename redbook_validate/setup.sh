#!/bin/bash
# 只装限强皮卡鱼（2023-03-05 发布版）+ 编咱引擎。验证不需要满血皮卡鱼，
# 别照抄 blackbook_r43/setup.sh 去编译 Pikafish 源码，那是白烧几分钟。
set -e
gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I.
curl -sL --connect-timeout 15 --max-time 180 --retry 3 --retry-delay 5 -o pika.zip https://github.com/official-pikafish/Pikafish/releases/download/Pikafish-2023-03-05/Pikafish.2023-03-05.zip
echo "cdc80f14a2903826041ceecfb36784f2d5eeb763b6a515c74a76014daf43b769  pika.zip" | sha256sum -c -
mkdir -p pika-elo
python3 -c "
import zipfile
z=zipfile.ZipFile('pika.zip')
z.extract('Linux/pikafish','pika-elo-tmp'); z.extract('pikafish.nnue','pika-elo-tmp')
"
mv pika-elo-tmp/Linux/pikafish pika-elo/pikafish; mv pika-elo-tmp/pikafish.nnue pika-elo/pikafish.nnue; chmod +x pika-elo/pikafish
