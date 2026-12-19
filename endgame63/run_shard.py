#!/usr/bin/env python3
"""63局残局转折点单片：先按转化赛原口径确定性重演（f1ece84/2M节点/关书/history禁着/
正式裁定，play()抄 sae pkg-conv-staging main.py，只改存全轨迹），逐局核对分类+步数，
再把轨迹全部局面皮卡鱼深度24标注（协议抄 ladderlabel ci_label.py：单线程/Hash128/
每局面清哈希/带PV6）。用法 run_shard.py <idx> [procs]"""
import json,os,subprocess,sys,time
from multiprocessing import Pool
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
sys.path.insert(0,ROOT)
NODES=2000000; DEPTH=24

def make_engine():
    import cengine as ev
    return ev.Engine(depth=99,time_limit=None,tt_mode='flat',mate_scan=True,use_book=False,
        node_budget=NODES,tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,
        nnue=True,nnue_weights='small-net2.bin',nnue_incremental=True,nnue_v2=True,
        node_bank=True,rep_split=False,bank_ext_fix=True,black_book=False,red_book=False,
        qcheck=1,qcheck_hang=1,qthreat=0,qcheck_qdmax=-1,qcheck_evmax=0,threat_ext=0,
        bank_debt_guard=True,rules=True)

def play(it):
    import cengine as ev, adjudication as adj
    t0=time.time()
    board,turn=ev.parse_fen(it['fen'])
    eng=make_engine()
    positions=[ev.to_fen(board,turn)]; moves=[]; log=[]; banned=0
    while True:
        v=adj.repetition_verdict(positions,moves) if moves else None
        if v:
            cat={'red_loss':'red_perpetual_loss','black_loss':'black_perpetual_loss','draw':'draw_repetition'}[v['verdict']]
            return finish(it,cat,positions,moves,log,banned,v.get('reason'),t0)
        if len(moves)>=240: return finish(it,'draw_capped240',positions,moves,log,banned,'240',t0)
        move,score=eng.best_move(board,turn,seen=set(positions),history=(list(positions),list(moves)),max_nodes=NODES)
        if eng.last_stats.get('banned'): banned+=1
        if move is None:
            return finish(it,'black_mate' if turn=='r' else 'red_mate',positions,moves,log,banned,'mate-or-stalemate',t0)
        assert move in ev.legal_moves(board,turn),(it['id'],ev.move_to_uci(move))
        log.append(dict(ply=len(moves),side=turn,move=ev.move_to_uci(move),our_score=score,
            nodes=eng.last_stats.get('nodes'),depth=eng.last_stats.get('completed_depth'),
            banned=bool(eng.last_stats.get('banned'))))
        moves.append(ev.move_to_uci(move))
        board[move[1]]=board[move[0]]; board[move[0]]=None
        turn='b' if turn=='r' else 'r'
        positions.append(ev.to_fen(board,turn))

def finish(it,cat,positions,moves,log,banned,reason,t0):
    ok=(cat==it['expect_cat'] and len(moves)==it['expect_plies'])
    print(it['id'],cat,len(moves),'expect',it['expect_cat'],it['expect_plies'],'OK' if ok else 'MISMATCH',
          f"{time.time()-t0:.0f}s",flush=True)
    return dict(id=it['id'],fen=it['fen'],cat=cat,plies=len(moves),reason=str(reason)[:60],
        init_mate16=it['init_mate16'],init_cp16=it['init_cp16'],banned=banned,match=ok,
        positions=positions,moves=moves,log=log,secs=round(time.time()-t0,1))

def label_batch(fens):
    PF=os.environ['PIKAFISH_BIN']
    p=subprocess.Popen([PF],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1,cwd=os.path.dirname(PF))
    def send(s): p.stdin.write(s+'\n'); p.stdin.flush()
    def wait(t):
        while True:
            l=p.stdout.readline()
            if not l: raise RuntimeError('pikafish exited')
            if t in l: return
    send('uci'); wait('uciok'); send('setoption name Threads value 1'); send('setoption name Hash value 128')
    send('isready'); wait('readyok'); out={}
    for fen in fens:
        send('ucinewgame'); send('setoption name Clear Hash'); send('isready'); wait('readyok')
        t0=time.time()
        send(f"position fen {fen}"); send(f"go depth {DEPTH}")
        cp=mate=None; ld=0; best=None; pv=[]; nodes=None
        while True:
            l=p.stdout.readline()
            if l.startswith('info') and ' score ' in l:
                a=l.split()
                try:
                    dd=int(a[a.index('depth')+1]); i=a.index('score'); k,v=a[i+1],int(a[i+2])
                except Exception: continue
                if dd>=ld:
                    ld=dd; cp,mate=(v,None) if k=='cp' else (None,v)
                    pv=a[a.index('pv')+1:] if 'pv' in a else pv
                    nodes=int(a[a.index('nodes')+1]) if 'nodes' in a else nodes
            if l.startswith('bestmove'):
                best=l.split()[1] if len(l.split())>1 else '(none)'; break
        out[fen]=dict(cp_stm=cp,mate_stm=mate,bestmove=best,depth=ld,pv=pv[:8],nodes=nodes,
                      secs=round(time.time()-t0,2))
    p.kill(); return out

def main():
    idx=int(sys.argv[1]); procs=int(sys.argv[2]) if len(sys.argv)>2 else 3
    shards=json.load(open(os.path.join(HERE,'shards.json'))); mine=shards[idx]
    print('shard',idx,'games',len(mine),'plies',sum(g['expect_plies'] for g in mine),flush=True)
    t0=time.time()
    # 指纹先验（跟转化包同一句）
    import cengine as ev
    fp=ev.Engine(); board,turn=ev.parse_fen(ev.START_FEN)
    for u in 'h2e2 h9g7 h0g2 b9c7 i0h0 c6c5 g3g4 i9h9 b0c2 g6g5 c3c4 a9b9 a0b0 b7e7'.split():
        m=ev.uci_to_move(u); board[m[1]]=board[m[0]]; board[m[0]]=None; turn='b' if turn=='r' else 'r'
    mv,sc=fp.best_move(board,turn,max_nodes=200000)
    print('FINGERPRINT',ev.move_to_uci(mv),sc,fp.last_stats.get('nodes'),'expect c4c5/176/122880',flush=True)
    assert (ev.move_to_uci(mv),sc,fp.last_stats.get('nodes'))==('c4c5',176,122880),'fingerprint mismatch'
    del fp
    with Pool(min(procs,len(mine))) as p: games=p.map(play,mine)
    print('replay done',f"{time.time()-t0:.0f}s",'mismatch',[g['id'] for g in games if not g['match']],flush=True)
    fens=sorted({f for g in games for f in g['positions']})
    print('unique positions',len(fens),flush=True)
    with Pool(procs) as p:
        labels={}
        for part in p.imap_unordered(label_batch,[fens[i::procs] for i in range(procs)]):
            labels.update(part); print('labeled',len(labels),f"{time.time()-t0:.0f}s",flush=True)
    od=os.path.join(ROOT,f'out-{idx}'); os.makedirs(od,exist_ok=True)
    json.dump(dict(shard=idx,games=games,labels=labels,depth=DEPTH,secs=round(time.time()-t0)),
              open(os.path.join(od,f'shard-{idx}.json'),'w'),ensure_ascii=False)
    print('SHARD_OK',idx,len(games),len(labels),f"{time.time()-t0:.0f}s",flush=True)
if __name__=='__main__': main()
