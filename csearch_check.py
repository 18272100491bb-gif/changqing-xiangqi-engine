#!/usr/bin/env python3
"""第三十六轮线 3 等价门：C 搜索移植（csearch.c via cengine）对拍
Python 基线 engine_v516r / 插桩 instr36_engine。

A) 固定深度逐位一致（关时钟）：census 33 局面 + 标定集前 200 局面，
   depth 5/6、mate_scan 开/关，逐局面比 move/score/nodes/
   completed_depth/root 统计——任一不等即整门失败。
B) max_nodes 中止确定性：插桩 Python（node_cap）与 C（max_nodes）
   在同检查点同节点数触发中止，比中止后的 move/score/nodes/
   completed/root 复核回滚统计；另验中止后实例状态完好
   （同实例再跑固定深度与新实例全等、输入棋盘未被改动）。
C) 序列等价：回放 3 盘完整对局（review-games-s4.json 前 3 盘），
   每步以比赛同口径 seen 集调用固定 depth 6，比 move/score/nodes
   （验每步清表时机与 seen/重复罚分路径）。

用法: python3 csearch_check.py [A|B|C|all]
"""
import ast, json, os, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as py
import instr36_engine as ins
import cengine as ce
import census as cen

ROOT_KEYS = ('root_tie_group', 'root_rechecked', 'root_deepened',
             'root_recheck_aborted', 'root_band', 'mate_scan_worst')


def cmp_stats(ps, cs, ctx, fails):
    for k in ('completed_depth', 'nodes') + ROOT_KEYS:
        pv, cv = ps.get(k), cs.get(k)
        if k in ROOT_KEYS and pv is None and cv is None:
            continue
        if pv != cv:
            fails.append(f'{ctx}: stats {k} py={pv} c={cv}')


def part_a():
    fails = []
    cases = []
    for c in cen.suite():
        cases.append((f"census-{c['tag']}", c['board'], c['side']))
    pos = json.load(open(os.path.join(BASE, 'calib-positions.json')))
    for i, p in enumerate(pos[:200]):
        b, sd = py.parse_fen(p['fen'])
        cases.append((f'calib-{i}', b, sd))
    n_cmp = 0
    for depth, scan in ((5, False), (5, True), (6, True)):
        for tag, board, side in cases:
            if depth == 6 and tag.startswith('calib'):
                continue
            pe = py.Engine(depth=depth, time_limit=None, use_book=False,
                           tt_mode='flat', mate_scan=scan)
            pm, pv = pe.best_move(list(board), side)
            cg = ce.Engine(depth=depth, time_limit=None, use_book=False,
                           tt_mode='flat', mate_scan=scan)
            cm, cv = cg.best_move(list(board), side)
            n_cmp += 1
            if pm != cm or pv != cv:
                fails.append(f'A d{depth} scan={scan} {tag}: '
                             f'move py={pm} c={cm} score py={pv} c={cv}')
                continue
            cmp_stats(pe.last_stats, cg.last_stats,
                      f'A d{depth} scan={scan} {tag}', fails)
    print(f'A: {n_cmp} 组对拍, fails={len(fails)}')
    for f in fails[:20]:
        print('  FAIL', f)
    return fails


def part_b():
    fails = []
    cases = []
    for c in cen.suite()[:10]:
        cases.append((f"census-{c['tag']}", c['board'], c['side']))
    caps = (2048, 20000, 100000, 400000)
    n_cmp = 0
    for tag, board, side in cases:
        for cap in caps:
            snap = list(board)
            pe = ins.Engine(depth=99, time_limit=None, use_book=False,
                            tt_mode='flat', mate_scan=True)
            pe.node_cap = cap
            pm, pv = pe.best_move(list(board), side)
            cg = ce.Engine(depth=99, time_limit=None, use_book=False,
                           tt_mode='flat', mate_scan=True)
            cm, cv = cg.best_move(list(board), side, max_nodes=cap)
            n_cmp += 1
            if list(board) != snap:
                fails.append(f'B {tag} cap={cap}: 输入棋盘被改动')
            if pm != cm or pv != cv:
                fails.append(f'B {tag} cap={cap}: move py={pm} c={cm} '
                             f'score py={pv} c={cv}')
                continue
            cmp_stats(pe.last_stats, cg.last_stats,
                      f'B {tag} cap={cap}', fails)
            # 中止后状态完好：同实例固定深度 vs 新实例
            fresh = ce.Engine(depth=5, time_limit=None, use_book=False,
                              tt_mode='flat', mate_scan=True)
            cg.depth = 5
            m1, v1 = cg.best_move(list(board), side)
            m2, v2 = fresh.best_move(list(board), side)
            if (m1, v1, cg.last_stats.get('nodes')) != \
                    (m2, v2, fresh.last_stats.get('nodes')):
                fails.append(f'B {tag} cap={cap}: 中止后同实例与新实例'
                             f' depth5 不等 ({m1},{v1}) vs ({m2},{v2})')
    print(f'B: {n_cmp} 组对拍, fails={len(fails)}')
    for f in fails[:20]:
        print('  FAIL', f)
    return fails


def part_c():
    fails = []
    games = json.load(open(os.path.join(BASE, 'review-games-s4.json')))[:3]
    n_cmp = 0
    for gi, g in enumerate(games):
        moves = g['moves']
        if isinstance(moves, str):
            moves = ast.literal_eval(moves)
        board, side = py.parse_fen(py.START_FEN)
        seen = {}
        pe = py.Engine(depth=6, time_limit=None, use_book=True,
                       tt_mode='flat', mate_scan=True)
        cg = ce.Engine(depth=6, time_limit=None, use_book=True,
                       tt_mode='flat', mate_scan=True)
        for ply, uci in enumerate(moves):
            fen = py.to_fen(board, side)
            seen[fen] = seen.get(fen, 0) + 1
            seen_arg = {f for f, c in seen.items() if c >= 1}
            pm, pv = pe.best_move(list(board), side, seen_arg)
            cm, cv = cg.best_move(list(board), side, seen_arg)
            n_cmp += 1
            if pm != cm or pv != cv or \
                    pe.last_stats.get('nodes') != cg.last_stats.get('nodes'):
                fails.append(f'C game{gi} ply{ply + 1}: py=({pm},{pv},'
                             f'{pe.last_stats.get("nodes")}) '
                             f'c=({cm},{cv},{cg.last_stats.get("nodes")})')
                if len(fails) > 10:
                    break
            mv = py.uci_to_move(uci)
            board[mv[1]] = board[mv[0]]
            board[mv[0]] = None
            side = 'b' if side == 'r' else 'r'
    print(f'C: {n_cmp} 步对拍, fails={len(fails)}')
    for f in fails[:20]:
        print('  FAIL', f)
    return fails


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else 'all'
    t0 = time.time()
    fails = []
    if which in ('A', 'all'):
        fails += part_a()
    if which in ('B', 'all'):
        fails += part_b()
    if which in ('C', 'all'):
        fails += part_c()
    print(f'TOTAL fails={len(fails)} elapsed={time.time() - t0:.0f}s')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
