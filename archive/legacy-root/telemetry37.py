#!/usr/bin/env python3
"""第三十七轮线 2 判据 (b)：遥测门——同场配对深度对比。

73 局面（telemetry36 同集）@6s、depth=99、mate_scan 开、关开局库：
基线与 tmfix 各跑一遍，逐局面配对报平均完成深度。预注册判据：
tmfix 平均完成深度 > 基线（同场实测）。输出 telemetry37-result.json。
"""
import json, os, statistics, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import cengine as ce
from telemetry36 import bench_positions


def run(kw):
    depths, salv = [], 0
    for tag, board, side in bench_positions():
        e = ce.Engine(depth=99, time_limit=6.0, use_book=False,
                      tt_mode='flat', mate_scan=True, **kw)
        e.best_move(list(board), side)
        depths.append(e.last_stats['completed_depth'])
        salv += e.last_stats.get('salvaged', 0)
    return depths, salv


def main():
    db, _ = run({})
    dt, salv = run({'tmfix': True})
    mb, mt = statistics.mean(db), statistics.mean(dt)
    out = {'positions': len(db),
           'base_mean_depth': round(mb, 3),
           'tmfix_mean_depth': round(mt, 3),
           'delta': round(mt - mb, 3),
           'base_dist': {str(d): db.count(d) for d in sorted(set(db))},
           'tmfix_dist': {str(d): dt.count(d) for d in sorted(set(dt))},
           'tmfix_salvaged_moves': salv,
           'gate_pass': mt > mb}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    with open(os.path.join(BASE, 'telemetry37-result.json'), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    sys.exit(0 if out['gate_pass'] else 1)


if __name__ == '__main__':
    main()
