#!/usr/bin/env python3
"""第三十七轮线 2 测量（预注册公式的输入，不下棋力结论）。

遥测 73 局面（telemetry36.bench_positions 同集）、C 基线版 @6s：
- 根复核耗时占比：share = (seconds − main_frac×6.0) / seconds，
  只统计 seconds ≥ 5.0 的步（打满时钟者）；取 p95。
  → TM_FRAC = clamp(1 − (p95 + 0.03), 0.82, 0.90)
- 相邻迭代耗时比：iter_times 相邻比，浅层深度 d∈[6,12] 段取中位数，
  四舍五入到 0.25 → TM_COEF = clamp(median_rounded, 2.0, 4.0)
输出 measure_tm37-result.json。
"""
import json, os, statistics, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import cengine as ce
from telemetry36 import bench_positions

TL = 6.0


def pct(data, q):
    s = sorted(data)
    if not s:
        return 0.0
    k = (len(s) - 1) * q
    f = int(k)
    return s[f] if f + 1 >= len(s) else s[f] + (s[f + 1] - s[f]) * (k - f)


def main():
    cases = bench_positions()
    shares, ratios = [], []
    depths = []
    for tag, board, side in cases:
        e = ce.Engine(depth=99, time_limit=TL, use_book=False,
                      tt_mode='flat', mate_scan=True)
        e.best_move(list(board), side)
        st = e.last_stats
        depths.append(st['completed_depth'])
        if st['seconds'] >= 5.0 and st['main_frac'] >= 0:
            main_s = st['main_frac'] * TL
            shares.append((st['seconds'] - main_s) / st['seconds'])
        ts = e.iter_times()
        # ts[i] = 第 i+1 层迭代耗时；比值取浅层深度 d∈[6,12]：
        # ratio(d→d+1) = ts[d] / ts[d-1]，d 为较浅层深度。
        for d in range(6, 13):
            if len(ts) > d and ts[d - 1] > 0:
                ratios.append(ts[d] / ts[d - 1])
    p95 = pct(shares, 0.95)
    frac = min(0.90, max(0.82, 1.0 - (p95 + 0.03)))
    med = statistics.median(ratios) if ratios else 2.0
    coef = min(4.0, max(2.0, round(med * 4) / 4.0))
    out = {'positions': len(cases),
           'mean_depth_baseline': round(statistics.mean(depths), 2),
           'recheck_share_n': len(shares),
           'recheck_share_mean': round(statistics.mean(shares), 4),
           'recheck_share_p50': round(pct(shares, 0.5), 4),
           'recheck_share_p95': round(p95, 4),
           'TM_FRAC': frac,
           'iter_ratio_n': len(ratios),
           'iter_ratio_median': round(med, 3),
           'TM_COEF': coef}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    with open(os.path.join(BASE, 'measure_tm37-result.json'), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
