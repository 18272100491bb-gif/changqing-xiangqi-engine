#!/usr/bin/env python3
"""真人根叶面采样(华为):每根400万节点重搜,探针只收最后一个真完成迭代的
qsearch stand-pat 叶面,每根蓄水池80。引擎开关/预算/探针逐字沿用
round44/leaf-pilot/sample_shard.py,只是根来自世象联真人对局而不是自对弈。
断点续:每500根一块,块文件写完才算数,重跑跳过已完成的块。"""
import ctypes, json, gzip, os, sys, time, hashlib
from multiprocessing import Pool
BASE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE,'engine'))
HARV=int(os.environ.get('LEAF_HARV_NODES','4000000'))
K=int(os.environ.get('LEAF_K','80'))
CHUNK=int(os.environ.get('LEAF_CHUNK','500'))
PROCS=int(os.environ.get('LEAF_PROCS','7'))
LIMIT=int(os.environ.get('LEAF_LIMIT_ROOTS','0'))  # 冒烟用,0=全量
KW=dict(depth=99,time_limit=None,tt_mode='flat',mate_scan=True,use_book=False,
 tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,nnue=True,
 nnue_weights='small-net2.bin',nnue_incremental=True,nnue_v2=True,rep_split=2,
 node_bank=True,bank_ext_fix=True,black_book=False,red_book=False,qcheck=1,
 qcheck_hang=1,qthreat=0,qcheck_qdmax=-1,qcheck_evmax=0,threat_ext=0,
 bank_debt_guard=True,rules=False)
PIECES='RNBAKCP'+'rnbakcp'
def board_fen(raw, stm):
    b=[None]*90
    for i,c in enumerate(raw):
        if c>=0: b[i]=PIECES[c]
    rows=[]
    for y in range(10):
        row=''; e=0
        for x in range(9):
            q=b[y*9+x]
            if q is None: e+=1
            else:
                if e: row+=str(e); e=0
                row+=q
        if e: row+=str(e)
        rows.append(row)
    return '/'.join(rows)+(' w' if stm==0 else ' b')
def one(r):
    import cengine, engine_v516r as ev
    lib=cengine._load()
    lib.cs_leaf_set.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_ulonglong]
    lib.cs_leaf_count.restype=ctypes.c_int; lib.cs_leaf_seen_total.restype=ctypes.c_longlong
    lib.cs_leaf_iter_depth.restype=ctypes.c_int
    t0=time.time()
    b,c=ev.parse_fen(r['fen'])
    e=cengine.Engine(node_budget=HARV,**KW)
    seed=int(hashlib.sha256(f"human-leaf|{r['root_id']}".encode()).hexdigest()[:15],16)|1
    lib.cs_leaf_set(1,K,seed)
    mv,sc=e.best_move(list(b),c,seen=set(r['seen']))
    n=lib.cs_leaf_count()
    buf=(ctypes.c_byte*90)(); meta=(ctypes.c_int*8)(); leaves=[]
    for i in range(n):
        lib.cs_leaf_get(i,buf,meta); m=list(meta)
        leaves.append(dict(root_id=r['root_id'],game_id=r['game_id'],split=r['split'],
            root_ply=r['ply'],fen=board_fen(list(buf),m[0]),stm=m[0],ply=m[1],qd=m[2],
            alpha=m[3],beta=m[4],stand=m[5],iter=m[6],qcl=m[7]))
    lib.cs_leaf_set(0,0,0)
    return dict(root_id=r['root_id'],game_id=r['game_id'],split=r['split'],ply=r['ply'],
        fen=r['fen'],result_red=r['result_red'],result_known=r['result_known'],
        year=r['year'],group=r['group'],search_score=sc,
        completed=e.last_stats.get('completed_depth'),nodes=int(e.nodes),
        leaf_iter=lib.cs_leaf_iter_depth(),leaf_visits=int(lib.cs_leaf_seen_total()),
        leaf_n=n,secs=round(time.time()-t0,2),leaves=leaves)
def main():
    roots=json.load(gzip.open(os.path.join(BASE,'roots.json.gz'),'rt'))
    if LIMIT: roots=roots[:LIMIT]
    out=os.path.join(BASE,'sample-out'); os.makedirs(out,exist_ok=True)
    chunks=[roots[i:i+CHUNK] for i in range(0,len(roots),CHUNK)]
    print(f"roots {len(roots)} chunks {len(chunks)} harv {HARV} K {K} procs {PROCS}",flush=True)
    t0=time.time()
    for ci,ch in enumerate(chunks):
        path=os.path.join(out,f'chunk{ci:03d}.json.gz')
        if os.path.exists(path):
            print(f"chunk {ci}/{len(chunks)} skip (done)",flush=True); continue
        tc=time.time()
        with Pool(PROCS) as p: res=p.map(one,ch,chunksize=4)
        tmp=path+'.tmp'
        with gzip.open(tmp,'wt') as fh: json.dump(res,fh,ensure_ascii=False)
        os.replace(tmp,path)
        done=sum(1 for j in range(len(chunks)) if os.path.exists(os.path.join(out,f'chunk{j:03d}.json.gz')))
        print(f"chunk {ci}/{len(chunks)} done {len(res)} roots {sum(r['leaf_n'] for r in res)} leaves "
              f"{time.time()-tc:.0f}s | progress {done}/{len(chunks)} elapsed {(time.time()-t0)/60:.1f}min",flush=True)
    print('SAMPLE_DONE',round(time.time()-t0),'s',flush=True)
if __name__=='__main__': main()
