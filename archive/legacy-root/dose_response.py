#!/usr/bin/env python3
"""第三十三轮第 0 步之 2：剂量-反应曲线。
12 个基线（v5.16r 6s 口径）失误局面，分别在固定 depth 7/8/9 下重跑
（同引擎同评估、mate_scan 开、时限放宽到 1200s 保证目标层跑完），
记录每个局面在哪一层不再选坏手（翻转层），决定效率轮的现实深度目标。
分片：DOSE_SHARD_INDEX/TOTAL 按 (case, depth) 任务序号取模。
用法: python3 dose_response.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as e16
from probe_v522 import prefix_states, load_cases

BASE = os.path.dirname(os.path.abspath(__file__))
BAD12 = ['blk4#0', 'blk4#32', 'blk4#3', 'blk4#33', 's4#14', 'blk4#7',
         'blk4#41', 'blk4#11', 'blk4#12', 'blk4#13', 's4#39', 'blk4#25']
DEPTHS = (7, 8, 9)


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def main():
    si = int(os.environ.get('DOSE_SHARD_INDEX', '0'))
    st = int(os.environ.get('DOSE_SHARD_TOTAL', '1'))
    cases = {c['tag']: c for c in load_cases()}
    tasks = [(tag, d) for tag in BAD12 for d in DEPTHS]
    tasks = [t for i, t in enumerate(tasks) if i % st == si]
    print(f'shard {si}/{st}: {len(tasks)} tasks', flush=True)
    rows = []
    for tag, d in tasks:
        c = cases[tag]
        states = prefix_states(e16, c['prefix'])
        board, side, seen = states[-1]
        assert side == c['color'], (tag, side, c['color'])
        eng = e16.Engine(depth=d, time_limit=1200.0, use_book=False,
                         tt_mode='flat', mate_scan=True)
        t0 = time.time()
        mv, val = eng.best_move(board[:], side, seen=set(seen))
        pick = e16.move_to_uci(mv) if mv else None
        rec = {'tag': tag, 'color': c['color'], 'bad': c['bad'],
               'best20': c['best20'], 'target_depth': d, 'pick': pick,
               'avoided_bad': pick != c['bad'],
               'pick_is_best20': pick == c['best20'],
               'val': val,
               'completed_depth': eng.last_stats.get('completed_depth'),
               'nodes': eng.nodes, 'seconds': round(time.time() - t0, 1)}
        rows.append(rec)
        print(f"{tag} d{d}: pick={pick} bad={c['bad']} "
              f"avoided={rec['avoided_bad']} done={rec['completed_depth']} "
              f"{rec['seconds']}s", flush=True)
    atomic_dump({'shard': si, 'of': st, 'rows': rows},
                os.path.join(BASE, f'dose-result-shard{si}.json'))
    print(f'shard {si} done', flush=True)


if __name__ == '__main__':
    main()
