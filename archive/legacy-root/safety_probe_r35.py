#!/usr/bin/env python3
"""B24 安全探针：解除深度上限的 v5.16r 在 24 秒口径下单步调用必须
正常返回（查 RecursionError / 超时失控），并记录实际完成深度。
preflight 用，非比赛。"""
import json, os, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import engine_v516r as ev

FEN = '2bakab2/9/2n3n1r/p1p1p1p1p/9/2P5r/P2cP2c1/B1NRC3N/2C1A4/4KAB1R b'

board, turn = ev.parse_fen(FEN)
eng = ev.Engine(depth=99, time_limit=24.0, tt_mode='flat', mate_scan=True)
t0 = time.time()
mv, val = eng.best_move(board, turn)
dt = time.time() - t0
st = eng.last_stats
print(json.dumps({'move': ev.move_to_uci(mv), 'value': val,
                  'wall_seconds': round(dt, 2),
                  'completed_depth': st.get('completed_depth'),
                  'nodes': st.get('nodes'),
                  'stats_seconds': st.get('seconds')}, ensure_ascii=False))
assert mv is not None and dt < 60, 'safety probe failed'
print('SAFETY OK')
