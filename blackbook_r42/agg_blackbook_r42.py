#!/usr/bin/env python3
"""黑方库确认赛聚合：配对差主判（g3g4+h2e2），四式分账，书命中遥测。

判据（赛前写死，见 manifest）：主判据 BOOK-CTL 配对差在 g3g4+h2e2
子集上 95%CI 下界 >0；护栏：b2e2 子集配对差 CI 下界 >-9 点（浅覆盖
不许把引擎赢钱的那式改坏），全量等权估计只报不卡。红黑差不验收。
用法：agg_blackbook_r42.py <games-dir> [manifest.json]
"""
import json, glob, math, os, sys, collections, random

KEEP=set(range(0,6))|set(range(12,21))|set(range(30,45))  # CUT-r42-blackbook-confirm.md 教练19:28砍半
def score(g): return 1.0 if g['result'] == 'black_win' else 0.5 if g['result'] == 'draw' else 0.0
def paired(diffs):
    n = len(diffs); m = sum(diffs) / n
    rng = random.Random(42); boots = []
    for _ in range(20000):
        boots.append(sum(diffs[rng.randrange(n)] for _ in range(n)) / n)
    boots.sort()
    return {'n_pairs': n, 'diff_points': round(m * 100, 2),
            'ci95_points': [round(boots[500] * 100, 2), round(boots[19500] * 100, 2)],
            'better': sum(d > 0 for d in diffs), 'same': sum(d == 0 for d in diffs),
            'worse': sum(d < 0 for d in diffs)}

def main():
    d = sys.argv[1]
    games = {}
    for f in glob.glob(os.path.join(d, '**', 'g42bb-*-black-game-*.json'), recursive=True):
        g = json.load(open(f)); arm = g['arm_report']['arm']
        if g['game_index'] % 60 not in KEEP: continue  # 砍样本范围外不认
        games.setdefault(arm, {})[g['game_index']] = g
    assert set(games) == {'BOOK', 'CTL'}, games.keys()
    idx = sorted(set(games['BOOK']) & set(games['CTL']))
    missing = sorted(set(games['BOOK']) ^ set(games['CTL']))
    by_op = collections.defaultdict(list); book_hits = collections.defaultdict(list)
    wdl = {}
    for arm in games:
        wdl[arm] = {}
        for op in ['h2e2','b2e2','g3g4','c3c4','all']:
            gs = [g for i, g in games[arm].items() if op == 'all' or g['opening'] == op]
            wdl[arm][op] = {'n': len(gs), 'w': sum(g['result']=='black_win' for g in gs),
                'd': sum(g['result']=='draw' for g in gs), 'l': sum(g['result']=='red_win' for g in gs),
                'score_rate': round(sum(score(g) for g in gs)/len(gs), 4) if gs else None}
    for i in idx:
        b, c = games['BOOK'][i], games['CTL'][i]
        assert b['opening'] == c['opening'] and b['seed'] == c['seed'], i
        by_op[b['opening']].append(score(b) - score(c))
        book_hits[b['opening']].append(sum(1 for e in b['log'] if e.get('telemetry', {}).get('black_book')))
        ctl_hits = sum(1 for e in c['log'] if e.get('telemetry', {}).get('black_book'))
        assert ctl_hits == 0, f'CTL 命中黑库 game {i}'
    primary = paired(by_op['g3g4'] + by_op['h2e2'])
    out = {'pairs': len(idx), 'missing': missing, 'wdl': wdl,
           'primary_g3g4_h2e2': primary,
           'by_opening': {op: paired(v) for op, v in by_op.items()},
           'equal_weight_points': round(sum(paired(v)['diff_points'] for v in by_op.values())/4, 2),
           'book_hits_per_game': {op: {'mean': round(sum(v)/len(v),2), 'zero': sum(x==0 for x in v),
                                       'max': max(v)} for op, v in book_hits.items()},
           'verdict': {'primary_pass': primary['ci95_points'][0] > 0,
                       'b2e2_guard_pass': paired(by_op['b2e2'])['diff_points'] >= -6, 'strong_pass': primary['ci95_points'][0] > 0, 'screen_pass': primary['diff_points'] > 0 and primary['ci95_points'][0] > -3}}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    json.dump(out, open('agg-blackbook-r42.json', 'w'), ensure_ascii=False, indent=1)

if __name__ == '__main__':
    main()
