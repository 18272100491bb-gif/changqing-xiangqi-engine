#!/usr/bin/env python3
"""生成第三十五轮修复对照赛清单 match_manifest_r35_fix.json。

v5.29（qsearch 死剪枝修复）vs v5.16r 对照，双臂同口径定版构造
（depth=6, time_limit=6.0, tt_mode='flat', mate_scan=True），
对手阶段4 模拟 T=120，配对开局+配对种子，每臂每色 50 局。

预注册判据（动手前定死）：pooled 得分率差（FIX − CTL）≥ +5 点，
且执红、执黑单向差均 ≥ −5 点（防单向塌方），且探针坏手数
≤ 对照同轮探针数——全过则 v5.29 并入候选基线；任一不过则毙。
指纹协议与剂量清单一致（depth=5、time_limit=None、mate_scan=False、
use_book=False，3 固定局面节点数）。
"""
import hashlib, json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import engine_v516r as e516
import engine_v529 as e529
from gen_manifest_r35 import POSITIONS, FP_DEPTH

KW = {'depth': 6, 'time_limit': 6.0, 'tt_mode': 'flat', 'mate_scan': True}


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
    arms = {}
    for name, mod, fname in (('CTL', e516, 'engine_v516r.py'),
                             ('FIX', e529, 'engine_v529.py')):
        arms[name] = {'engine_module': fname[:-3],
                      'engine_file_sha256': sha256_of(
                          os.path.join(BASE, fname)),
                      'kwargs': dict(KW),
                      'fingerprint': fingerprint(mod)}
        print(name, 'fp', arms[name]['fingerprint']['nodes'])
    manifest = {
        'match_id': 'fix-r35',
        'description': 'qsearch 死剪枝修复对照赛：v5.29 vs v5.16r，'
                       '定版构造 depth6/6s，每臂每色 50 局。',
        'opponent': {'temp': 120.0, 'multipv': 8, 'depth': 10},
        'seed_base': 20261218,
        'games_per_arm_color': 50,
        'criterion': {
            'metric': 'pooled score rate (W + D/2), FIX minus CTL, '
                      'percentage points',
            'diff_min_points': 5.0,
            'reading': 'pooled diff >= +5 AND red diff >= -5 AND black '
                       'diff >= -5 AND probe bad picks <= control '
                       'same-round probe -> v5.29 merges as candidate '
                       'baseline; otherwise killed. Pre-registered.'},
        'arms': arms,
    }
    out = os.path.join(BASE, 'match_manifest_r35_fix.json')
    with open(out, 'w') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print('wrote', out)


if __name__ == '__main__':
    main()
