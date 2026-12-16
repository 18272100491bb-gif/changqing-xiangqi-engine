#!/usr/bin/env python3
"""生成第三十八轮线 1 验明正身清单 match_manifest_r38_sw.json。

六臂同场（CTL/QS/LZ/NB/QSNB/LZNB），全部臂 kwargs 显式 tmfix=True
（第三十七轮 tmfix 已采纳，本轮基线口径）；QS=qsfix=True，
LZ=lazyeval=True，NB 系臂 time_limit=None + 清单 max_nodes=6,049,792
（沿 r37 写死值）。对手阶段 4 模拟 T=120/MultiPV=8/depth=10。
指纹/attest 协议与 r37 完全一致（cengine + C_EXTRA sha256）。
"""
import hashlib, importlib, json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')

POSITIONS = [
    'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w',
    'r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w',
]
FP_DEPTH = 5
C_EXTRA = ('csearch.c', 'cboard.c', 'eval_c.c', 'eval_tables.h',
           'zobrist_tables.h')
NODE_BUDGET = 6049792


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def fingerprint(mod):
    nodes = []
    for fen in POSITIONS:
        board, turn = mod.parse_fen(fen)
        e = mod.Engine(depth=FP_DEPTH, time_limit=None, tt_mode='flat',
                       mate_scan=False, use_book=False)
        e.best_move(board, turn)
        nodes.append(e.last_stats['nodes'])
    return {'depth': FP_DEPTH, 'positions': POSITIONS, 'nodes': nodes}


def carm(kwargs, max_nodes=None):
    mod = importlib.import_module('cengine')
    spec = {'engine_module': 'cengine',
            'engine_file_sha256': sha256_of(
                os.path.join(BASE, 'cengine.py')),
            'kwargs': kwargs,
            'fingerprint': fingerprint(mod),
            'extra_files_sha256': {
                rel: sha256_of(os.path.join(BASE, rel)) for rel in C_EXTRA}}
    if max_nodes:
        spec['max_nodes'] = max_nodes
    return spec


def base_kwargs(**extra):
    kw = {'depth': 99, 'time_limit': 6.0, 'tt_mode': 'flat',
          'mate_scan': True, 'use_book': True,
          'tmfix': True, 'qsfix': False, 'lazyeval': False}
    kw.update(extra)
    return kw


def nb_kwargs(**extra):
    kw = base_kwargs(**extra)
    kw['time_limit'] = None
    return kw


def main():
    sw = {'match_id': 'r38-sw', 'file_prefix': 'sw38',
          'criterion': '第三十八轮线1三开关扩样与组合：六臂同场，每臂每色'
                       '200局；tmfix 已采纳、全臂开启（kwargs 显式 '
                       'tmfix=True）为本轮基线口径。采纳判据：对 CTL 的 '
                       'pooled 配对差>=+3 且 95%CI 下界>-2；组合臂'
                       '（QSNB/LZNB）点估计还须严格大于其两个单件臂。',
          'opponent': {'temp': 120.0, 'multipv': 8, 'depth': 10},
          'seed_base': 20261231,
          'arms': {'CTL': carm(base_kwargs()),
                   'QS': carm(base_kwargs(qsfix=True)),
                   'LZ': carm(base_kwargs(lazyeval=True)),
                   'NB': carm(nb_kwargs(), max_nodes=NODE_BUDGET),
                   'QSNB': carm(nb_kwargs(qsfix=True),
                                max_nodes=NODE_BUDGET),
                   'LZNB': carm(nb_kwargs(lazyeval=True),
                                max_nodes=NODE_BUDGET)}}
    with open(os.path.join(BASE, 'match_manifest_r38_sw.json'), 'w') as f:
        json.dump(sw, f, ensure_ascii=False, indent=1)
    print('wrote match_manifest_r38_sw.json')


if __name__ == '__main__':
    main()
