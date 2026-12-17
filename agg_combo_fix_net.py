#!/usr/bin/env python3
"""组合验证聚合(FIX+网络 vs FIX;自晋升门聚合派生,加根层开关完整性检查与 root_source/band 分布报告,判据口径逐字不变):完整性先过,才给数字。判据赛前写死在清单:
网络得分率点估计 >=53% 且按对 bootstrap 95% CI 下界 >50%,两条都过才算过门。
CI 按对重抽样 20000 次,种子钉死。用法: agg_nnue_promotion.py [manifest] [results_dir]"""
import collections, glob, json, os, random, statistics as st, sys, math
BASE=os.path.dirname(os.path.abspath(__file__))
man=json.load(open(os.path.join(BASE, sys.argv[1] if len(sys.argv)>1 else 'combo_fix_net_manifest.json')))
root=sys.argv[2] if len(sys.argv)>2 else BASE
files=sorted(glob.glob(os.path.join(root,'**',f"{man['file_prefix']}-pair-*.json"),recursive=True))
pairs={}
for fn in files:
    games=json.load(open(fn)); pid=games[0]['pair_id']
    if pid in pairs: print(f"DUPLICATE pair {pid} ({fn}); keeping first")
    else: pairs[pid]=games
problems=[]
if sorted(pairs)!=list(range(man['pairs'])):
    problems.append(f"pairs {len(pairs)}/{man['pairs']}, missing {sorted(set(range(man['pairs']))-set(pairs))[:10]}")
openings=json.load(open(os.path.join(BASE,man['openings_file'])))['openings']
games=[]
for pid,gs in sorted(pairs.items()):
    if len(gs)!=2 or {g['nnue_color'] for g in gs}!={'red','black'}: problems.append(f'pair {pid} not red+black')
    if gs[0]['opening_moves']!=gs[1]['opening_moves']: problems.append(f'pair {pid} openings differ')
    if gs[0]['opening_moves']!=openings[pid]['moves']: problems.append(f'pair {pid} opening != book')
    for g in gs:
        if g['manifest_id']!=man['match_id']: problems.append(f"pair {pid} manifest id")
        if g['moves'][:8]!=g['opening_moves']: problems.append(f"pair {pid} opening not replayed")
        if g.get('time_limit')!=man['time_limit']: problems.append(f"pair {pid} time limit")
        d=g.get('inc_counters_pair_delta') or {}
        if not(d.get('makes_tracked',0)>0 and d.get('inc_evals',0)>0): problems.append(f"pair {pid} inc counters {d}")
        ar=g.get('arm_report',{})
        if ar.get('CTL',{}).get('fingerprint_nodes')!=[85393,37806,108504]: problems.append(f"pair {pid} CTL fp")
        if ar.get('NN',{}).get('kwargs',{}).get('nnue_incremental') is not True: problems.append(f"pair {pid} NN inc kwarg")
        for _arm in ('NN','CTL'):
            _kw=ar.get(_arm,{}).get('kwargs',{})
            if _kw.get('rootfix') is not True or _kw.get('rootreserve') is not False: problems.append(f"pair {pid} {_arm} root kwargs")
        for e in g['log']:
            t=e.get('telemetry')
            if t and t['book']: problems.append(f"pair {pid} book move leaked")
    games+=gs
illegal=[g for g in games if '非法' in g['reason']]
if illegal: problems.append(f"{len(illegal)} illegal-move games")
problems=sorted(set(problems))
print(f"pairs={len(pairs)} games={len(games)} problems={problems[:20] or 'none'}")
if len(pairs)<man['pairs']: print('INCOMPLETE: numbers below are interim, not a verdict')
def wdl(gs):
    w=sum(g['nn_score']==1 for g in gs); d=sum(g['nn_score']==.5 for g in gs)
    return w,d,len(gs)-w-d,(w+d/2)/max(1,len(gs))
rows={}
for label,gs in (('NN red',[g for g in games if g['nnue_color']=='red']),
                 ('NN black',[g for g in games if g['nnue_color']=='black']),('TOTAL',games)):
    w,d,l,s=wdl(gs); rows[label]={'n':len(gs),'W':w,'D':d,'L':l,'score':s}
    print(f"{label:9s} {len(gs)}局 {w}W {d}D {l}L score={s:.2%} 纯胜率={w/max(1,len(gs)):.2%}")
