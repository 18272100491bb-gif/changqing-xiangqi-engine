#!/usr/bin/env python3
"""第三十五轮聚合裁决：只认实测遥测。

从棋谱日志复算，不信任何运行器自报的汇总：
- 每局 arm_report 必须与清单逐项一致（模块/sha256/kwargs），
  manifest_id 必须一致；
- 我方每手（除红方第 1 手固定开局外）必须带 telemetry.completed_depth；
- 若臂为有限深度上限（depth<90），任一 completed_depth 超限即违规；
任一违规 → 总裁决 INVALID 并列出问题，不给数字结论。
全过后按清单预注册判据裁决：pooled 得分率差（B24 − A6）≥ +5 点
→ C 移植成立；< +5 → 不成立。胜/和/负分开，纯胜率与得分率并列。
CI 为配对差（同 color+game_index 配对）的正态近似，仅作附带读数，
不改变预注册判据（判据看点估计差）。
"""
import glob, json, math, os, sys
from collections import Counter

BASE = os.path.dirname(os.path.abspath(__file__))


def validate_game(g, manifest):
    problems = []
    arm = (g.get('arm_report') or {}).get('arm')
    if arm not in manifest['arms']:
        return [f"game {g.get('game_index')}: unregistered arm {arm!r}"]
    spec = manifest['arms'][arm]
    rep = g['arm_report']
    if rep.get('engine_module') != spec['engine_module']:
        problems.append(f"{arm} game {g['game_index']}: module mismatch")
    if rep.get('engine_file_sha256') != spec['engine_file_sha256']:
        problems.append(f"{arm} game {g['game_index']}: sha256 mismatch")
    if rep.get('kwargs') != spec['kwargs']:
        problems.append(f"{arm} game {g['game_index']}: kwargs mismatch "
                        f"{rep.get('kwargs')} != {spec['kwargs']}")
    if g.get('manifest_id') != manifest['match_id']:
        problems.append(f"{arm} game {g['game_index']}: manifest_id "
                        f"{g.get('manifest_id')!r} != {manifest['match_id']!r}")
    cap = spec['kwargs'].get('depth', 0)
    our_side = 'r' if g['our_color'] == 'red' else 'b'
    for e in g['log']:
        if e['side'] != our_side or e['ply'] == 1:
            continue
        tele = e.get('telemetry')
        if not tele or tele.get('completed_depth') is None:
            problems.append(f"{arm} game {g['game_index']} ply {e['ply']}: "
                            f"missing telemetry")
        elif cap < 90 and tele['completed_depth'] > cap:
            problems.append(f"{arm} game {g['game_index']} ply {e['ply']}: "
                            f"completed_depth {tele['completed_depth']} "
                            f"> cap {cap}")
    return problems


def score_of(g):
    ow = 'red_win' if g['our_color'] == 'red' else 'black_win'
    if g['result'] == ow:
        return 1.0
    return 0.5 if g['result'] == 'draw' else 0.0


def summarize(games):
    w = sum(score_of(g) == 1.0 for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    l = len(games) - w - d
    n = max(1, len(games))
    return {'n': len(games), 'W': w, 'D': d, 'L': l,
            'winrate': w / n, 'score': (w + d / 2) / n}


def depth_dist(games):
    hist = Counter()
    secs = []
    books = 0
    for g in games:
        our_side = 'r' if g['our_color'] == 'red' else 'b'
        for e in g['log']:
            if e['side'] != our_side:
                continue
            tele = e.get('telemetry')
            if not tele:
                continue
            if tele.get('book'):
                books += 1
                continue
            hist[tele['completed_depth']] += 1
            if tele.get('seconds') is not None:
                secs.append(tele['seconds'])
    total = sum(hist.values())
    mean = (sum(d * c for d, c in hist.items()) / total) if total else 0.0
    return {'hist': dict(sorted(hist.items())), 'moves': total,
            'book_moves': books, 'mean_depth': round(mean, 3),
            'max_depth': max(hist) if hist else None,
            'mean_seconds': round(sum(secs) / len(secs), 3) if secs else None}


def main():
    mpath = sys.argv[1] if len(sys.argv) > 1 else 'match_manifest_r35.json'
    gdir = sys.argv[2] if len(sys.argv) > 2 else BASE
    with open(os.path.join(BASE, mpath)) as f:
        manifest = json.load(f)
    files = sorted(glob.glob(os.path.join(gdir, 'dose35-*-game-*.json')))
    games = [json.load(open(fn)) for fn in files]
    print(f'games loaded: {len(games)}')
    problems = []
    for g in games:
        problems.extend(validate_game(g, manifest))
    if problems:
        print(f'VERDICT: INVALID ({len(problems)} problems)')
        for p in problems[:50]:
            print(' -', p)
        sys.exit(1)
    arms = {}
    for name in manifest['arms']:
        arms[name] = {}
        for color in ('red', 'black'):
            sel = [g for g in games
                   if g['arm_report']['arm'] == name
                   and g['our_color'] == color]
            arms[name][color] = summarize(sel)
        pooled = [g for g in games if g['arm_report']['arm'] == name]
        arms[name]['pooled'] = summarize(pooled)
        arms[name]['depth'] = depth_dist(pooled)
    out = {'arms': arms}
    names = sorted(manifest['arms'])
    if len(names) == 2:
        a, b = names[0], names[1]
        diff = (arms[b]['pooled']['score'] - arms[a]['pooled']['score']) * 100
        # 配对差 CI（附带读数）
        sa = {(g['our_color'], g['game_index']): score_of(g)
              for g in games if g['arm_report']['arm'] == a}
        sb = {(g['our_color'], g['game_index']): score_of(g)
              for g in games if g['arm_report']['arm'] == b}
        keys = sorted(set(sa) & set(sb))
        ds = [sb[k] - sa[k] for k in keys]
        if ds:
            m = sum(ds) / len(ds)
            var = sum((x - m) ** 2 for x in ds) / max(1, len(ds) - 1)
            half = 1.96 * math.sqrt(var / len(ds)) * 100
            out['paired'] = {'pairs': len(ds), 'diff_points': m * 100,
                             'ci95': [round(m * 100 - half, 2),
                                      round(m * 100 + half, 2)]}
        out['diff_points'] = round(diff, 2)
        thr = manifest['criterion']['diff_min_points']
        out['criterion'] = manifest['criterion']
        out['verdict'] = ('C-PORT JUSTIFIED' if diff >= thr
                          else 'C-PORT NOT JUSTIFIED')
    print(json.dumps(out, ensure_ascii=False, indent=1))
    with open(os.path.join(BASE, 'round35-summary.json'), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
