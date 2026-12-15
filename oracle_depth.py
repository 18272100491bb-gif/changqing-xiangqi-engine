#!/usr/bin/env python3
"""第三十二轮第 0 步（外部评审追加）：神谕深度测试。
问题：已知失误/无回头点局面（探针 28 例）里，咱引擎的坏手有多少是
"搜索不够深"（深搜可避免） vs "评估本身判错"（深搜仍选坏手）？
口径：v5.16r 定版协议基线 depth6/6.0s 坏手 12/28（probe_v523 同轮实测）。
神谕档：同引擎同评估，depth=10、time_limit=240s（约 40 倍时间），
每例只算探针局面本身一手，新实例、flat TT、mate_scan 开、use_book=False。
判读：基线 12 个坏手里神谕档避开 ≥ 多数 → 主因搜索/视野；
仍选坏手占多数 → 主因评估。另报基线选对的 16 例里神谕档新选坏手的回退数。
分片 ORACLE_SHARD_INDEX/TOTAL。用法: python3 oracle_depth.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as e16
from probe_v522 import prefix_states, load_cases

BASE = os.path.dirname(os.path.abspath(__file__))


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def main():
    si = int(os.environ.get('ORACLE_SHARD_INDEX', '0'))
    st = int(os.environ.get('ORACLE_SHARD_TOTAL', '1'))
    cases = [c for i, c in enumerate(load_cases()) if i % st == si]
    print(f'shard {si}/{st}: {len(cases)} cases', flush=True)
    rows = []
    for c in cases:
        states = prefix_states(e16, c['prefix'])
        board, side, seen = states[-1]
        assert side == c['color'], (c['tag'], side, c['color'])
        eng = e16.Engine(depth=10, time_limit=240.0, use_book=False,
                         tt_mode='flat', mate_scan=True)
        t0 = time.time()
        mv, val = eng.best_move(board[:], side, seen=set(seen))
        pick = e16.move_to_uci(mv) if mv else None
        rec = {'tag': c['tag'], 'color': c['color'], 'bad': c['bad'],
               'best20': c['best20'], 'pick': pick,
               'avoided_bad': pick != c['bad'],
               'pick_is_best20': pick == c['best20'],
               'val': val, 'completed_depth': eng.last_stats.get('completed_depth'),
               'nodes': eng.nodes, 'seconds': round(time.time() - t0, 1)}
        rows.append(rec)
        print(f"{rec['tag']}: pick={pick} bad={c['bad']} avoided={rec['avoided_bad']} "
              f"depth={rec['completed_depth']} {rec['seconds']}s", flush=True)
    out = {'shard': si, 'of': st, 'cases': rows}
    atomic_dump(out, os.path.join(BASE, f'oracle-depth-result-shard{si}.json'))
    print(f'shard {si} done: avoided {sum(r["avoided_bad"] for r in rows)}/{len(rows)}', flush=True)


if __name__ == '__main__':
    main()
