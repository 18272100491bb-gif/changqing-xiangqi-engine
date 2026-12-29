#!/usr/bin/env python3
"""Runloft 探针纯速度测:固定局面(清单指纹第 1 个局面)、NEW 臂口径,
node_budget 临时改 1,000,000、关书、关 mate_scan、depth=99,对 best_move
墙钟计时,读 last_stats.nodes 算节点/秒。结果写 speed-probe.json 并打印。
这只是定节点计时,不下任何棋力结论。"""
import importlib, json, os, time

BASE = os.path.dirname(os.path.abspath(__file__))
MAN = json.load(open(os.path.join(BASE, 'match_manifest_probe100k.json')))
ev = importlib.import_module(MAN['engine_module'])
spec = MAN['arms']['NEW']
fen = spec['fingerprint']['positions'][0]
k = dict(spec['kwargs'])
k.update(depth=99, time_limit=None, mate_scan=False, use_book=False,
         black_book=False, black_book_path=None, red_book=False,
         node_budget=1000000)
eng = ev.Engine(**k)
board, turn = ev.parse_fen(fen)
t0 = time.perf_counter()
mv = eng.best_move(board, turn)
dt = time.perf_counter() - t0
nodes = eng.last_stats['nodes']
out = {'fen': fen, 'move': mv, 'nodes': nodes, 'seconds': round(dt, 3),
       'nps': round(nodes / dt) if dt > 0 else None,
       'node_budget_override': 1000000,
       'note': 'single cold run on fingerprint position 0, books off'}
json.dump(out, open(os.path.join(BASE, 'speed-probe.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False))
