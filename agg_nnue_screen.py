#!/usr/bin/env python3
"""快筛聚合:完整性先过,才给数字。

CI 按「对」重抽样(200 对 bootstrap 10000 次,种子钉死),不按局——
同一开局的两局不独立,按局算 CI 会假装样本比实际大。
用法: agg_nnue_screen.py [manifest] [results_dir]"""
import collections, glob, json, os, random, statistics as st, sys
BASE = os.path.dirname(os.path.abspath(__file__))
man = json.load(open(os.path.join(BASE, sys.argv[1] if len(sys.argv)>1 else 'nnue_screen_manifest.json')))
root = sys.argv[2] if len(sys.argv)>2 else BASE
files = sorted(glob.glob(os.path.join(root, '**', f"{man['file_prefix']}-pair-*.json"), recursive=True))
pairs = {}
for fn in files:
    games = json.load(open(fn))
    pid = games[0]['pair_id']
    if pid in pairs: print(f"DUPLICATE pair {pid} ({fn}); keeping first")
    else: pairs[pid] = games
problems = []
if sorted(pairs) != list(range(man['pairs'])):
    problems.append(f"pairs {len(pairs)}/{man['pairs']}, missing "
                    f"{sorted(set(range(man['pairs']))-set(pairs))[:10]}")
games = []
for pid, gs in sorted(pairs.items()):
    if len(gs) != 2 or {g['nnue_color'] for g in gs} != {'red','black'}:
        problems.append(f'pair {pid} not red+black')
    if gs[0]['opening_moves'] != gs[1]['opening_moves']:
        problems.append(f'pair {pid} openings differ')
    for g in gs:
        if g['manifest_id'] != man['match_id']: problems.append(f"pair {pid} manifest id")
        if g['node_budget'] != man['node_budget']: problems.append(f"pair {pid} node budget")
        if g['moves'][:8] != g['opening_moves']: problems.append(f"pair {pid} opening not replayed")
        for e in g['log']:
            t = e.get('telemetry')
            if t and t['book']: problems.append(f"pair {pid} book move leaked in")
    games += gs
illegal = [g for g in games if '非法' in g['reason']]
if illegal: problems.append(f"{len(illegal)} illegal-move games")
print(f"pairs={len(pairs)} games={len(games)} problems={problems or 'none'}")
if problems and len(pairs) < man['pairs']:
    print('INCOMPLETE: numbers below are interim, not a verdict')

def wdl(gs):
    w=sum(g['nn_score']==1 for g in gs); d=sum(g['nn_score']==.5 for g in gs)
    return w,d,len(gs)-w-d,(w+d/2)/max(1,len(gs))
for label, gs in (('NN red',[g for g in games if g['nnue_color']=='red']),
                  ('NN black',[g for g in games if g['nnue_color']=='black']),
                  ('TOTAL',games)):
    w,d,l,s = wdl(gs); print(f"{label:9s} {len(gs)}局 {w}W {d}D {l}L score={s:.2%} 纯胜率={w/max(1,len(gs)):.2%}")
pair_scores = [sum(g['nn_score'] for g in gs)/2 for gs in pairs.values()]
rng = random.Random(20271241); n=len(pair_scores)
boots = sorted(sum(rng.choice(pair_scores) for _ in range(n))/n for _ in range(10000))
lo, hi = boots[250], boots[9750]; point = sum(pair_scores)/n
print(f"paired bootstrap 95% CI [{lo:.2%}, {hi:.2%}] (resampling {n} pairs)")
print(f"pair outcomes (NN points per pair): {dict(sorted(collections.Counter(sum(g['nn_score'] for g in gs) for gs in pairs.values()).items()))}")
print(f"reasons: {dict(collections.Counter(g['reason'] for g in games))}")
dup = len(games)-len({tuple(g['moves']) for g in games})
print(f"identical game records: {dup} (mirror smoke expects pairs, real screen expects ~0)")
for arm in ('NN','CTL'):
    ts=[e['telemetry'] for g in games for e in g['log'] if e.get('telemetry',{}).get('arm')==arm]
    if ts:
        nodes=sum(t['nodes'] for t in ts); secs=sum(t['seconds'] for t in ts)
        print(f"{arm} telemetry: {len(ts)} moves, NPS {nodes/secs:,.0f}, "
              f"depth med {st.median(t['completed_depth'] for t in ts)}, sec/move {secs/len(ts):.2f}")
verdict = point >= 0.52 and lo > 0.45
print(f"\nCRITERION (point>=52% and CI lower>45%): point={point:.2%} lower={lo:.2%} -> "
      f"{'值得上 1,200 局晋升门' if verdict else '不上,先回去改网络'}"
      f"{'' if not problems else '  [有完整性问题,此裁决不作数]'}")
out={'manifest_id':man['match_id'],'pairs':len(pairs),'games':len(games),'problems':problems,
     'point':point,'ci95':[lo,hi],'verdict_promote':bool(verdict and not problems)}
json.dump(out, open(os.path.join(BASE,f"agg-{man['file_prefix']}.json"),'w'), ensure_ascii=False, indent=1)
