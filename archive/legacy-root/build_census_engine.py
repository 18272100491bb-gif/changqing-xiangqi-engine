#!/usr/bin/env python3
"""由 engine_v516r.py 程序化生成 census_engine.py：只加计数器，不改逻辑。
计数器：self.cen（search/qsearch/checked/tt_probe/tt_cut/fh/fh1/q_checked）
与模块级 CEN_MOVEGEN（_legal_filter 入口候选数/出口合法数）。
生成后须过确定性对账：同套件同深度下 nodes/val/best 与原版全等。
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(BASE, 'engine_v516r.py')).read()

SUBS = [
    # 模块级 movegen 计数器
    ("START_FEN = ",
     "CEN_MOVEGEN = {'cand': 0, 'out': 0}\nSTART_FEN = "),
    ("def _legal_filter(board, color, cand, checked=None):\n    opp = ",
     "def _legal_filter(board, color, cand, checked=None):\n    CEN_MOVEGEN['cand'] += len(cand)\n    opp = "),
    ("    return res\n\ndef legal_moves",
     "    CEN_MOVEGEN['out'] += len(res)\n    return res\n\ndef legal_moves"),
    # search 入口与被将计数
    ("        checked = in_check(board, color)\n        if depth == 0 and ply > 0:",
     "        checked = in_check(board, color)\n        self.cen['checked'] += 1 if checked else 0\n        if depth == 0 and ply > 0:"),
    # TT 探查与截断
    ("            ent = self._tt_probe(h)",
     "            self.cen['tt_probe'] += 1\n            ent = self._tt_probe(h)"),
    ("""                if ed >= depth:
                    if eflag == 0:
                        return ev
                    if eflag == 1 and ev >= beta:
                        return ev
                    if eflag == 2 and ev <= alpha:
                        return ev""",
     """                if ed >= depth:
                    if eflag == 0:
                        self.cen['tt_cut'] += 1
                        return ev
                    if eflag == 1 and ev >= beta:
                        self.cen['tt_cut'] += 1
                        return ev
                    if eflag == 2 and ev <= alpha:
                        self.cen['tt_cut'] += 1
                        return ev"""),
    # fail-high 首着截断
    ("            if alpha >= beta:\n                if cap is None:",
     "            if alpha >= beta:\n                self.cen['fh'] += 1\n                if i == 0:\n                    self.cen['fh1'] += 1\n                if cap is None:"),
    # qsearch 入口与被将分支
    ("    def qsearch(self, board, color, alpha, beta, ply, checked=None):\n        self.nodes += 1",
     "    def qsearch(self, board, color, alpha, beta, ply, checked=None):\n        self.nodes += 1\n        self.cen['qsearch'] += 1"),
    ("        if checked:\n            # v5.13: 被将军禁止 stand-pat",
     "        if checked:\n            self.cen['q_checked'] += 1\n            # v5.13: 被将军禁止 stand-pat"),
    # search 节点计数（cen['search']）
    ("    def search(self, board, color, depth, alpha, beta, ply, h, big_r, big_b):\n        self.nodes += 1",
     "    def search(self, board, color, depth, alpha, beta, ply, h, big_r, big_b):\n        self.nodes += 1\n        self.cen['search'] += 1"),
]
for old, new in SUBS:
    assert src.count(old) == 1, f'pattern not unique/found: {old[:60]!r} count={src.count(old)}'
    src = src.replace(old, new)
src = src.replace('"""v5.16r (round28 ablation A control)',
                  '"""census_engine = engine_v516r + counters ONLY (round32 census).\n'
                  'v5.16r (round28 ablation A control)', 1)
open(os.path.join(BASE, 'census_engine.py'), 'w').write(src)
print('census_engine.py generated')
