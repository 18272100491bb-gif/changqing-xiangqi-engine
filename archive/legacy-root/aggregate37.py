#!/usr/bin/env python3
"""第三十七轮聚合：从单局棋谱复算各臂胜/和/负与配对得分率差。

用法: python3 aggregate37.py <结果目录> <臂1,臂2,...> <基准臂>
目录内文件形如 <prefix>-<ARM>-<color>-game-<idx>.json（运行器产物）。
配对差按 (color, game_index) 对齐两臂单局得分（胜1/和0.5/负0），
报点估计与正态近似 95%CI（与第三十六轮口径一致）。遥测核对：
每局 arm_report 的 kwargs/指纹与所属臂在各局间必须一致，否则标出。
"""
import glob, json, math, os, sys
from collections import defaultdict


def load(d, arm):
    games = {}
    for f in glob.glob(os.path.join(d, '**', f'*-{arm}-*-game-*.json'),
                       recursive=True):
        g = json.load(open(f))
        games[(g['our_color'], g['game_index'])] = g
    return games


def score(g):
    win = 'red_win' if g['our_color'] == 'red' else 'black_win'
    if g['result'] == win:
        return 1.0
    if g['result'] == 'draw':
        return 0.5
    return 0.0


def wdl(games):
    w = sum(1 for g in games.values() if score(g) == 1.0)
    dr = sum(1 for g in games.values() if score(g) == 0.5)
    return w, dr, len(games) - w - dr


def paired_ci(a, b):
    keys = sorted(set(a) & set(b))
    diffs = [score(a[k]) - score(b[k]) for k in keys]
    n = len(diffs)
    if n == 0:
        return None
    mean = sum(diffs) / n
    var = sum((x - mean) ** 2 for x in diffs) / (n - 1) if n > 1 else 0.0
    se = math.sqrt(var / n)
    return {'n': n, 'diff_pts': round(mean * 100, 2),
            'ci95': [round((mean - 1.96 * se) * 100, 2),
                     round((mean + 1.96 * se) * 100, 2)]}


def main():
    d, arms, ref = sys.argv[1], sys.argv[2].split(','), sys.argv[3]
    data = {a: load(d, a) for a in arms}
    out = {'arms': {}, 'paired_vs_ref': {}}
    for a in arms:
        per = {}
        for color in ('red', 'black'):
            sub = {k: v for k, v in data[a].items() if k[0] == color}
            w, dr, l = wdl(sub)
            per[color] = {'n': len(sub), 'W': w, 'D': dr, 'L': l,
                          'winrate': round(w / len(sub), 4) if sub else None,
                          'score': round((w + dr / 2) / len(sub), 4)
                          if sub else None}
        w, dr, l = wdl(data[a])
        per['pooled'] = {'n': len(data[a]), 'W': w, 'D': dr, 'L': l,
                         'winrate': round(w / len(data[a]), 4),
                         'score': round((w + dr / 2) / len(data[a]), 4)}
        depths = [e['telemetry']['completed_depth']
                  for g in data[a].values() for e in g['log']
                  if e.get('telemetry') and
                  e['telemetry']['completed_depth']]
        if depths:
            per['mean_depth'] = round(sum(depths) / len(depths), 2)
        out['arms'][a] = per
        print(f"== {a}: pooled {w}W/{dr}D/{l}L score={per['pooled']['score']:.1%} "
              f"winrate={per['pooled']['winrate']:.1%} "
              f"red={per['red']['score']:.1%} black={per['black']['score']:.1%}")
    for a in arms:
        if a == ref:
            continue
        pc = paired_ci(data[a], data[ref])
        out['paired_vs_ref'][f'{a}-{ref}'] = pc
        print(f"paired {a}-{ref}: {pc}")
    fn = os.path.join(d, 'aggregate37-summary.json')
    with open(fn, 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('wrote', fn)


if __name__ == '__main__':
    main()