for first in sorted({g['opening_first'] for g in games}):
    gs=[g for g in games if g['opening_first']==first]; w,d,l,s=wdl(gs)
    gr=[g for g in gs if g['nnue_color']=='red']; gb=[g for g in gs if g['nnue_color']=='black']
    rows[first]={'n':len(gs),'W':w,'D':d,'L':l,'score':s,'red_score':wdl(gr)[3],'black_score':wdl(gb)[3],
                 'red_WDL':wdl(gr)[:3],'black_WDL':wdl(gb)[:3]}
    print(f"{first:9s} {len(gs)}局 {w}W {d}D {l}L score={s:.2%} (NN红 {wdl(gr)[3]:.2%} {wdl(gr)[:3]} / NN黑 {wdl(gb)[3]:.2%} {wdl(gb)[:3]})")
pair_scores=[sum(g['nn_score'] for g in gs)/2 for gs in pairs.values()]
rng=random.Random(21191241); n=len(pair_scores)
boots=sorted(sum(rng.choice(pair_scores) for _ in range(n))/n for _ in range(20000))
lo,hi=boots[500],boots[19500]; point=sum(pair_scores)/n
print(f"paired bootstrap 95% CI [{lo:.2%}, {hi:.2%}] (resampling {n} pairs, 20000x, seed 21191241)")
print(f"pair outcomes: {dict(sorted(collections.Counter(sum(g['nn_score'] for g in gs) for gs in pairs.values()).items()))}")
print(f"reasons: {dict(collections.Counter(g['reason'] for g in games))}")
print(f"identical game records: {len(games)-len({tuple(g['moves']) for g in games})}")
print(f"plies median {st.median(g['plies'] for g in games)} mean {st.mean(g['plies'] for g in games):.1f}")
elo=-400*math.log10(1/point-1) if 0<point<1 else None
print(f"rough Elo (same-time): {elo:+.0f}")
tele={}
for arm in ('NN','CTL'):
    ts=[e['telemetry'] for g in games for e in g['log'] if e.get('telemetry',{}).get('arm')==arm]
    nodes=sum(t['nodes'] for t in ts); secs=sum(t['seconds'] for t in ts)
    tele[arm]={'moves':len(ts),'nps':nodes/secs,'nodes_per_move':nodes/len(ts),'sec_per_move':secs/len(ts),
               'depth_median':st.median(t['completed_depth'] for t in ts),
               'depth_mean':st.mean(t['completed_depth'] for t in ts),
               'depth_dist':dict(sorted(collections.Counter(t['completed_depth'] for t in ts).items()))}
    print(f"{arm} telemetry: {len(ts)} moves, NPS {nodes/secs:,.0f}, nodes/move {nodes/len(ts):,.0f}, "
          f"depth med {tele[arm]['depth_median']} mean {tele[arm]['depth_mean']:.2f}, sec/move {secs/len(ts):.2f}")
    print(f"  depth dist {tele[arm]['depth_dist']}")
rootstats={}
for arm in ('NN','CTL'):
    ts=[e['telemetry'] for g in games for e in g['log'] if e.get('telemetry',{}).get('arm')==arm]
    rootstats[arm]={'source_dist':dict(sorted(collections.Counter(str(t.get('root_source')) for t in ts).items())),
                    'band_dist':dict(sorted(collections.Counter(str(t.get('root_band')) for t in ts).items())),
                    'non_pv_moves':sum(1 for g in games for e in g['log'] if e.get('telemetry',{}).get('arm')==arm and e['telemetry'].get('root_pv') and e['move']!=e['telemetry']['root_pv'])}
    print(f"{arm} root: {rootstats[arm]}")
inc_tot={k:sum(gs[0]['inc_counters_pair_delta'][k] for gs in pairs.values()) for k in ('makes_tracked','inc_evals','acc_levels_computed')}
print(f"incremental counters total (all pairs): {inc_tot}")
c1=point>=0.53; c2=lo>0.50; verdict=c1 and c2
print(f"\nCRITERION (point>=53% AND CI lower>50%): point={point:.2%} ({'过' if c1 else '不过'}) lower={lo:.2%} ({'过' if c2 else '不过'}) -> "
      f"{'过门(但不翻默认,等教练点头)' if verdict else '没过门'}{'' if not problems else '  [有完整性问题,此裁决不作数]'}")
out={'manifest_id':man['match_id'],'pairs':len(pairs),'games':len(games),'problems':problems,'rows':rows,
     'point':point,'ci95':[lo,hi],'elo_rough':elo,'telemetry':tele,'root_stats':rootstats,'inc_counters_total':inc_tot,
     'criterion':{'point_ge_53':c1,'ci_lower_gt_50':c2,'passed':bool(verdict and not problems)}}
json.dump(out,open(os.path.join(BASE,f"agg-{man['file_prefix']}.json"),'w'),ensure_ascii=False,indent=1)
