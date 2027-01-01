#!/usr/bin/env python3
"""单核 NPS 探针（本包新增的测量小工具，不是比赛逻辑）。

咱引擎：用天梯清单 COMBO44 臂 kwargs（关书、node_budget 改 2,000,000），
在 4 个指纹局面各搜一次，报总节点/总秒 = 单核 nps。本机与 SCNet 各跑一次
即可比单核速度。皮卡鱼 nps 不走本脚本，见 README 的 UCI 命令。
用法：python3 nps_probe.py [manifest]
"""
import json, os, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

man_path = sys.argv[1] if len(sys.argv) > 1 else 'match_manifest_nextsp_ladder1536.json'
with open(man_path) as f:
    man = json.load(f)
spec = man['arms']['COMBO44']

import cengine as ev

kwargs = dict(spec['kwargs'])
kwargs.update(node_budget=2000000, use_book=False, black_book=False,
              black_book_path=None, red_book=False)
total_nodes = 0
t0 = time.time()
for fen in spec['fingerprint']['positions']:
    board, turn = ev.parse_fen(fen)
    eng = ev.Engine(**kwargs)
    eng.best_move(board, turn)
    total_nodes += eng.last_stats['nodes']
    print(f"{fen[:30]}... nodes={eng.last_stats['nodes']}", flush=True)
dt = time.time() - t0
print(f"ENGINE_NPS total_nodes={total_nodes} seconds={dt:.2f} nps={total_nodes / dt:.0f}")
