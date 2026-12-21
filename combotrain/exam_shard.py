#!/usr/bin/env python3
"""325手搜索考卷一片:每个局面把实走/正招分别落下去,用锁定配置真搜索子局面
(各20000节点,关书关银行),旧网 join15 和新网 initiative 各一遍。
读数是引擎自己眼里正招比实走好多少(咱分,走棋方视角);皮卡鱼真相=2.8*loss_cp。
只比这两招,不问引擎自由选着选了啥——自由选着选到第三招没标签,判不了。"""
import json, os, sys, time
B=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,os.path.join(B,'engine'))
import cengine
idx,total=int(sys.argv[1]),int(sys.argv[2]); out=sys.argv[3]
pos=json.load(open(os.path.join(B,'exam-positions.json')))
mine=[p for i,p in enumerate(pos) if i%total==idx]
cfg=json.load(open(os.path.join(B,'config-locked.json')))
engines={}
for name,net in [('old','join15-net.bin'),('new','initiative-net.bin')]:
    kw=dict(cfg); kw.update(nnue_weights=net,use_book=False,black_book=False,red_book=False,
                            node_budget=0,node_bank=False)
    engines[name]=cengine.Engine(depth=14,time_limit=0,**kw)
def child(fen,uci):
    board,turn=cengine.parse_fen(fen); mv=cengine.uci_to_move(uci)
    assert mv in cengine.legal_moves(board,turn),(fen,uci)
    board[mv[1]]=board[mv[0]]; board[mv[0]]=None
    return board,('b' if turn=='r' else 'r')
rows=[]; t0=time.time(); secs={'old':0.0,'new':0.0}
for k,p in enumerate(mine):
    row=dict(p)
    for name,e in engines.items():
        for which in ('played','best'):
            bd,turn=child(p['fen'],p[which])
            _t=time.time(); mv,sc=e.best_move(list(bd),turn,max_nodes=20000); secs[name]+=time.time()-_t
            row[f'{name}_{which}']=-sc if mv else 100000  # 子局面无着=走棋方赢
            row[f'{name}_{which}_nodes']=e.last_stats.get('nodes')
    rows.append(row)
    if k%20==0: print(idx,k,'/',len(mine),round(time.time()-t0,1),flush=True)
os.makedirs(os.path.dirname(os.path.abspath(out)),exist_ok=True)
json.dump(rows,open(out,'w'),ensure_ascii=False)
json.dump(secs,open(out+'.secs.json','w'))
print('shard',idx,'n',len(rows),'secs',round(time.time()-t0,1),secs)
