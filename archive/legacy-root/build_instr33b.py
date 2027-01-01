#!/usr/bin/env python3
"""第三十三轮 step3.3/3.4 测量仪器：由 engine_v526.py 生成
instr33b_engine.py，只加记录、不改逻辑（须与原版 nodes/val/best 对账）。
记录：
- lazy_log: qsearch 非被将分支每次 stand-pat 的 (cheap, full, alpha, beta)
  （cheap = 仅 _BASE 子力+位置表，行棋方视角同 stand 口径）；
- cen['lmr_*']: 现行 LMR（i>=6/depth>=3/安静着）试减数、fail-high 数
  （val>alpha）、其中未重搜直接截断数（val>=beta）、重搜数。
用法: python3 build_instr33b.py
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(BASE, 'engine_v526.py')).read()

# 1) cheap_evaluate 注入（evaluate 之前）
anchor = "def evaluate(board):"
assert src.count(anchor) == 1
src = src.replace(anchor, '''def cheap_evaluate(board):
    """惰性评估便宜分：仅 _BASE（子力+无条件位置分），红方视角。"""
    s = 0
    bt = _BASE
    for i, p in enumerate(board):
        if p is not None:
            v = bt[p][i]
            if p in 'RNBAKCP':
                s += v
            else:
                s -= v
    return s


def evaluate(board):''', 1)

# 2) qsearch stand-pat 记录
old = """        stand = evaluate(board) * (1 if color == 'r' else -1)"""
assert src.count(old) == 1
src = src.replace(old, """        _sgn = (1 if color == 'r' else -1)
        _cheap = cheap_evaluate(board) * _sgn
        stand = evaluate(board) * _sgn
        self.lazy_log.append((_cheap, stand, alpha, beta))""", 1)

# 3) LMR 计数
old = """                else:
                    if i >= 6 and depth >= 3 and cap is None and ply > 0:
                        val = -self.search(board, opp, depth - 2, -alpha - 1, -alpha,
                                           ply + 1, nh, nbr, nbb)
                    else:
                        val = -self.search(board, opp, depth - 1, -alpha - 1, -alpha,
                                           ply + 1, nh, nbr, nbb)
                    if alpha < val < beta:
                        val = -self.search(board, opp, depth - 1, -beta, -alpha,
                                           ply + 1, nh, nbr, nbb)"""
assert src.count(old) == 1, src.count(old)
src = src.replace(old, """                else:
                    _lmr = i >= 6 and depth >= 3 and cap is None and ply > 0
                    if _lmr:
                        self.cen['lmr_tried'] += 1
                        val = -self.search(board, opp, depth - 2, -alpha - 1, -alpha,
                                           ply + 1, nh, nbr, nbb)
                        if val > alpha:
                            self.cen['lmr_fh'] += 1
                            if val >= beta:
                                self.cen['lmr_fh_cut'] += 1
                    else:
                        val = -self.search(board, opp, depth - 1, -alpha - 1, -alpha,
                                           ply + 1, nh, nbr, nbb)
                    if alpha < val < beta:
                        if _lmr:
                            self.cen['lmr_research'] += 1
                        val = -self.search(board, opp, depth - 1, -beta, -alpha,
                                           ply + 1, nh, nbr, nbb)""", 1)

# 4) __init__ 挂记录器
anchor = "        self.killers = {}"
assert src.count(anchor) == 1
src = src.replace(anchor, """        self.cen = {'lmr_tried': 0, 'lmr_fh': 0, 'lmr_fh_cut': 0,
                    'lmr_research': 0}
        self.lazy_log = []
        self.killers = {}""", 1)

out = os.path.join(BASE, 'instr33b_engine.py')
with open(out, 'w') as f:
    f.write(src)
print('written', out)
