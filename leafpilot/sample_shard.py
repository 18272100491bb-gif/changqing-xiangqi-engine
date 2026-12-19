#!/usr/bin/env python3
"""真叶面试点采样片:新鲜自对弈(书关,银行开),间隔根局面用大预算重搜,
探针收最后一个真完成迭代的 qsearch stand-pat 叶面蓄水池。设计见 prereg.md。
用法 sample_shard.py <shard> <total> <procs>  读同目录 games.json,写 OUT_DIR"""
import ctypes, json, os, sys, time, hashlib
from multiprocessing import Pool
BASE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE,'engine'))
PLAY=int(os.environ.get('LEAF_PLAY_NODES','600000'))
HARV=int(os.environ.get('LEAF_HARV_NODES','4000000'))
K=int(os.environ.get('LEAF_K','80'))
MAXPLY=200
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
def play(g):
    import cengine, engine_v516r as ev
    lib=cengine._load()
    lib.cs_leaf_set.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_ulonglong]
    lib.cs_leaf_count.restype=ctypes.c_int; lib.cs_leaf_seen_total.restype=ctypes.c_longlong
    lib.cs_leaf_iter_depth.restype=ctypes.c_int
    t0=time.time()
    board,side=ev.parse_fen(ev.START_FEN)
    moves=list(g['opening_moves']); positions=[]
    for u in moves:
        positions.append(ev.to_fen(board,side))
        mv=ev.uci_to_move(u); board[mv[1]]=board[mv[0]]; board[mv[0]]=None
        side='b' if side=='r' else 'r'
    engines={c:cengine.Engine(node_budget=PLAY,**KW) for c in 'rb'}
    seen={}; result='draw'; reason='ply_cap'; roots=[]
    offset=10+ (g['game']*7)%10   # 根起始 ply 10..19,之后每 10 半步一个
    while len(moves)<MAXPLY:
        fen=ev.to_fen(board,side); positions.append(fen)
        legal=ev.legal_moves(board,side)
        if not legal:
            result='black_win' if side=='r' else 'red_win'
            reason='mate' if ev.in_check(board,side) else 'stalemate'; break
        seen[fen]=seen.get(fen,0)+1
        if seen[fen]>=3: result,reason='draw','rep3'; break
        ply=len(moves)
        if ply>=offset and (ply-offset)%10==0 and ply<=150:
            roots.append(dict(ply=ply,fen=fen,seen=sorted(seen)))
        lib.cs_leaf_set(0,0,0)
        mv,sc=engines[side].best_move(list(board),side,seen=set(seen))
        if mv is None:
            result='black_win' if side=='r' else 'red_win'; reason='no_move'; break
        moves.append(ev.move_to_uci(mv))
        board[mv[1]]=board[mv[0]]; board[mv[0]]=None
        side='b' if side=='r' else 'r'
    leaves=[]
    for ri,r in enumerate(roots):
        b,c=ev.parse_fen(r['fen'])
        e=cengine.Engine(node_budget=HARV,**KW)
        seed=int(hashlib.sha256(f"leaf-pilot|{g['game']}|{r['ply']}".encode()).hexdigest()[:15],16)|1
        lib.cs_leaf_set(1,K,seed)
        mv,sc=e.best_move(list(b),c,seen=set(r['seen']))
        n=lib.cs_leaf_count()
        r.update(search_score=sc,completed=e.last_stats.get('completed_depth'),
                 nodes=int(e.nodes),leaf_iter=lib.cs_leaf_iter_depth(),
                 leaf_visits=int(lib.cs_leaf_seen_total()),leaf_n=n)
        r.pop('seen')
        buf=(ctypes.c_byte*90)(); meta=(ctypes.c_int*8)()
        for i in range(n):
            lib.cs_leaf_get(i,buf,meta)
            m=list(meta)
            leaves.append(dict(game=g['game'],root_ply=r['ply'],
                fen=board_fen(list(buf),m[0]),stm=m[0],ply=m[1],qd=m[2],
                alpha=m[3],beta=m[4],stand=m[5],iter=m[6],qcl=m[7]))
        lib.cs_leaf_set(0,0,0)
    return dict(game=g['game'],opening_id=g['opening_id'],first=g['first'],
        opening_moves=g['opening_moves'],moves=moves,positions=positions,
        result=result,reason=reason,plies=len(moves),roots=roots,leaves=leaves,
        secs=round(time.time()-t0,1))
def main():
    shard,total,procs=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3])
    games=json.load(open(os.path.join(BASE,'games.json')))[shard::total]
    out=os.environ.get('OUT_DIR',BASE); os.makedirs(out,exist_ok=True)
    print('shard',shard,'games',len(games),'play',PLAY,'harv',HARV,flush=True)
    t0=time.time()
    with Pool(procs) as p:
        res=p.map(play,games)
    for r in res: print(r['game'],r['result'],r['reason'],r['plies'],'roots',len(r['roots']),'leaves',len(r['leaves']),r['secs'],'s',flush=True)
    json.dump(res,open(os.path.join(out,f'sample-shard{shard}.json'),'w'))
    print('done',shard,len(res),round(time.time()-t0),'s',flush=True)
if __name__=='__main__': main()
