#!/usr/bin/env python3
"""r42 网络 v2 晋升门聚合:判据照清单(点估计>=53% 且对级 bootstrap 95% CI 下界>50%)。
胜/和/负分开,分红黑、分四式,报两臂 NPS/深度/节点(速度账的实战读数)。
用法: agg_r42_netv2_gate.py 'out-*/gnetv2-pair-*.json'  缺对直接报错,不拿残局判门。"""
import json,glob,sys,random,statistics as st,collections
files=glob.glob(sys.argv[1] if len(sys.argv)>1 else 'gnetv2-pair-*.json')
pairs={}
for f in files:
    gs=json.load(open(f))
    if gs[0]['pair_id'] in pairs: sys.exit(f"duplicate pair {gs[0]['pair_id']} ({f})")
    pairs[gs[0]['pair_id']]=gs
want=int(sys.argv[2]) if len(sys.argv)>2 else 1200
print('pairs',len(pairs),'/',want)
if len(pairs)!=want:
    print('INCOMPLETE, missing',sorted(set(range(want))-set(pairs))[:30]); 
games=[g for gs in pairs.values() for g in gs]
def show(label,sel):
    if not sel: return
    w=sum(g['nn_score']==1 for g in sel); d=sum(g['nn_score']==.5 for g in sel)
    print(f"{label:14s} {len(sel):5d}局 {w}胜 {d}和 {len(sel)-w-d}负 得分 {(w+d/2)/len(sel):.2%}")
show('all(v2)',games)
show('v2-red',[g for g in games if g['nnue_color']=='red'])
show('v2-black',[g for g in games if g['nnue_color']=='black'])
for first in sorted({g['opening_first'] for g in games}):
    show(first,[g for g in games if g['opening_first']==first])
ps=[sum(g['nn_score'] for g in pairs[k])/2 for k in sorted(pairs)]
rng=random.Random(20261219); b=sorted(st.mean(rng.choice(ps) for _ in ps) for _ in range(10000))
lo,hi=b[250],b[9749]; pt=st.mean(ps)
print(f"score {pt:.2%} paired bootstrap 95% CI [{lo:.2%},{hi:.2%}]")
print('CRITERION point>=53% and CIlo>50%:', 'PASS' if (pt>=0.53 and lo>0.50) else 'NOT PASSED',
      '' if len(pairs)==want else '(INCOMPLETE - not a verdict)')
for arm in ('NN','CTL'):
    T=[e['telemetry'] for g in games for e in g['log'] if e.get('telemetry') and e['telemetry']['arm']==arm]
    sec=sum(t['seconds'] or 0 for t in T); nod=sum(t['nodes'] or 0 for t in T)
    print(arm,{'NN':'v2','CTL':'v1'}[arm],'moves',len(T),'nodes/move',round(nod/max(1,len(T))),
          'NPS',round(nod/sec) if sec else None,'depth_med',st.median([t['completed_depth'] for t in T]))
print(collections.Counter(g['reason'] for g in games))
