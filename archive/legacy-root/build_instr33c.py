#!/usr/bin/env python3
"""第三十三轮 step3.4 复测仪器：由 engine_v527.py 生成 instr33c_engine.py，
只在防护版 LMR 分支加计数、不改逻辑（须与 v527 nodes/val 对账）。
cen['lmr_tried'] 被减着法数；lmr_fh: 减后 val>alpha；lmr_fh_cut:
val>=beta（随后走全深验证）；lmr_research: alpha<val<beta 全窗重搜数。
用法: python3 build_instr33c.py
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(BASE, 'engine_v527.py')).read()

old = """                    if _lmr:
                        val = -self.search(board, opp, depth - 2, -alpha - 1, -alpha,
                                           ply + 1, nh, nbr, nbb)
                        if val >= beta:"""
assert src.count(old) == 1
src = src.replace(old, """                    if _lmr:
                        val = -self.search(board, opp, depth - 2, -alpha - 1, -alpha,
                                           ply + 1, nh, nbr, nbb)
                        self.cen['lmr_tried'] += 1
                        if val > alpha:
                            self.cen['lmr_fh'] += 1
                            if val >= beta:
                                self.cen['lmr_fh_cut'] += 1
                        if val >= beta:""", 1)

old = """                    if alpha < val < beta:
                        val = -self.search(board, opp, depth - 1, -beta, -alpha,
                                           ply + 1, nh, nbr, nbb)"""
assert src.count(old) == 1
src = src.replace(old, """                    if alpha < val < beta:
                        if _lmr:
                            self.cen['lmr_research'] += 1
                        val = -self.search(board, opp, depth - 1, -beta, -alpha,
                                           ply + 1, nh, nbr, nbb)""", 1)

anchor = "        self.killers = {}"
assert src.count(anchor) == 1
src = src.replace(anchor, """        self.cen = {'lmr_tried': 0, 'lmr_fh': 0, 'lmr_fh_cut': 0,
                    'lmr_research': 0}
        self.killers = {}""", 1)

out = os.path.join(BASE, 'instr33c_engine.py')
with open(out, 'w') as f:
    f.write(src)
print('written', out)
