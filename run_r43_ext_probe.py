#!/usr/bin/env python3
"""r43 难棋延长探针: v2 引擎在 r42 分层样本(1650局面)上跑一条 2.6B
影子轨迹,离线重放各银行/延长策略,候选着法用满血皮卡鱼 d16 补评。
样本分层和总体权重见 round42/budget/sample-meta.json。"""
import argparse, ctypes, gzip, json, os, subprocess, sys, time
from multiprocessing import Pool
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
from sim_bank import simulate, conditions, B
PF=os.path.join(HERE,'pika-elo','pikafish')
_CTX={}
POLICIES={
 'fixedB':dict(cap=B,bank_mode=False),
 'gift2B':dict(cap=2*B,bank_mode=False),
 'bank095':dict(cap=int(.95*B)),'bank100':dict(cap=B),'bank105':dict(cap=int(1.05*B)),
 'bank110':dict(cap=int(1.10*B)),'bank115':dict(cap=int(1.15*B)),'bank122':dict(cap=int(1.22*B)),
 'extC75':dict(cap=B,ext_cap=int(1.8*B),drop_th=75),
 'extC100':dict(cap=B,ext_cap=int(1.8*B),drop_th=100),
 'extC150':dict(cap=B,ext_cap=int(1.8*B),drop_th=150),
 'extC225':dict(cap=B,ext_cap=int(1.8*B),drop_th=225),
 'extC300':dict(cap=B,ext_cap=int(1.8*B),drop_th=300),
 'extP150':dict(cap=B,ext_cap=int(1.8*B),drop_th=150,ext_persist=True),
 'extP150x22':dict(cap=B,ext_cap=int(2.2*B),drop_th=150,ext_persist=True),
 'extP100':dict(cap=B,ext_cap=int(1.8*B),drop_th=100,ext_persist=True),
 'extP300':dict(cap=B,ext_cap=int(1.8*B),drop_th=300,ext_persist=True),
 'extLate150':dict(cap=B,ext_cap=int(1.8*B),drop_th=150,ext_persist=True,min_start_frac=0.25),
 'ext105P150':dict(cap=int(1.05*B),ext_cap=int(1.8*B),drop_th=150,ext_persist=True),
}
class PFish:
    def __init__(self):
        self.p=subprocess.Popen([PF],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1,cwd=os.path.dirname(PF))
        self.send('uci');self.wait('uciok');self.send('setoption name Threads value 1');self.send('setoption name Hash value 128');self.send('isready');self.wait('readyok')
    def send(self,s): self.p.stdin.write(s+'\n');self.p.stdin.flush()
    def wait(self,t):
        while True:
            l=self.p.stdout.readline()
            if t in l: return l
    def eval(self,fen):
        self.send('ucinewgame');self.send('setoption name Clear Hash');self.send('isready');self.wait('readyok')
        self.send(f'position fen {fen}');self.send('go depth 16')
        cp=mate=None;ld=0
        while True:
            l=self.p.stdout.readline()
            if l.startswith('info') and ' score ' in l:
                a=l.split()
                try:
                    d=int(a[a.index('depth')+1]);i=a.index('score');k,v=a[i+1],int(a[i+2])
                except Exception: continue
                if d>=ld: ld=d;cp,mate=(v,None) if k=='cp' else (None,v)
            if l.startswith('bestmove'): break
        if mate is not None: return (1500-10*abs(mate))*(1 if mate>0 else -1) if mate else -1500
        return max(-1500,min(1500,cp or 0))
def _init():
    import cengine, engine_v516r
    e=cengine.Engine(depth=99,time_limit=None,tt_mode='flat',mate_scan=True,use_book=False,
        node_budget=B,tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,
        nnue=True,nnue_weights='small-net2.bin',nnue_incremental=True,nnue_v2=True,node_bank=False)
    e._lib.cs_trace_json.restype=ctypes.c_char_p
    _CTX['e']=e; _CTX['py']=engine_v516r; _CTX['pf']=PFish()
def fen_after(py,fen,uci):
    b,c=py.parse_fen(fen);m=py.uci_to_move(uci);b[m[1]]=b[m[0]];b[m[0]]=None
    return py.to_fen(b,'b' if c=='r' else 'r')
def one(row):
    e,py,pf=_CTX['e'],_CTX['py'],_CTX['pf']; t0=time.time()
    board,color=py.parse_fen(row['fen'])
    e._lib.cs_set_trace(1)
    m,sc=e.best_move(board,color,seen=set(row['seen']),max_nodes=int(2.6*B))
    tr=json.loads(e._lib.cs_trace_json().decode()); e._lib.cs_set_trace(0)
    pol={k:simulate(tr,**kw) for k,kw in POLICIES.items()}
    moves={v['move'] for v in pol.values() if v['move']}
    pika={}
    for mv in moves:
        pika[mv]=pf.eval(fen_after(py,row['fen'],mv))  # 对手视角
    real=None
    if row['id']%50==0:
        import cengine
        e2=cengine.Engine(depth=99,time_limit=None,tt_mode='flat',mate_scan=True,use_book=False,node_budget=B,tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,nnue=True,nnue_weights='small-net2.bin',nnue_incremental=True,nnue_v2=True,node_bank=True)
        m2,sc2=e2.best_move(board,color,seen=set(row['seen']),max_nodes=B)
        real={'move':py.move_to_uci(m2),'score':sc2,'nodes':e2.last_stats['nodes'],'depth':e2.last_stats['completed_depth']}
    return {'real_bankB':real,'id':row['id'],'stratum':row['stratum'],'cond':conditions(tr),
            'policies':pol,'pika_after':pika,'trace':tr,
            'seconds':round(time.time()-t0,1)}
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--shard',default='0/1')
    ap.add_argument('--workers',type=int,default=4); ap.add_argument('--out',required=True)
    ap.add_argument('--limit',type=int,default=0)
    a=ap.parse_args(); i,n=(int(x) for x in a.shard.split('/'))
    rows=[json.loads(l) for l in open(os.path.join(HERE,'r42_budget_positions.jsonl'))]
    rows=[r for r in rows if r['id']%n==i]
    if a.limit: rows=rows[:a.limit]
    with Pool(a.workers,initializer=_init) as pool, gzip.open(a.out,'wt') as f:
        for k,r in enumerate(pool.imap_unordered(one,rows)):
            f.write(json.dumps(r)+'\n'); f.flush()
            if k%10==0: print(k+1,'/',len(rows),flush=True)
    print('done',len(rows))
