#!/usr/bin/env python3
"""生成第三十六轮线 1 预注册清单 match_manifest_r36_anomaly.json。

异常排查：三十四轮 v5.16r 限深 6 口径 pooled 74.12% vs 三十五轮
A6（解限 6 秒）64.75%——同引擎同对手，跨轮差近 10 点，与轮内剂量
曲线（6s→24s +10.25）放在一起看互相矛盾。两种互斥解释：
(H1) 跨轮不可比（对手 RNG 流/配对口径只在轮内可比，r35 附带读数
     已自注不可直接比）——则三臂同轮应呈 限深6 < 6s < 24s 单调；
(H2) 限时模式有缺陷（72% 预算保留、中止迭代全丢弃、软停止 2 倍
     估算）使"限深 6"反而比"解限 6 秒"更会下——则限深 6 臂应
     显著高于解限 6 秒臂。

三臂同轮对照（同清单、同对手 T=120、配对开局+配对种子，种子公式
只依赖 color/idx/temp/seed_base，三臂自动配对）：
- CAP6：v5.16r 定版构造 depth=6, time_limit=6.0
- U6 ：depth=99 哨兵解限, time_limit=6.0（= r35 的 A6 口径）
- U24：depth=99 哨兵解限, time_limit=24.0（= r35 的 B24 口径）
每臂每色 100 局（每臂 200 局）。

预注册判读（动手前定死，不许弯）：
- CAP6 pooled − U6 pooled ≥ +5 点 → 定性限时模式有缺陷（H2）；
  C 移植线必须先在 Python 侧定位缺陷、单独立项修，不许搬进 C。
- CAP6 < U6 < U24（pooled 得分率严格单调递增）→ 定性跨轮漂移
  （H1），剂量结论（算力即棋力）维持。
- 其余形态 → 如实报数＋配对 CI，不予定性，留待下轮。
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
    arms = {}
    for name, kw in (
            ('CAP6', {'depth': 6, 'time_limit': 6.0, 'tt_mode': 'flat',
                      'mate_scan': True}),
            ('U6', {'depth': 99, 'time_limit': 6.0, 'tt_mode': 'flat',
                    'mate_scan': True}),
            ('U24', {'depth': 99, 'time_limit': 24.0, 'tt_mode': 'flat',
                     'mate_scan': True})):
        arms[name] = {'engine_module': 'engine_v516r',
                      'engine_file_sha256': digest,
                      'kwargs': kw,
                      'fingerprint': fp}
    manifest = {
        'match_id': 'anomaly-r36',
        'file_prefix': 'anom36',
        'description': '数字异常排查：同轮三臂 CAP6(限深6/6s 定版) vs '
                       'U6(解限6s) vs U24(解限24s)，同为 v5.16r、阶段4 '
                       '对手 T=120，配对开局+种子，每臂每色 100 局。',
        'opponent': {'temp': 120.0, 'multipv': 8, 'depth': 10},
        'seed_base': 20261218,
        'games_per_arm_color': 100,
        'criterion': {
            'metric': 'pooled score rate (W + D/2) per arm, percentage '
                      'points',
            'defect_rule': 'CAP6 - U6 >= +5 points -> time-mode defect '
                           '(H2): locate in Python first, separate fix, '
                           'never port the defect into C.',
            'drift_rule': 'CAP6 < U6 < U24 strictly monotone -> '
                          'cross-round drift (H1); dose conclusion '
                          '(compute = strength) stands.',
            'reading': 'Pre-registered before any game; do not bend. '
                       'Any other pattern: report numbers + paired CIs, '
                       'no verdict.'},
        'arms': arms,
    }
    out = os.path.join(BASE, 'match_manifest_r36_anomaly.json')
    with open(out, 'w') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print('wrote', out)
    print('sha256', digest)
    print('fingerprint nodes', fp['nodes'])


if __name__ == '__main__':
    main()
