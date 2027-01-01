#!/usr/bin/env python3
"""第三十三轮 step3.2 测量仪器：由 INSTR_SRC 指定引擎（默认 engine_v524）程序化生成
instr33_engine.py，只加计数器、不改逻辑（生成后须与原版 nodes/val/best
全等对账）。计数器（仅主搜索 search()，不含 qsearch）：
- ms_nodes: depth>=3 且 ply>0 的节点数
- tt_present: 其中 TT 探查命中且带最佳着法的节点数
- ms_cut: 其中发生 alpha>=beta 截断的节点数
- ms_cut_first: 截断由第一个被搜着法（i==0）造成的节点数
- ms_cut_tt: 截断着法恰为 TT 着法的节点数
- ms_cut_cap: 截断着法为吃子的节点数
用法: python3 build_instr33.py
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get('INSTR_SRC', 'engine_v524')
src = open(os.path.join(BASE, SRC + '.py')).read()

SUBS = [
    # 节点计数：search 入口 checked 算完后
    ("""        checked = in_check(board, color)
        if depth == 0 and ply > 0:""",
     """        checked = in_check(board, color)
        if depth >= 3 and ply > 0:
            self.cen['ms_nodes'] += 1
        if depth == 0 and ply > 0:"""),
    # TT 命中带着法
    ("""            ent = self._tt_probe(h)
            if ent is not None:
                ed, ev, eflag, tt_move = ent""",
     """            ent = self._tt_probe(h)
            if ent is not None:
                ed, ev, eflag, tt_move = ent
                if depth >= 3 and tt_move is not None:
                    self.cen['tt_present'] += 1"""),
    # 截断归因
    ("""            if alpha >= beta:
                if cap is None:""",
     """            if alpha >= beta:
                if depth >= 3:
                    self.cen['ms_cut'] += 1
                    if i == 0:
                        self.cen['ms_cut_first'] += 1
                    if tt_move is not None and (frm, to) == tt_move:
                        self.cen['ms_cut_tt'] += 1
                    if cap is not None:
                        self.cen['ms_cut_cap'] += 1
                if cap is None:"""),
]

for old, new in SUBS:
    assert src.count(old) == 1, f'anchor not unique/found: {old[:60]!r} x{src.count(old)}'
    src = src.replace(old, new)

# Engine.__init__ 挂计数器
anchor = "        self.killers = {}"
assert src.count(anchor) == 1
src = src.replace(anchor, """        self.cen = {'ms_nodes': 0, 'tt_present': 0, 'ms_cut': 0,
                    'ms_cut_first': 0, 'ms_cut_tt': 0, 'ms_cut_cap': 0}
        self.killers = {}""")

out = os.path.join(BASE, 'instr33_engine.py')
with open(out, 'w') as f:
    f.write(src)
print('written', out)
