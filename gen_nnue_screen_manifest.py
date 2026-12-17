#!/usr/bin/env python3
"""生成快筛清单。真权重到了只跑这一条:
  python3 gen_nnue_screen_manifest.py --weights small-net1.bin
它会算哈希、现测两臂指纹(默认臂不对就停)、把判据写进清单。
--smoke 生成同引擎镜像冒烟清单(两臂都是默认,小节点)。
"""
import argparse, hashlib, json, os, sys
BASE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, BASE)
import cengine as ev

POS = ["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
       "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w",
       "rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w"]
CTL_FP = [85393, 37806, 108504]
CRITERION = (
    '400 局配对快筛(200 条开局 x 网络执红/执黑各一局,双方同固定节点 '
    '3,024,896/手 = 默认预算的一半,开局书关)。判据先写死:网络得分率'
    '点估计 >=52% 且按对重抽样的 bootstrap 95% CI 下界 >45%,算'
    '「值得上 1,200 局晋升门」;任一不过就不上,先回去改网络。胜/和/负'
    '分开报,分红黑。固定节点口径藏速度账:网络全量重算累加器,同墙钟'
    '下节点更少,遥测里的实测 NPS 必须和成绩一起报,晋升门若按固定'
    '节点打,结论只能说「同节点更强」,不能说「同时间更强」。')

def sha(p):
    h = hashlib.sha256(); h.update(open(p,'rb').read()); return h.hexdigest()

def fingerprint(kwargs):
    nodes = []
    for fen in POS:
        board, turn = ev.parse_fen(fen)
        kw = dict(kwargs); kw.update(depth=5, time_limit=None, mate_scan=False, use_book=False)
        e = ev.Engine(**kw); e.best_move(board, turn); nodes.append(e.last_stats['nodes'])
    return nodes

p = argparse.ArgumentParser()
p.add_argument('--weights', default='small-net1.bin')
p.add_argument('--smoke', action='store_true')
p.add_argument('--placeholder-smoke', action='store_true')
p.add_argument('--nodes', type=int, default=None)
p.add_argument('--pairs', type=int, default=None)
a = p.parse_args()

common = dict(depth=99, time_limit=None, tt_mode='flat', mate_scan=True,
              use_book=False, node_budget=6049792, tmfix=True, qsfix=True,
              lazyeval=False)
ctl = dict(common)
if a.smoke:
    nn = dict(common); nodes, pairs, mid, prefix = 20000, 5, 'r41-nnue-screen-smoke-mirror', 'gnnsmoke'
    out = 'nnue_screen_smoke_manifest.json'
elif a.placeholder_smoke:
    nn = dict(common, nnue=True, nnue_weights='nnue_placeholder.bin')
    nodes, pairs, mid, prefix = 20000, 2, 'r41-nnue-placeholder-smoke', 'gnnph'
    out = 'nnue_placeholder_smoke_manifest.json'
else:
    nn = dict(common, nnue=True, nnue_weights=a.weights)
    nodes, pairs, mid, prefix = 3024896, 200, 'r41-nnue-screen1', 'gnn1'
    out = 'nnue_screen_manifest.json'
if a.nodes: nodes = a.nodes
if a.pairs: pairs = a.pairs

files = ['csearch.c','nnue.c','eval_c.c','eval_tables.h','cboard.c',
         'zobrist_tables.h','cengine.py','run_nnue_screen.py',
         'nnue_screen_openings.json','match_runner.py','engine_v516r.py']
if nn.get('nnue'): files.append(nn['nnue_weights'])
for f in files:
    if not os.path.exists(os.path.join(BASE,f)): sys.exit(f'missing {f}')
fp_ctl, fp_nn = fingerprint(ctl), fingerprint(nn)
print('CTL fingerprint', fp_ctl); print('NN  fingerprint', fp_nn)
if fp_ctl != CTL_FP: sys.exit(f'CTL fingerprint {fp_ctl} != {CTL_FP}; refusing to write manifest')
if nn.get('nnue') and fp_nn == CTL_FP: sys.exit('NN fingerprint == CTL; switch not wired? refusing')
man = {'match_id': mid, 'file_prefix': prefix, 'criterion': CRITERION,
       'pairs': pairs, 'node_budget': nodes,
       'openings_file': 'nnue_screen_openings.json',
       'files_sha256': {f: sha(os.path.join(BASE,f)) for f in files},
       'arms': {k: {'kwargs': kw, 'fingerprint': {'depth':5,'positions':POS,'nodes':fp}}
                for k,kw,fp in (('NN',nn,fp_nn),('CTL',ctl,fp_ctl))}}
json.dump(man, open(os.path.join(BASE,out),'w'), ensure_ascii=False, indent=1)
print('wrote', out, f'pairs={pairs} nodes={nodes}')
