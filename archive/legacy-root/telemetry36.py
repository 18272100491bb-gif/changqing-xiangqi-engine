#!/usr/bin/env python3
"""第三十六轮线 4 遥测门（移植过等价门后、开赛前）。

基准集：普查 33 局面 + 标定集中盘局面 40 个（真实对局局面）。
两项预注册判据（不过门不许开赛）：
  1) 深度：C 版固定 6 秒（depth=99 解限、mate_scan 开、比赛口径）
     的平均完成深度 >= 8.91（第三十五轮 Python@24s 的实测均值锚点）；
  2) 速度：同节点数端到端 >= x8——固定 depth 6 同口径，逐局面
     节点数须先与 Python 全等（不等即门失败），总耗时比
     Python/C >= 8。
用法: python3 telemetry36.py
"""
import json, os, statistics, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as py
import cengine as ce
from census import suite as census_suite

ANCHOR_PY24_MEAN_DEPTH = 8.91


def bench_positions():
    out = []
    for c in census_suite():
        out.append((f"census-{c['tag']}", c['board'], c['side']))
    pos = json.load(open(os.path.join(BASE, 'calib-positions.json')))
    mid = [p for p in pos if p['phase'] == 'middlegame'][:: max(
        1, len([p for p in pos if p['phase'] == 'middlegame']) // 40)][:40]
    for i, p in enumerate(mid):
        b, sd = py.parse_fen(p['fen'])
        out.append((f'calib-mid-{i}', b, sd))
    return out


def main():
    cases = bench_positions()
    # ---- 速度：固定 depth 6 同节点 ----
    t_py = t_c = 0.0
    nodes_bad = 0
    for tag, board, side in cases:
        pe = py.Engine(depth=6, time_limit=None, use_book=False,
                       tt_mode='flat', mate_scan=True)
        t0 = time.time()
        pe.best_move(list(board), side)
        t_py += time.time() - t0
        cg = ce.Engine(depth=6, time_limit=None, use_book=False,
                       tt_mode='flat', mate_scan=True)
        t0 = time.time()
        cg.best_move(list(board), side)
        t_c += time.time() - t0
        if pe.last_stats['nodes'] != cg.last_stats['nodes']:
            nodes_bad += 1
            print(f'NODES DIFF {tag}: py={pe.last_stats["nodes"]} '
                  f'c={cg.last_stats["nodes"]}')
    speedup = t_py / t_c if t_c else 0.0
    print(f'speed: positions={len(cases)} nodes_mismatch={nodes_bad} '
          f'py={t_py:.1f}s c={t_c:.2f}s speedup=x{speedup:.2f}')
    # ---- 深度：C 固定 6 秒 ----
    depths = []
    for tag, board, side in cases:
        cg = ce.Engine(depth=99, time_limit=6.0, use_book=False,
                       tt_mode='flat', mate_scan=True)
        cg.best_move(list(board), side)
        depths.append(cg.last_stats['completed_depth'])
    mean_d = statistics.mean(depths)
    dist = {}
    for d in depths:
        dist[d] = dist.get(d, 0) + 1
    print(f'depth: mean={mean_d:.2f} median={statistics.median(depths)} '
          f'min={min(depths)} max={max(depths)} dist={dist} '
          f'anchor_py24={ANCHOR_PY24_MEAN_DEPTH}')
    gate_speed = speedup >= 8.0 and nodes_bad == 0
    gate_depth = mean_d >= ANCHOR_PY24_MEAN_DEPTH
    print(f'GATE speed={"PASS" if gate_speed else "FAIL"} '
          f'depth={"PASS" if gate_depth else "FAIL"}')
    out = {'positions': len(cases), 'nodes_mismatch': nodes_bad,
           'py_seconds': round(t_py, 2), 'c_seconds': round(t_c, 2),
           'speedup': round(speedup, 2), 'c6_mean_depth': round(mean_d, 2),
           'c6_depth_dist': dist, 'anchor_py24_mean_depth':
           ANCHOR_PY24_MEAN_DEPTH, 'gate_speed': gate_speed,
           'gate_depth': gate_depth, 'gate_pass': gate_speed and gate_depth}
    with open(os.path.join(BASE, 'telemetry36-result.json'), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    sys.exit(0 if out['gate_pass'] else 1)


if __name__ == '__main__':
    main()
