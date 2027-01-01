#!/usr/bin/env python3
"""生成第三十七轮三份验明正身清单。

- match_manifest_r37_tm.json（线 2 无回归小样）：TMBASE vs TMFIX，
  同打阶段 4（T=120），每色 50 局。判据：得分率差 ≥ −2。
- match_manifest_r37_sw.json（线 3 旧开关复测）：CBASE / QS / LZ /
  NB 四臂同场，每色 50 局。判据：各开关对 CBASE 的 pooled 得分率
  差 ≥ +3 才晋级。NB 臂为固定节点口径（max_nodes=6,049,792，
  第三十六轮阶段 5 遥测中位数），time_limit=None。
- match_manifest_r37_t95.json（线 4 标定）：C95 = C 基线 @6s 对
  T=95 对手，红黑各 150 局，只测绘不作门（Altare 上跑）。
指纹协议与运行器一致（depth=5、关时钟、关 scan/book、新实例），
C 臂构建源以 extra_files_sha256 验明正身。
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
          'tmfix': False, 'qsfix': False, 'lazyeval': False}
    kw.update(extra)
    return kw


def dump(name, manifest):
    with open(os.path.join(BASE, name), 'w') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print('wrote', name)


def main():
    tm = {'match_id': 'r37-tm', 'file_prefix': 'tm37',
          'criterion': '线2无回归小样：TMFIX 对 TMBASE 同打阶段4，'
                       '每色50局，得分率差>=-2 视为无回归。',
          'opponent': {'temp': 120.0, 'multipv': 8, 'depth': 10},
          'seed_base': 20261221,
          'arms': {'TMBASE': carm(base_kwargs()),
                   'TMFIX': carm(base_kwargs(tmfix=True))}}
    dump('match_manifest_r37_tm.json', tm)

    nb_kw = base_kwargs()
    nb_kw['time_limit'] = None
    sw = {'match_id': 'r37-sw', 'file_prefix': 'sw37',
          'criterion': '线3旧开关复测：QS/LZ/NB 对 CBASE，每色50局，'
                       'pooled 得分率差>=+3 才晋级，不过即毙。',
          'opponent': {'temp': 120.0, 'multipv': 8, 'depth': 10},
          'seed_base': 20261222,
          'arms': {'CBASE': carm(base_kwargs()),
                   'QS': carm(base_kwargs(qsfix=True)),
                   'LZ': carm(base_kwargs(lazyeval=True)),
                   'NB': carm(nb_kw, max_nodes=NODE_BUDGET)}}
    dump('match_manifest_r37_sw.json', sw)

    t95 = {'match_id': 'r37-t95', 'file_prefix': 't95',
           'criterion': '线4标定：C 基线@6s 对 T=95，红黑各150局，'
                        '只报得分率/纯胜率，不作门。',
           'opponent': {'temp': 95.0, 'multipv': 8, 'depth': 10},
           'seed_base': 20261223,
           'arms': {'C95': carm(base_kwargs())}}
    dump('match_manifest_r37_t95.json', t95)


if __name__ == '__main__':
    main()
