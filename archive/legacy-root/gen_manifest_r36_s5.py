#!/usr/bin/env python3
"""生成第三十六轮阶段 5 挑战赛清单 match_manifest_r36_s5.json。

对手口径外推（报告记档）：现有标定阶梯为应用层 softmax 模拟
（MultiPV=8、depth 10）：lv2 T=220（≈Elo 1530）、lv3 T=170
（≈1650）、lv4 T=120（≈1770）——T 每阶段 -50、Elo 每阶段约 +120。
代码/标定中没有 lv5 的既有定义，按阶梯外推 lv5 = T=70（≈Elo
1890）。温度越低对手越接近全强 Pikafish 的首选招。

单臂 CS5 = cengine（C 搜索移植），depth=99 解限、6 秒、mate_scan
开、开局库开；红黑各 50 局、配对开局（运行器 OPENINGS 轮换＋同
idx 种子口径）。判据沿老规矩：逐色纯胜率 >70% 才算过阶段，
胜/和/负分开。启动前置：等价门全过 + 遥测门过 + C@6s 对
Python@6s 验证赛得分率差 >= -2 点（平台成立）。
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


def main():
    mod = importlib.import_module('cengine')
    manifest = {
        'match_id': 'r36-stage5',
        'file_prefix': 's5match36',
        'criterion': '阶段5挑战（对手 T=70 外推档，阶梯 220/170/120 '
                     '每阶段 -50）：C 版执红、执黑各 50 局，逐色纯胜率 '
                     '>70% 才算过阶段；胜/和/负分开报。',
        'opponent': {'temp': 70.0, 'multipv': 8, 'depth': 10},
        'seed_base': 20261220,
        'arms': {
            'CS5': {
                'engine_module': 'cengine',
                'engine_file_sha256': sha256_of(
                    os.path.join(BASE, 'cengine.py')),
                'kwargs': {'depth': 99, 'time_limit': 6.0,
                           'tt_mode': 'flat', 'mate_scan': True,
                           'use_book': True},
                'fingerprint': fingerprint(mod),
                'extra_files_sha256': {
                    rel: sha256_of(os.path.join(BASE, rel))
                    for rel in C_EXTRA},
            },
        },
    }
    out = os.path.join(BASE, 'match_manifest_r36_s5.json')
    with open(out, 'w') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print('wrote', out, 'fp', manifest['arms']['CS5']['fingerprint']['nodes'])


if __name__ == '__main__':
    main()
