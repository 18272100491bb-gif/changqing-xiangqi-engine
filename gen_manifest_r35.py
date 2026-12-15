#!/usr/bin/env python3
"""生成第三十五轮预注册清单 match_manifest_r35.json。

剂量实测设计：双臂同为 v5.16r 定版构造（tt_mode='flat', mate_scan=True），
唯一变量是算力——A6 解除深度上限（depth=99 哨兵）、每步 6 秒；
B24 同样解除上限、每步 24 秒。指纹协议：清单内 3 个固定基准局面，
新实例 Engine(depth=5, time_limit=None, tt_mode='flat',
mate_scan=False, use_book=False) 跑 best_move，记录 nodes。
Zobrist 固定种子，节点数跨进程/解释器确定。
"""
import hashlib, json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import engine_v516r as ev

POSITIONS = [
    '2b1ka3/3Ran3/2n1b4/p1CCp1p1p/9/2P1P4/6P1P/4K4/3r2r2/5cB1c w',
    '2bakab2/9/2n3n1r/p1p1p1p1p/9/2P5r/P2cP2c1/B1NRC3N/2C1A4/4KAB1R b',
    'C3kabr1/4a4/2n6/p3p3p/2P1C1pn1/3r1c3/P3P3P/N8/4AR2N/R1B1KAB2 b',
]
FP_DEPTH = 5


def fingerprint(mod):
    nodes = []
    for fen in POSITIONS:
        board, turn = mod.parse_fen(fen)
        e = mod.Engine(depth=FP_DEPTH, time_limit=None, tt_mode='flat',
                       mate_scan=False, use_book=False)
        e.best_move(board, turn)
        nodes.append(e.last_stats['nodes'])
    return {'depth': FP_DEPTH, 'positions': POSITIONS, 'nodes': nodes}


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    fp = fingerprint(ev)
    digest = sha256_of(os.path.join(BASE, 'engine_v516r.py'))
    base_kwargs = {'depth': 99, 'time_limit': 6.0, 'tt_mode': 'flat',
                   'mate_scan': True}
    arms = {}
    for name, tl in (('A6', 6.0), ('B24', 24.0)):
        kw = dict(base_kwargs, time_limit=tl)
        arms[name] = {'engine_module': 'engine_v516r',
                      'engine_file_sha256': digest,
                      'kwargs': kw,
                      'fingerprint': fp}
    manifest = {
        'match_id': 'dose-r35',
        'description': '算力剂量实测：v5.16r 对 v5.16r，唯一变量每步时限 '
                       '6s vs 24s，双臂均解除深度上限（depth=99 哨兵）。',
        'opponent': {'temp': 120.0, 'multipv': 8, 'depth': 10},
        'seed_base': 20261217,
        'games_per_arm_color': 100,
        'criterion': {
            'metric': 'pooled score rate (W + D/2), B24 minus A6, '
                      'percentage points',
            'diff_min_points': 5.0,
            'reading': 'diff >= +5 -> C full hot-loop port justified on '
                       'strength; diff < +5 -> not justified. '
                       'Pre-registered before any game; do not bend.'},
        'arms': arms,
    }
    out = os.path.join(BASE, 'match_manifest_r35.json')
    with open(out, 'w') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print('wrote', out)
    print('sha256', digest)
    print('fingerprint nodes', fp['nodes'])


if __name__ == '__main__':
    main()
