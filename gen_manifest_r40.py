#!/usr/bin/env python3
"""生成第四十轮正式配对赛清单 match_manifest_r40.json。

三臂同场对阶段 4 模拟（T=120/MultiPV=8/depth=10），每臂每色 600 局
（单臂 pooled 1,200，共 3,600 局），全程 GitHub Actions 单池。
预注册见 refit-align-r40.md 第五节（主代理定稿口径）：
- A 现行默认（QSNB 口径，cengine 本体）；
- B 拟合权重 + 不对齐阈值（cengine_fit，r40_variants/_csearch_fit.so）；
- C 拟合权重 + 对齐阈值（cengine_fitalign，k=1.288 对齐集；
  qsfix +150 按预注册刻意不换算）。
判据写死：主判据 C 对 A 配对得分差 >= +2.0 且 95%CI 下界 > -1.0 →
拟合+对齐成立，进默认翻转评估；副判据 C 对 B（隔离对齐贡献）、
B 对 A（隔离拟合贡献）照配对差 + CI 如实报。

口径硬约束（逐项写死）：三臂 kwargs 全显式同口径——depth=99、
time_limit=None、tt_mode='flat'、mate_scan=True、use_book=True、
tmfix=True、qsfix=True、lazyeval=False、node_budget=6,049,792，
且逐臂登记 max_nodes=6,049,792（NB 口径统一）。指纹逐臂用各自
kwargs 生成（第 40 轮修复法，与 run_match_r35.py attest 同法）。
seed_base 本轮独立 20261240，同 seed 配对（同色同开局同对手种子）。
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
NODE_BUDGET = 6049792

KWARGS = {'depth': 99, 'time_limit': None, 'tt_mode': 'flat',
          'mate_scan': True, 'use_book': True,
          'node_budget': NODE_BUDGET,
          'tmfix': True, 'qsfix': True, 'lazyeval': False}

A_EXTRA = ('csearch.c', 'cboard.c', 'eval_c.c', 'eval_tables.h',
           'zobrist_tables.h')
B_EXTRA = ('cengine_fitbase.py', 'r40_variants/csearch_fit.c',
           'r40_variants/eval_c_fit.c', 'r40_variants/eval_tables.h',
           'cboard.c', 'zobrist_tables.h')
C_EXTRA = ('cengine_fitbase.py', 'r40_variants/csearch_fitalign.c',
           'r40_variants/eval_c_fit.c', 'r40_variants/eval_tables.h',
           'cboard.c', 'zobrist_tables.h')


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def fingerprint(mod, kwargs):
    # 第 40 轮修复法：探针用臂自己的 kwargs 构建，只覆写固定协议
    # 四项，与 run_match_r35.py 的 attest 探针同法。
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


def carm(module, extra_files):
    mod = importlib.import_module(module)
    return {'engine_module': module,
            'engine_file_sha256': sha256_of(
                os.path.join(BASE, module + '.py')),
            'kwargs': dict(KWARGS),
            'fingerprint': fingerprint(mod, KWARGS),
            'extra_files_sha256': {
                rel: sha256_of(os.path.join(BASE, rel))
                for rel in extra_files},
            'max_nodes': NODE_BUDGET}


def main():
    m = {'match_id': 'r40-refit', 'file_prefix': 'g40',
         'criterion': '第四十轮拟合候选臂正式配对赛（预注册，'
                      'refit-align-r40.md 第五节定稿）：三臂同场对'
                      '阶段 4 模拟（T=120/MultiPV=8/depth=10），每臂'
                      '每色 600 局（单臂 pooled 1,200，共 3,600 局），'
                      '全程 GitHub Actions 单池不跨池切分，同 seed '
                      '配对。主判据：C（拟合+对齐）对 A（现行默认 '
                      'QSNB）配对得分差 >= +2.0 且 95%CI 下界 > -1.0 '
                      '→ 拟合+对齐成立，进默认翻转评估。副判据：C 对 '
                      'B（拟合+不对齐）隔离对齐贡献、B 对 A 隔离拟合'
                      '贡献，照配对差 + 95%CI 如实报；预注册建议稿'
                      '附则：C 对 B 配对差 CI 整体 < 0 → 对齐判有害；'
                      'C 不过线且 B 对 A 过主判据同线 → 只采纳拟合、'
                      '对齐另查。三臂 node_budget/max_nodes 统一显式'
                      '登记 6,049,792；指纹逐臂登记（第 40 轮修复法）。',
         'opponent': {'temp': 120.0, 'multipv': 8, 'depth': 10},
         'seed_base': 20261240,
         'arms': {'A': carm('cengine', A_EXTRA),
                  'B': carm('cengine_fit', B_EXTRA),
                  'C': carm('cengine_fitalign', C_EXTRA)}}
    with open(os.path.join(BASE, 'match_manifest_r40.json'), 'w') as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    print('wrote match_manifest_r40.json')
    for name, spec in m['arms'].items():
        print(name, spec['engine_module'], 'fingerprint',
              spec['fingerprint']['nodes'], 'max_nodes',
              spec.get('max_nodes'))


if __name__ == '__main__':
    main()
