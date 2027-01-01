#!/usr/bin/env python3
"""第三十七轮线 2 判据 (a)：tmfix 开启下固定深度逐位等价回归。

与 csearch_check.part_a 同案例集合同协议（census 33 + 标定前 200，
depth 5/6、mate_scan 开/关，共 499 组），C 臂换成 tmfix=True。
固定深度、关时钟下 tmfix 三处改动（预算比例/软停止/半截迭代回收）
均不应触发——任一局面 move/score/nodes/根统计与 Python 不等即失败。
用法: python3 check_a_tmfix37.py
"""
import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as py
import cengine as ce
import census as cen

ROOT_KEYS = ('root_tie_group', 'root_rechecked', 'root_deepened',
             'root_recheck_aborted', 'root_band', 'mate_scan_worst')


def main():
    cases = []
    for c in cen.suite():
        cases.append((f"census-{c['tag']}", c['board'], c['side']))
    pos = json.load(open(os.path.join(BASE, 'calib-positions.json')))
    for i, p in enumerate(pos[:200]):
        b, sd = py.parse_fen(p['fen'])
        cases.append((f'calib-{i}', b, sd))
    fails = []
    n_cmp = 0
    for depth, scan in ((5, False), (5, True), (6, True)):
        for tag, board, side in cases:
            if depth == 6 and tag.startswith('calib'):
                continue
            pe = py.Engine(depth=depth, time_limit=None, use_book=False,
                           tt_mode='flat', mate_scan=scan)
            pm, pv = pe.best_move(list(board), side)
            cg = ce.Engine(depth=depth, time_limit=None, use_book=False,
                           tt_mode='flat', mate_scan=scan, tmfix=True)
            cm, cv = cg.best_move(list(board), side)
            n_cmp += 1
            if pm != cm or pv != cv:
                fails.append(f'd{depth} scan={scan} {tag}: move/score '
                             f'py={pm}/{pv} c={cm}/{cv}')
                continue
            for k in ('completed_depth', 'nodes') + ROOT_KEYS:
                a, b = pe.last_stats.get(k), cg.last_stats.get(k)
                if k in ROOT_KEYS and a is None and b is None:
                    continue
                if a != b:
                    fails.append(f'd{depth} scan={scan} {tag}: {k} '
                                 f'py={a} c={b}')
    print(f'A-tmfix: {n_cmp} 组对拍, fails={len(fails)}')
    for f in fails[:20]:
        print('  FAIL', f)
    out = {'comparisons': n_cmp, 'fails': len(fails),
           'gate_pass': len(fails) == 0}
    with open(os.path.join(BASE, 'check_a_tmfix37-result.json'), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    sys.exit(0 if out['gate_pass'] else 1)


if __name__ == '__main__':
    main()
