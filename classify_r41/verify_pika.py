#!/usr/bin/env python3
"""预检门:云上皮卡鱼(钉commit f1b2208+验哈希网络)对24个本机冒烟局面
必须逐字一致(cp/mate/正招/PV)。不一致整场不许开跑——换了老师的标签
跟以前的没法比,跑完才发现更贵。"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_root_recheck import PFish
ref = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pika-verify.json')))
pf = PFish(); bad = 0
for fen, want in ref.items():
    got = pf.eval(fen)
    ok = got == want
    bad += not ok
    print('OK' if ok else f'FAIL {fen} got={got} want={want}', flush=True)
pf.send('quit')
sys.exit(1 if bad else 0)
