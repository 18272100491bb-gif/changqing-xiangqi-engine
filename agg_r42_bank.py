#!/usr/bin/env python3
"""r42 银行确认赛聚合：胜/和/负分开、按对 bootstrap、节点守恒审计。"""
import json,glob,sys,random,statistics as st,collections
files=glob.glob(sys.argv[1] if len(sys.argv)>1 else 'gbank42-pair-*.json')
pairs={}
for f in files:
    gs=json.load(open(f)); pairs[gs[0]['pair_id']]=gs
print('pairs',len(pairs))
games=[g for gs in pairs.values() for g in gs]
for label,sel in [('all',games),('bank-red',[g for g in games if g['nnue_color']=='red']),('bank-black',[g for g in games if g['nnue_color']=='black'])]:
    w=sum(g['nn_score']==1 for g in sel); d=sum(g['nn_score']==.5 for g in sel)
    print(label,len(sel),f"{w}W {d}D {len(sel)-w-d}L score={(w+d/2)/len(sel):.2%}")
ps=[sum(g['nn_score'] for g in gs)/2 for gs in pairs.values()]
rng=random.Random(20261219); b=sorted(st.mean(rng.choice(ps) for _ in ps) for _ in range(5000))
print(f"score {st.mean(ps):.2%} paired CI [{b[125]:.2%},{b[4874]:.2%}] criterion: point>=51.5% and CIlo>50%")
# node audit
for arm in ('NN','CTL'):
    tot=[sum(e['telemetry']['nodes'] for e in g['log'] if e.get('telemetry') and e['telemetry']['arm']==arm)/
         max(1,sum(1 for e in g['log'] if e.get('telemetry') and e['telemetry']['arm']==arm)) for g in games]
    ext=sum(1 for g in games for e in g['log'] if e.get('telemetry') and e['telemetry']['arm']==arm and e['telemetry'].get('bank_extended'))
    moves=sum(1 for g in games for e in g['log'] if e.get('telemetry') and e['telemetry']['arm']==arm)
    print(arm,'mean nodes/move',round(st.mean(tot)),'extended',ext,'/',moves)
print(collections.Counter(g['reason'] for g in games))
