#!/bin/bash
# 每池进场门：新执行环境（每个池）接片前必须全过，任一 步不过 exit 1、整池不许接片。
# 1) 哈希：对手二进制/NNUE、咱网，对清单 match_manifest_nextsp_ladder1536.json 钉死值
# 2) PINNED OK（固定构建：哈希+配置回读+行为指纹，run_pinned.py）
# 3) 28 着冒烟与包内参考逐着对照（28/28）
# 4) ATTEST-ONLY OK [COMBO44]（参赛配置+对手验明正身，run_fixed_nodes.py）
# 5) L7 第 7 层候选集对照（l7_check.py，基准=l7_reference.json 原包原始记录，12/12 逐项全等）
# 前置：pika-elo/ 已由 workflow 从官方 release zip 解出（zip 哈希在 workflow 里先验）。
set -e
cd "$(dirname "$0")"
python3 - <<'EOF'
import hashlib, json, sys
m = json.load(open('match_manifest_nextsp_ladder1536.json'))
targets = [(m['opponent']['binary'], m['opponent']['binary_sha256']),
           (m['opponent']['nnue'], m['opponent']['nnue_sha256']),
           ('nextsp-s7-net.bin',
            m['arms']['COMBO44']['extra_files_sha256']['nextsp-s7-net.bin'])]
for path, want in targets:
    got = hashlib.sha256(open(path, 'rb').read()).hexdigest()
    print(('HASH OK ' if got == want else 'HASH FAIL ') + path + ' ' + got)
    if got != want: sys.exit(1)
EOF
rm -f _csearch.so
python3 run_pinned.py | tee pinned.log
grep -q 'PINNED OK' pinned.log
python3 run_pinned.py --smoke pinned-positions.json --out smoke-out.json
python3 - <<'EOF'
import json, sys
ref = {r['fen']: r['move'] for r in json.load(open('pinned-smoke-reference.json'))}
mine = {r['fen']: r['move'] for r in json.load(open('smoke-out.json'))}
bad = [f for f in ref if ref[f] != mine.get(f)]
print(f"{len(ref)-len(bad)}/{len(ref)} moves identical")
sys.exit(1 if bad else 0)
EOF
MODE=attest MANIFEST=match_manifest_nextsp_ladder1536.json python3 run_fixed_nodes.py | tee attest.log
grep -q 'ATTEST-ONLY OK' attest.log
python3 l7_check.py | tee l7.log
grep -q 'L7 OK 12/12' l7.log
echo 'POOL ENV GATE PASS'
