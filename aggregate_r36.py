#!/usr/bin/env python3
"""第三十六轮聚合裁决：只认实测遥测（aggregate_r35 的泛化版）。

从棋谱日志复算：每局 arm_report 必须与清单逐项一致（模块/sha256/
kwargs/extra_files），manifest_id 一致；我方每手（除红方第 1 手固定
开局）必须带 telemetry.completed_depth；有限深度臂超限即违规。
任一违规 → INVALID 并列出问题，不给数字。

用法：aggregate_r36.py <manifest.json> <games_dir> <out.json> [mode]
mode=anomaly：按 r36 线 1 预注册判读出定性（defect/drift/none）；
mode=plain：只汇总＋两两配对差 CI，不给定性。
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
    for rel, want in spec.get('extra_files_sha256', {}).items():
        got = (rep.get('extra_files_sha256') or {}).get(rel)
        if got != want:
            problems.append(f"{arm} game {g['game_index']}: extra file "
                            f"{rel} sha mismatch")
    if g.get('manifest_id') != manifest['match_id']:
        problems.append(f"{arm} game {g['game_index']}: manifest_id "
                        f"{g.get('manifest_id')!r} != "
                        f"{manifest['match_id']!r}")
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
            'winrate': round(w / n, 4), 'score': round((w + d / 2) / n, 4)}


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


def paired_diff(games, a, b):
    sa = {(g['our_color'], g['game_index']): score_of(g)
          for g in games if g['arm_report']['arm'] == a}
    sb = {(g['our_color'], g['game_index']): score_of(g)
          for g in games if g['arm_report']['arm'] == b}
    keys = sorted(set(sa) & set(sb))
    ds = [sb[k] - sa[k] for k in keys]
    if not ds:
        return None
    m = sum(ds) / len(ds)
    var = sum((x - m) ** 2 for x in ds) / max(1, len(ds) - 1)
    half = 1.96 * math.sqrt(var / len(ds)) * 100
    return {'pairs': len(ds), 'diff_points': round(m * 100, 2),
            'ci95': [round(m * 100 - half, 2), round(m * 100 + half, 2)]}


def main():
    mpath = sys.argv[1]
    gdir = sys.argv[2]
    outpath = sys.argv[3]
    mode = sys.argv[4] if len(sys.argv) > 4 else 'plain'
    with open(os.path.join(BASE, mpath)) as f:
        manifest = json.load(f)
    prefix = manifest.get('file_prefix', 'dose35')
    files = sorted(glob.glob(os.path.join(gdir, f'{prefix}-*-game-*.json')))
    games = [json.load(open(fn)) for fn in files]
    print(f'games loaded: {len(games)}')
    problems = []
    for g in games:
        problems.extend(validate_game(g, manifest))
    if problems:
        print(f'VERDICT: INVALID ({len(problems)} problems)')
        for p in problems[:50]:
            print(' -', p)
        out = {'verdict': 'INVALID', 'problems': problems[:50]}
        with open(outpath, 'w') as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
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
    out = {'match_id': manifest['match_id'], 'arms': arms, 'paired': {}}
    names = list(manifest['arms'])
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            pd = paired_diff(games, a, b)
            if pd:
                out['paired'][f'{b}-{a}'] = pd
    if mode == 'anomaly':
        cap = arms['CAP6']['pooled']['score']
        u6 = arms['U6']['pooled']['score']
        u24 = arms['U24']['pooled']['score']
        if (cap - u6) * 100 >= 5.0:
            out['verdict'] = 'TIME-MODE DEFECT (H2)'
        elif cap < u6 < u24:
            out['verdict'] = 'CROSS-ROUND DRIFT (H1)'
        else:
            out['verdict'] = 'NO VERDICT (pattern matches neither rule)'
        out['criterion'] = manifest['criterion']
    print(json.dumps(out, ensure_ascii=False, indent=1))
    with open(outpath, 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
