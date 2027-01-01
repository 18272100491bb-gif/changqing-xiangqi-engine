#!/usr/bin/env python3
"""第三十四轮：由 engine_v516r.py 生成仪器版 instr34_engine.py。

只加三处日志钩子，搜索/评估语义一字不改：
1. __init__ 加 self.iter_log = []；
2. best_move 开头重置 iter_log；
3. 迭代加深每完成一层，把 (depth, 本层最佳着法, 本层最佳分,
   本层全部根着法分) 追加进 iter_log。
时间管理标志分析（tm_flags.py）用它重放 28 个探针局面。
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(BASE, 'engine_v516r.py')).read()

a = "        self.mate_scan = mate_scan\n        self._root_scores = []"
assert src.count(a) == 1
src = src.replace(a, a + "\n        self.iter_log = []")

b = "        board = board[:]\n        t_start = _time()\n        self.nodes = 0\n"
assert src.count(b) == 1
src = src.replace(b, b + "        self.iter_log = []\n")

c = "                self._root_scores = list(scores)"
assert src.count(c) == 1
hook = (c + "\n                self.iter_log.append({"
        "'depth': d, 'best': move_to_uci(cur_m), 'score': cur_best, "
        "'root': [(move_to_uci(m), v) for v, m in scores]})")
src = src.replace(c, hook)

out = os.path.join(BASE, 'instr34_engine.py')
with open(out, 'w') as f:
    f.write('"""instr34 = engine_v516r + iter_log 钩子（build_tm34.py 生成，'
            '勿手改）。"""\n' + src)
print('built', out)
