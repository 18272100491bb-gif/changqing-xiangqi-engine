#!/usr/bin/env python3
"""生成第三十九轮第 0 关验明正身清单 match_manifest_r39_g0.json。

四臂同场：UNION（现默认并集）/ CTL（旧对照）/ QSNB / LZ，对手阶段 4
模拟 T=120/MultiPV=8/depth=10，seed_base 本轮独立（20261239）。
判据见 round39-prereg.md（分层：对 CTL 优越性、对 QSNB/LZ 非劣）。

口径硬约束（第三十八轮默认化留下的坑，逐项写死、防 attest 回读漏检）：
cengine 当前默认 node_budget=6,049,792 非零——时钟口径臂（CTL/LZ）
必须显式 node_budget=0，否则会被默认节点预算静默污染、冒名 r38 时钟
口径。UNION/QSNB 显式 node_budget=6,049,792 且清单登记 max_nodes
同值（运行器逐手传 max_nodes，与 r38 NB 系臂同口径）。
全臂 kwargs 逐项显式（tmfix/qsfix/lazyeval/node_budget/time_limit），
不靠默认值回读蒙混。
指纹逐臂用各自 kwargs 生成（第四十轮修复，见 fingerprint() 注释）；
本文件若再运行会覆盖存档清单，数值与第 39 轮实派清单不同属预期
（存档清单的四臂指纹是旧法的 UNION 默认口径，见主报告第 39 轮段）。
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


def fingerprint(mod, kwargs):
    # 第四十轮修复：指纹必须用臂自己的 kwargs 构建探针引擎，只覆写
    # 固定协议四项（depth/time_limit/mate_scan/use_book），语义开关
    # 取臂登记值——与 run_match_r35.py 的 attest 探针同法。第 39 轮
    # 旧法只传协议字段、开关全走引擎当前默认，四臂指纹同为当时的
    # 默认（UNION）口径 [42533, 25513, 57485]，区分不了臂。
    probe_kwargs = dict(kwargs)
    probe_kwargs.update(depth=FP_DEPTH, time_limit=None,
                        mate_scan=False, use_book=False)
    nodes = []
    for fen in POSITIONS:
        board, turn = mod.parse_fen(fen)
        e = mod.Engine(**probe_kwargs)
        e.best_move(board, turn)
        nodes.append(e.last_stats['nodes'])
    return {'depth': FP_DEPTH, 'positions': POSITIONS, 'nodes': nodes}


def carm(kwargs, max_nodes=None):
    mod = importlib.import_module('cengine')
    spec = {'engine_module': 'cengine',
            'engine_file_sha256': sha256_of(
                os.path.join(BASE, 'cengine.py')),
            'kwargs': kwargs,
            'fingerprint': fingerprint(mod, kwargs),
            'extra_files_sha256': {
                rel: sha256_of(os.path.join(BASE, rel)) for rel in C_EXTRA}}
    if max_nodes:
        spec['max_nodes'] = max_nodes
    return spec


def clock_kwargs(**extra):
    # 时钟口径：time_limit=6.0 且 node_budget 必须显式 0（见文件头）。
    kw = {'depth': 99, 'time_limit': 6.0, 'tt_mode': 'flat',
          'mate_scan': True, 'use_book': True, 'node_budget': 0,
          'tmfix': True, 'qsfix': False, 'lazyeval': False}
    kw.update(extra)
    return kw


def nb_kwargs(**extra):
    kw = {'depth': 99, 'time_limit': None, 'tt_mode': 'flat',
          'mate_scan': True, 'use_book': True,
          'node_budget': NODE_BUDGET,
          'tmfix': True, 'qsfix': False, 'lazyeval': False}
    kw.update(extra)
    return kw


def main():
    g0 = {'match_id': 'r39-g0', 'file_prefix': 'g39',
          'criterion': '第三十九轮第 0 关新默认并集验证赛：四臂同场，'
                       '每臂每色 600 局（pooled 1,200），全程 GitHub '
                       'Actions 单池不跨池切分。分层判据——UNION 对 '
                       'CTL 为优越性检验（配对差 >=+3 且 95%CI 下界 '
                       '>-2）；UNION 对 QSNB、UNION 对 LZ 为非劣检验'
                       '（界值 -3，95%CI 下界 >-3 为非劣成立）；任一'
                       '单件臂对 UNION 显著为负（配对差 95%CI 上界 '
                       '<0）触发默认回退至该单件。时钟臂显式 '
                       'node_budget=0，NB 系臂 max_nodes=6,049,792。'
                       '详见 round39-prereg.md。',
          'opponent': {'temp': 120.0, 'multipv': 8, 'depth': 10},
          'seed_base': 20261239,
          'arms': {
              'UNION': carm(nb_kwargs(qsfix=True, lazyeval=True),
                            max_nodes=NODE_BUDGET),
              'CTL': carm(clock_kwargs()),
              'QSNB': carm(nb_kwargs(qsfix=True),
                           max_nodes=NODE_BUDGET),
              'LZ': carm(clock_kwargs(lazyeval=True))}}
    with open(os.path.join(BASE, 'match_manifest_r39_g0.json'), 'w') as f:
        json.dump(g0, f, ensure_ascii=False, indent=1)
    print('wrote match_manifest_r39_g0.json')
    for name, spec in g0['arms'].items():
        print(name, 'fingerprint', spec['fingerprint']['nodes'],
              'kwargs', spec['kwargs'],
              'max_nodes', spec.get('max_nodes'))


if __name__ == '__main__':
    main()
