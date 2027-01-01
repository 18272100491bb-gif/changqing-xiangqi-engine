#!/usr/bin/env python3
"""第三十九轮第 0 关速度探针（预注册写死口径）。

每分片开赛前单独跑：开局局面（清单指纹首局面）、max_nodes=1,000,000
固定节点搜索计时，得该分片 NPS，落盘 probe-<prefix>-<ARM>-<COLOR>-
shard<si>of<st>.json 供聚合按同臂同色中位数 75% 线判坏块。

探针构造：沿臂 kwargs 的搜索语义（tt_mode/qsfix/lazyeval/tmfix），
但 time_limit=None、node_budget=0、mate_scan=False、use_book=False
（纯固定节点计时，不许时钟/节点预算/开局库污染测速）；热身一遍后
计正式一遍，避免冷启动误杀好机。

用法：ARM=<臂> COLOR=red|black SHARD_INDEX=<i> SHARD_TOTAL=<n>
     MANIFEST=<json> python3 probe_speed_r39.py
"""
import importlib, json, os, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.environ.get('MANIFEST', 'match_manifest_r39_g0.json')
ARM = os.environ.get('ARM', '')
COLOR = os.environ.get('COLOR', 'red')
SI = int(os.environ.get('SHARD_INDEX', '0'))
ST = int(os.environ.get('SHARD_TOTAL', '1'))

with open(os.path.join(BASE, MANIFEST_PATH)) as f:
    MANIFEST = json.load(f)
if ARM not in MANIFEST['arms']:
    print(f'HARD ERROR: arm {ARM!r} not in manifest. Refusing.', flush=True)
    sys.exit(3)
SPEC = MANIFEST['arms'][ARM]
PREFIX = MANIFEST.get('file_prefix', 'g39')
PROBE_NODES = 1_000_000

ev = importlib.import_module(SPEC['engine_module'])
kw = dict(SPEC['kwargs'])
kw.update({'time_limit': None, 'node_budget': 0,
           'mate_scan': False, 'use_book': False})
fen = SPEC['fingerprint']['positions'][0]
board, turn = ev.parse_fen(fen)

runs = []
for _ in range(2):
    eng = ev.Engine(**kw)
    t0 = time.time()
    eng.best_move(board, turn, max_nodes=PROBE_NODES)
    dt = time.time() - t0
    nodes = eng.last_stats['nodes']
    runs.append({'nodes': nodes, 'seconds': round(dt, 3),
                 'nps': round(nodes / dt) if dt > 0 else None})
res = {'arm': ARM, 'color': COLOR, 'shard_index': SI, 'shard_total': ST,
       'manifest_id': MANIFEST['match_id'], 'probe_nodes_target': PROBE_NODES,
       'position': fen, 'warmup': runs[0], 'measured': runs[1],
       'nps': runs[1]['nps']}
fn = os.path.join(
    BASE, f'probe-{PREFIX}-{ARM}-{COLOR}-shard{SI}of{ST}.json')
tmp = fn + f'.tmp{os.getpid()}'
with open(tmp, 'w') as f:
    json.dump(res, f, ensure_ascii=False)
os.replace(tmp, fn)
print(f'PROBE {ARM} {COLOR} shard{SI}/{ST}: nodes={runs[1]["nodes"]} '
      f'sec={runs[1]["seconds"]} nps={runs[1]["nps"]}', flush=True)
