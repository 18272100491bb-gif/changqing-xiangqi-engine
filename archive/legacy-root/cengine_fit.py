#!/usr/bin/env python3
"""第四十轮 B 臂：拟合权重 + 原阈值（不对齐）。

实现见 cengine_fitbase.FitEngine（r40_variants/_csearch_fit.so =
csearch.c 逐字原样 + 拟合评估 eval_c_fit.c/拟合表）。接口与
cengine 同构，供验明正身运行器登记使用。仓库默认不受影响。
"""
from cengine_fitbase import (  # noqa: F401
    FitEngine as Engine, parse_fen, to_fen, legal_moves, in_check,
    evaluate, move_to_uci, uci_to_move, START_FEN)
