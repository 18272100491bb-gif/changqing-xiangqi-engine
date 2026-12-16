#!/usr/bin/env python3
"""生成第三十六轮线 4 比赛清单 match_manifest_r36_c.json。

三臂（同轮、同对手口径 阶段4 T=120、配对开局/种子公式沿运行器）：
  C6   = cengine（C 搜索移植），depth=99 解限、6 秒——主臂；
  PY6  = engine_v516r，depth=99 解限、6 秒——同轮对照（400 局口径：
         红黑各 200）；
  PY24 = engine_v516r，depth=99 解限、24 秒——锚点（红黑各 100）。
C 臂除引擎文件哈希外，构建源（csearch.c/cboard.c/eval_c.c/
eval_tables.h/zobrist_tables.h）以 extra_files_sha256 一并验明
正身；指纹按运行器协议（depth=5、关时钟、关 scan/book）逐臂实测。
判读（预注册）：C6 对 PY6 的得分率差 95%CI 下界 > -2 点视为移植
无强度损失（等价门已证逐位一致，差异只应来自时间层）；同时报
C6 对 PY24 的差距作算力锚点参照。胜/和/负分开报。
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


def arm(module, time_limit, extra=False):
    mod = importlib.import_module(module)
    spec = {'engine_module': module,
            'engine_file_sha256': sha256_of(
                os.path.join(BASE, module + '.py')),
            'kwargs': {'depth': 99, 'time_limit': time_limit,
                       'tt_mode': 'flat', 'mate_scan': True,
                       'use_book': True},
            'fingerprint': fingerprint(mod)}
    if extra:
        spec['extra_files_sha256'] = {
            rel: sha256_of(os.path.join(BASE, rel)) for rel in C_EXTRA}
    return spec


def main():
    manifest = {
        'match_id': 'r36-cmatch',
        'file_prefix': 'cmatch36',
        'criterion': 'C6(cengine C 移植, 6s) 对 PY6(v5.16r Python, 6s) '
                     '红黑各 200 局；PY24 红黑各 100 局作算力锚点。'
                     '预注册判读：C6-PY6 得分率差 95%CI 下界 > -2 点 '
                     '= 移植无强度损失。',
        'opponent': {'temp': 120.0, 'multipv': 8, 'depth': 10},
        'seed_base': 20261219,
        'arms': {
            'C6': arm('cengine', 6.0, extra=True),
            'PY6': arm('engine_v516r', 6.0),
            'PY24': arm('engine_v516r', 24.0),
        },
    }
    out = os.path.join(BASE, 'match_manifest_r36_c.json')
    with open(out, 'w') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print('wrote', out)
    for name, spec in manifest['arms'].items():
        print(name, 'fp nodes', spec['fingerprint']['nodes'])


if __name__ == '__main__':
    main()
