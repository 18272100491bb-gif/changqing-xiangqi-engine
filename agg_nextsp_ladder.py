#!/usr/bin/env python3
"""2100轮 nextsp 本人天梯聚合：读 results-nextsp-*.json，
逐局验明正身（我方指纹 + 对手 sha/选项 + manifest_id），不合者标
INVALID 并剔除（只计数、不给数字）。合规局按红/黑/总计给胜和负、
得分率与 Wilson 95%CI，并换算相对 2000 档的等效分差
Δ = 400*log10(p/(1-p))（单调变换，CI 端点同法换算）。
用法：python3 agg_nextsp_ladder.py [产物目录] [输出 json]"""
import glob, json, math, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else BASE
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
    BASE, 'nextsp-ladder-summary.json')
MAN = json.load(open(os.path.join(BASE, 'match_manifest_nextsp_ladder1536.json')))
WANT_FP = MAN['arms']['COMBO44']['fingerprint']['nodes']
WANT_BIN = MAN['opponent']['binary_sha256']
WANT_ELO = MAN['opponent']['options']['UCI_Elo']


def wilson(p, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def elo_diff(p):
    if p <= 0:
        return float('-inf')
    if p >= 1:
        return float('inf')
    return 400 * math.log10(p / (1 - p))


def fmt_elo(x):
    if x == float('inf'):
        return '+inf'
    if x == float('-inf'):
        return '-inf'
    return round(x, 1)


def tally(games):
    w = sum(g['result'] == ('red_win' if g['our_color'] == 'red'
                            else 'black_win') for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    return w, d, len(games) - w - d


def main():
    games, invalid = [], []
    seen_idx = set()
    for fn in sorted(glob.glob(os.path.join(SRC, '**', 'results-nextsp-*.json'),
                               recursive=True)):
        for g in json.load(open(fn)):
            key = (g['our_color'], g['game_index'])
            ok = (g.get('manifest_id') == MAN['match_id']
                  and g.get('arm_report', {}).get('fingerprint_nodes')
                  == WANT_FP
                  and g.get('opponent', {}).get('binary_sha256') == WANT_BIN
                  and g.get('opponent', {}).get('options', {}).get(
                      'UCI_Elo') == WANT_ELO
                  and g.get('opponent', {}).get('options', {}).get(
                      'UCI_LimitStrength') is True)
            if not ok:
                invalid.append({'file': os.path.basename(fn),
                                'color': key[0], 'idx': key[1]})
                continue
            if key in seen_idx:
                invalid.append({'file': os.path.basename(fn),
                                'color': key[0], 'idx': key[1],
                                'dup': True})
                continue
            seen_idx.add(key)
            games.append(g)
    out = {'manifest_id': MAN['match_id'], 'valid': len(games),
           'invalid': invalid}
    for color in ('red', 'black'):
        gs = [g for g in games if g['our_color'] == color]
        if gs:
            w, d, l = tally(gs)
            out[color] = {'n': len(gs), 'w': w, 'd': d, 'l': l,
                          'score_rate': (w + d / 2) / len(gs)}
    if games:
        w, d, l = tally(games)
        n = len(games)
        p = (w + d / 2) / n
        lo, hi = wilson(p, n)
        out['total'] = {'n': n, 'w': w, 'd': d, 'l': l, 'score_rate': p,
                        'wilson95': [lo, hi],
                        'elo_diff_vs2000': fmt_elo(elo_diff(p)),
                        'elo_diff_ci95': [fmt_elo(elo_diff(lo)),
                                          fmt_elo(elo_diff(hi))],
                        'equivalent_rating': fmt_elo(2000 + elo_diff(p)),
                        'equivalent_rating_ci95': [
                            fmt_elo(2000 + elo_diff(lo)),
                            fmt_elo(2000 + elo_diff(hi))]}
    with open(OUT, 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
