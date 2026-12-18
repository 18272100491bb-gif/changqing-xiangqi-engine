#!/usr/bin/env python3
"""r42 条件预留复核探针。开关逐项照天梯 COMBO（use_book 关，样本非书着）。"""
import argparse, ctypes, json, os, sys, time
from multiprocessing import Pool
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
B=6049792; _CTX={}
def _init():
    import cengine, engine_v516r
    e=cengine.Engine(depth=99,time_limit=None,tt_mode='flat',mate_scan=True,use_book=False,
        node_budget=B,tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,
        nnue=True,nnue_weights='small-net1.bin',nnue_incremental=True)
    e._lib.cs_set_rc.restype=None; e._lib.cs_set_rc.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_int]
    e._lib.cs_rc_json.restype=ctypes.c_char_p
    _CTX['e']=e; _CTX['py']=engine_v516r
def run(row,permille,cap,mode=0):
    e,py=_CTX['e'],_CTX['py']; t=time.time()
    board,color=py.parse_fen(row['fen'])
    e._lib.cs_set_rc(permille,40,mode)
    m,sc=e.best_move(board,color,seen=set(row['seen']),max_nodes=cap)
    rc=json.loads(e._lib.cs_rc_json().decode())
    e._lib.cs_set_rc(0,40,0)
    return {'move':py.move_to_uci(m),'score':sc,'nodes':e.last_stats['nodes'],
            'depth':e.last_stats['completed_depth'],'salvaged':e.last_stats.get('salvaged'),
            'seconds':round(time.time()-t,1),'rc':rc}
def one(row):
    out={'id':row['id'],'stratum':row['stratum'],'arms':{}}
    out['arms']['asp18']=run(row,180,B,mode=1)
    if 'trig' in row['stratum']:
        out['arms']['gift2B']=run(row,0,2*B)
    else:
        out['arms']['rc18']=run(row,180,B)
        out['arms']['asp35']=run(row,350,B,mode=1)
    if row['id']%20==0:
        out['arms']['baseline_check']=run(row,0,B)
    return out
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--shard',default='0/1')
    ap.add_argument('--workers',type=int,default=2); ap.add_argument('--out',required=True)
    ap.add_argument('--limit',type=int,default=0); ap.add_argument('--ids',default='')
    a=ap.parse_args(); i,n=(int(x) for x in a.shard.split('/'))
    rows=[json.loads(l) for l in open(os.path.join(HERE,'r42_budget_positions.jsonl'))]
    if a.ids: rows=[r for r in rows if r['id'] in {int(x) for x in a.ids.split(',')}]
    else: rows=[r for r in rows if r['id']%n==i]
    if a.limit: rows=rows[:a.limit]
    with Pool(a.workers,initializer=_init) as pool, open(a.out,'w') as f:
        for k,r in enumerate(pool.imap_unordered(one,rows)):
            f.write(json.dumps(r)+'\n'); f.flush()
            if k%10==0: print(k+1,'/',len(rows),flush=True)
    print('done',len(rows))
