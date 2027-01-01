#!/usr/bin/env python3
"""第四十轮 C 臂：拟合权重 + 对齐阈值（k=1.288 对齐集）。

实现见 cengine_fitbase.FitAlignEngine（r40_variants/
_csearch_fitalign.so = 对齐阈值版 csearch + 拟合评估；qsfix 子力差
门槛 +150 属 VALP 标度，按 refit-align-r40.md 刻意不换算）。
接口与 cengine 同构，供验明正身运行器登记使用。仓库默认不受影响。
"""
from cengine_fitbase import (  # noqa: F401
    FitAlignEngine as Engine, parse_fen, to_fen, legal_moves, in_check,
    evaluate, move_to_uci, uci_to_move, START_FEN)
