#!/usr/bin/env python3
"""第41轮天梯 100 局聚合（云上 aggregate job 跑，也可本地复算）。

逐局验明正身（manifest_id + 我方指纹 + kwargs 含 rootfix 开 + 对手
二进制 sha/限强选项 + seed 在新种子域），不合者标 INVALID 只计数。
报胜/和/负分开、红黑分开、得分率 + Wilson 95%CI、换算 Elo + CI，
并跟上次标定（200 局 23.25%）做差（正态近似，三项方差）。

100 局是快信号不是正式标定：输出里写死 CI 有多宽、不能当新坐标定死。
局数不齐（valid != 期望）时照样写摘要，但非零退出让 run 变红。
用法：python3 agg_ladder_r41.py [产物目录] [输出 json] [期望局数=100]
"""
import glob, json, math, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else BASE
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
    BASE, 'ladder-r41-summary.json')
EXPECT = int(sys.argv[3]) if len(sys.argv) > 3 else 100
MAN = json.load(open(os.path.join(BASE, 'match_manifest_ladder_combo_r41.json')))
ARM = MAN['arms']['COMBO']
WANT_FP = ARM['fingerprint']['nodes']
WANT_KW = ARM['kwargs']
WANT_BIN = MAN['opponent']['binary_sha256']
WANT_ELO = MAN['opponent']['options']['UCI_Elo']
SB = int(MAN['seed_base'])
OLD = MAN['baseline_for_comparison']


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


def fmt(x, nd=1):
    return ('+inf' if x == float('inf') else
            '-inf' if x == float('-inf') else round(x, nd))


def tally(games):
    w = sum(g['result'] == ('red_win' if g['our_color'] == 'red'
                            else 'black_win') for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    return w, d, len(games) - w - d


def block(games):
    w, d, l = tally(games)
    n = len(games)
    p = (w + d / 2) / n
    lo, hi = wilson(p, n)
    return {'n': n, 'w': w, 'd': d, 'l': l,
            'score_rate': round(p, 4),
            'wilson95': [round(lo, 4), round(hi, 4)],
            'elo_diff_vs1800': fmt(elo_diff(p)),
            'elo_diff_ci95': [fmt(elo_diff(lo)), fmt(elo_diff(hi))],
            'equivalent_rating': fmt(1800 + elo_diff(p)),
            'equivalent_rating_ci95': [fmt(1800 + elo_diff(lo)),
                                       fmt(1800 + elo_diff(hi))]}


def score_var(w, d, l):
    """单局得分（1/0.5/0）的方差，除以 n 即得分率方差。"""
    n = w + d + l
    p = (w + d / 2) / n
    return (w * (1 - p) ** 2 + d * (0.5 - p) ** 2 + l * p ** 2) / n


def main():
    games, invalid, seen_idx = [], [], set()
    for fn in sorted(glob.glob(os.path.join(
            SRC, '**', 'results-glc41-COMBO-*.json'), recursive=True)):
        for g in json.load(open(fn)):
            key = (g['our_color'], g['game_index'])
            want_seed = (SB + g['game_index'] if g['our_color'] == 'red'
                         else SB + 400000 + g['game_index'])
            ok = (g.get('manifest_id') == MAN['match_id']
                  and g.get('arm_report', {}).get('fingerprint_nodes')
                  == WANT_FP
                  and g.get('arm_report', {}).get('kwargs') == WANT_KW
                  and g.get('opponent', {}).get('binary_sha256') == WANT_BIN
                  and g.get('opponent', {}).get('options', {}).get(
                      'UCI_Elo') == WANT_ELO
                  and g.get('opponent', {}).get('options', {}).get(
                      'UCI_LimitStrength') is True
                  and g.get('seed') == want_seed)
            if not ok or key in seen_idx:
                invalid.append({'file': os.path.basename(fn),
                                'color': key[0], 'idx': key[1],
                                'dup': key in seen_idx})
                continue
            seen_idx.add(key)
            games.append(g)
    out = {'manifest_id': MAN['match_id'], 'valid': len(games),
           'expected': EXPECT, 'invalid': invalid}
    for color in ('red', 'black'):
        gs = [g for g in games if g['our_color'] == color]
        if gs:
            out[color] = block(gs)
    lines = []
    if games:
        t = out['total'] = block(games)
        reasons = {}
        for g in games:
            r = '非法着' if str(g.get('reason', '')).startswith('非法') \
                else g.get('reason')
            reasons[r] = reasons.get(r, 0) + 1
        out['reasons'] = reasons
        out['avg_plies'] = round(sum(g['plies'] for g in games)
                                 / len(games), 1)
        # 跟上次标定的差：两把独立，正态近似
        p_new, p_old = t['score_rate'], OLD['score_rate']
        se = math.sqrt(score_var(t['w'], t['d'], t['l']) / t['n']
                       + score_var(OLD['w'], OLD['d'], OLD['l']) / OLD['n'])
        delta = p_new - p_old
        out['vs_baseline'] = {
            'baseline': f"{OLD['match_id']} {OLD['n']}局 "
                        f"{OLD['w']}胜{OLD['d']}和{OLD['l']}负 "
                        f"{p_old:.2%} ≈{OLD['equivalent_rating']}",
            'delta_score_points': round(delta * 100, 2),
            'delta_ci95_points': [round((delta - 1.96 * se) * 100, 2),
                                  round((delta + 1.96 * se) * 100, 2)],
            'note': '两把独立抽样，正态近似；同口径唯一变量 rootfix'}
        lo, hi = t['wilson95']
        elo_lo, elo_hi = t['equivalent_rating_ci95']
        width_pts = round((hi - lo) * 100, 1)
        width_elo = (round(elo_hi - elo_lo)
                     if isinstance(elo_lo, (int, float))
                     and isinstance(elo_hi, (int, float)) else '∞')
        out['reading_rule'] = (
            f"100 局快信号，不是正式标定：得分率 95%CI 宽 {width_pts} 个点、"
            f"换算 Elo CI 宽约 {width_elo} 分。读方向不读坐标，"
            f"不许拿这把把新坐标定死；坐标要定死得另跑正式标定局数。")
        for name in ('red', 'black', 'total'):
            if name in out:
                b = out[name]
                lines.append(
                    f"{name} {b['n']}局 {b['w']}胜 {b['d']}和 {b['l']}负 "
                    f"得分率 {b['score_rate']:.1%} "
                    f"CI [{b['wilson95'][0]:.1%}, {b['wilson95'][1]:.1%}] "
                    f"Elo≈{b['equivalent_rating']} "
                    f"CI {b['equivalent_rating_ci95']}")
        lines.append(f"对上次标定差 {out['vs_baseline']['delta_score_points']}"
                     f" 个得分点 CI {out['vs_baseline']['delta_ci95_points']}")
        lines.append(out['reading_rule'])
    with open(OUT, 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('\n'.join(lines))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if len(games) != EXPECT or invalid:
        print(f"AGG INCOMPLETE: valid={len(games)}/{EXPECT} "
              f"invalid={len(invalid)}。摘要已写，退出码非零。")
        sys.exit(1)


if __name__ == '__main__':
    main()
