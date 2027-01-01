#!/usr/bin/env python3
"""单次定点搜索（一个子进程跑一次，状态干净）。

口径：kwargs = 公开清单 NEW 臂逐字（kwargs.json，书三旗已关），
全新 Engine 冷启动，max_nodes=6,049,792。计时只包 best_move 本体：
cpu_s = time.process_time() 差（实际 CPU），wall_s = time.time() 差。
输出一行 JSON：move/score/nodes/completed_depth/book/cpu_s/wall_s。
"""
import argparse, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arm', required=True, choices=['baseline', 'fused'])
    ap.add_argument('--fen', required=True)
    ap.add_argument('--nodes', type=int, default=6049792)
    a = ap.parse_args()
    arm_dir = ROOT / a.arm / 'engine'
    os.chdir(arm_dir)
    sys.path.insert(0, str(arm_dir))
    import cengine
    kwargs = json.loads((ROOT / 'kwargs.json').read_text())
    eng = cengine.Engine(**kwargs)
    board, turn = cengine.parse_fen(a.fen)
    cpu0 = time.process_time(); wall0 = time.time()
    move, score = eng.best_move(board, turn, max_nodes=a.nodes)
    cpu = time.process_time() - cpu0; wall = time.time() - wall0
    st = eng.last_stats
    print(json.dumps({
        'move': cengine.move_to_uci(move) if move is not None else None,
        'score': score, 'nodes': st['nodes'],
        'completed_depth': st['completed_depth'], 'book': bool(st['book']),
        'cpu_s': cpu, 'wall_s': wall}))


if __name__ == '__main__':
    main()
