#!/usr/bin/env python3
"""聚合皮卡鱼1800自打自：先手得分率+区间、折分、四开局、镜像对照、重复局。

区间用胜/和/负三项分布（同 final-1100-r41.md 主口径），Wilson 附报。
用法：python3 agg_selfplay_r41.py <棋谱根目录> <输出json> [期望局数]
"""
import collections, glob, json, math, os, sys

root, out = sys.argv[1], sys.argv[2]
expected = int(sys.argv[3]) if len(sys.argv) > 3 else 1200
files = sorted(glob.glob(os.path.join(root, '**', 'gsp18-game-*.json'), recursive=True))
games, seen_idx, invalid = [], {}, []
for f in files:
    g = json.load(open(f))
    i = g['game_index']
    if i in seen_idx:
        invalid.append(f'局号{i}重复: {f} vs {seen_idx[i]}'); continue
    seen_idx[i] = f; games.append(g)
games.sort(key=lambda g: g['game_index'])
missing = [i for i in range(expected) if i not in seen_idx]
for g in games:
    if g['opening'] != ['h2e2', 'b2e2', 'g3g4', 'c3c4'][g['game_index'] % 4]:
        invalid.append(f"局{g['game_index']}开局{g['opening']}不对轮换")
    if not g['moves'] or g['moves'][0] != g['opening']:
        invalid.append(f"局{g['game_index']}首着不是强制开局")


def stats(gs):
    n = len(gs)
    w = sum(g['result'] == 'red_win' for g in gs)
    d = sum(g['result'] == 'draw' for g in gs)
    l = n - w - d
    if n == 0:
        return {'n': 0}
    s = (w + d / 2) / n
    var = (w / n + 0.25 * d / n - s * s) / n          # 三项分布
    se = math.sqrt(max(var, 0))
    z = 1.96
    den = 1 + z * z / n                                # Wilson(把和棋算半胜，保守)
    c = (s + z * z / (2 * n)) / den
    h = z * math.sqrt(s * (1 - s) / n + z * z / (4 * n * n)) / den
    elo = lambda x: 400 * math.log10(x / (1 - x)) if 0 < x < 1 else None
    lo, hi = s - z * se, s + z * se
    return {'n': n, 'red_wins': w, 'draws': d, 'black_wins': l,
            'red_score_rate': round(s, 5), 'draw_rate': round(d / n, 5),
            'ci95_trinomial': [round(lo, 5), round(hi, 5)],
            'ci95_halfwidth_pts': round(z * se * 100, 2),
            'wilson95': [round(c - h, 5), round(c + h, 5)],
            'first_move_elo_F': round(elo(s), 1),
            'F_ci95': [round(elo(lo), 1), round(elo(hi), 1)],
            'equal_engine_red_minus_black_2F': round(2 * elo(s), 1),
            'twoF_ci95': [round(2 * elo(lo), 1), round(2 * elo(hi), 1)],
            'avg_plies': round(sum(g['plies'] for g in gs) / n, 1),
            'reasons': dict(collections.Counter(g['reason'] for g in gs))}


def diff(a, b):
    """两个独立样本得分率之差（三项分布标准误）。"""
    def mv(gs):
        n = len(gs); w = sum(g['result'] == 'red_win' for g in gs)
        d = sum(g['result'] == 'draw' for g in gs); s = (w + d / 2) / n
        return s, (w / n + 0.25 * d / n - s * s) / n
    sa, va = mv(a); sb, vb = mv(b); se = math.sqrt(va + vb)
    return {'diff_pts': round((sa - sb) * 100, 2),
            'ci95_pts': [round((sa - sb - 1.96 * se) * 100, 2),
                         round((sa - sb + 1.96 * se) * 100, 2)],
            'z': round((sa - sb) / se, 2) if se else None}


by_open = {o: [g for g in games if g['opening'] == o]
           for o in ('h2e2', 'b2e2', 'g3g4', 'c3c4')}
seqs = collections.Counter(tuple(g['moves']) for g in games)
dups = {str(k[:6]): v for k, v in seqs.items() if v > 1}
uniq, kept = [], set()
for g in games:
    k = tuple(g['moves'])
    if k not in kept:
        kept.add(k); uniq.append(g)
prefix = lambda k: len({tuple(g['moves'][:k]) for g in games})
hosts = []
for f in sorted(glob.glob(os.path.join(root, '**', 'host.json'), recursive=True)):
    try: hosts.append(json.load(open(f)))
    except Exception: pass

summary = {
    'match_id': 'r41-pika1800-selfplay', 'valid': len(games),
    'expected': expected, 'missing': missing, 'invalid': invalid,
    'overall': stats(games),
    'by_opening': {o: stats(gs) for o, gs in by_open.items()},
    'mirror_cannon_b2e2_minus_h2e2': diff(by_open['b2e2'], by_open['h2e2']),
    'mirror_pawn_c3c4_minus_g3g4': diff(by_open['c3c4'], by_open['g3g4']),
    'cannon_vs_pawn': diff(by_open['h2e2'] + by_open['b2e2'],
                           by_open['g3g4'] + by_open['c3c4']),
    'duplicates': {'unique_sequences': len(seqs), 'dup_groups': len(dups),
                   'max_dup': max(seqs.values()) if seqs else 0,
                   'unique_prefix_6plies': prefix(6),
                   'unique_prefix_10plies': prefix(10),
                   'dedup_overall': stats(uniq)},
    'black_first_reply_by_opening': {
        o: dict(collections.Counter(g['moves'][1] for g in gs if len(g['moves']) > 1)
                .most_common()) for o, gs in by_open.items()},
    'hosts': hosts,
    'our_ladder_reference': {'red_elo': 1889, 'black_elo': 1729,
                             'red_minus_black': 160, 'n': 1100,
                             'source': 'final-1100-r41.md'},
}
o = summary['overall']
if o.get('n'):
    summary['decomposition'] = {
        'our_gap': 160, 'first_move_2F': o['equal_engine_red_minus_black_2F'],
        'twoF_ci95': o['twoF_ci95'],
        'excess_gap': round(160 - o['equal_engine_red_minus_black_2F'], 1),
        'excess_ci95_firstmove_only': [round(160 - o['twoF_ci95'][1], 1),
                                       round(160 - o['twoF_ci95'][0], 1)],
        'note': '区间只含对照组抽样误差；咱160本身也有误差(红黑各550局)，报告里合并。'}
with open(out, 'w') as f:
    json.dump(summary, f, ensure_ascii=False, indent=1)
print(json.dumps({k: summary[k] for k in
                  ('valid', 'expected', 'missing', 'invalid', 'overall',
                   'mirror_cannon_b2e2_minus_h2e2', 'decomposition')
                  if k in summary}, ensure_ascii=False, indent=1))
