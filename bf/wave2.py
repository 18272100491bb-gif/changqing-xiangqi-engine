#!/usr/bin/env python3
"""wave2: mode=screen 新条目满预算接得住筛选(照r43/redbook:书线/引擎线各三轮,
皮卡鱼d12对手d16打分,差<-30cp砍;银行按真实对局) / mode=probe 覆盖探针 /
mode=games 执黑实打皮卡鱼2000(新库,冒烟+方向)。用法 wave2.py <mode> <shard> <total> <workers>"""
import json, os, sys, time, pathlib
from multiprocessing import Pool
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bf import *
import bf as B

_pika=_eng=_opp=None; _BOOK={}
def reset_bank():
    _eng._bank=0; _eng._bank_nominal=0; _eng._bank_spent=0; _eng._bank_moves=0
def init_screen():
    global _pika,_eng
    _pika=full_uci(); import cengine; _eng=cengine.Engine(**kwargs()); _eng._mod=cengine
def engine_move(fen,side='b',nodes=6049792):
    b,_=E.parse_fen(fen)
    if not E.legal_moves(b,side): return None
    m,s=_eng.best_move(list(b),side,max_nodes=nodes)
    return _eng._mod.move_to_uci(m) if m else None
def apply_fen(fen,u):
    b,turn=E.parse_fen(fen); apply_b(b,u); return E.to_fen(b,OTHER[turn])
def rollout(fen,first,side='b'):
    seq=[first]; fen=apply_fen(fen,first)
    for _ in range(3):
        b,_=E.parse_fen(fen)
        if not E.legal_moves(b,OTHER[side]): return seq,9000
        op,_=_pika.best_fen(fen,12)
        if not op or op=='(none)': return seq,9000
        seq.append(op); fen=apply_fen(fen,op)
        mine=engine_move(fen,side)
        if not mine: return seq,-9000
        seq.append(mine); fen=apply_fen(fen,mine)
    _,cp=_pika.best_fen(fen,16); return seq,-cp
def screen_one(e):
    t0=time.time(); out=dict(e); out.pop('cands',None)
    reset_bank(); eng=engine_move(e['fen'])
    bank1=(_eng._bank,_eng._bank_nominal,_eng._bank_spent,_eng._bank_moves)
    out['engine_move']=eng
    if e['book_move']==eng:
        out.update(verdict='keep_same_move',seconds=round(time.time()-t0,1)); return out
    if not eng:
        out['verdict']='keep_no_engine_move'; return out
    reset_bank(); seq_a,cp_a=rollout(e['fen'],e['book_move'])
    _eng._bank,_eng._bank_nominal,_eng._bank_spent,_eng._bank_moves=bank1
    seq_b,cp_b=rollout(e['fen'],eng)
    out.update(seq_book=seq_a,cp_book=cp_a,seq_engine=seq_b,cp_engine=cp_b,diff_cp=cp_a-cp_b,
               verdict='prune' if cp_a-cp_b<-30 else 'keep',seconds=round(time.time()-t0,1))
    return out

def init_probe(book):
    global _BOOK,_opp,_pika; _BOOK=book; _opp=elo_uci(); _pika=full_uci()
def probe_one(task):
    opening,idx,tag=task; _opp.new(); moves=[opening]; b=board_after(moves); hits=0; exit_ply=None; exit_fen=None
    # 打到22半步:库里走库,出库后也记(出库后咱用皮卡鱼d12代打只为量覆盖?不——覆盖只看到出库)
    while len(moves)<22:
        turn='r' if len(moves)%2==0 else 'b'
        if turn=='b':
            fen=E.to_fen(b,'b'); u=_BOOK.get(fen)
            if u is None or E.uci_to_move(u) not in E.legal_moves(b,'b'):
                exit_ply=len(moves)+1; exit_fen=fen; break
            hits+=1
        else:
            if not E.legal_moves(b,turn): break
            u=_opp.elo_move(moves)
        moves.append(u); apply_b(b,u)
    if exit_fen is None:
        exit_ply=len(moves)+1; exit_fen=E.to_fen(b,'r' if len(moves)%2==0 else 'b')
    _,cp=_pika.best_fen(exit_fen,16)
    turn=exit_fen.split()[1]
    return dict(opening=opening,idx=idx,tag=tag,book_moves=hits,exit_ply=exit_ply,
                exit_cp_black=cp if turn=='b' else -cp, moves=moves)

def init_games():
    global _opp; _opp=elo_uci()
def play_one(task):
    import cengine, adjudication as adj
    opening,idx,tag=task
    eng=cengine.Engine(**kwargs(use_book=True,black_book=True,
        black_book_path=str(R/('black-book-v3.json' if tag=='new' else 'black-book-v2.json'))))
    _opp.new(); moves=[opening]
    positions=[E.to_fen(board_after([]),'r'),E.to_fen(board_after(moves),'b')]
    result,reason='draw','步数上限'; book_hits=0; log=[]
    while True:
        turn='r' if len(moves)%2==0 else 'b'; b=board_after(moves)
        if not E.legal_moves(b,turn):
            result='black_win' if turn=='r' else 'red_win'; reason='绝杀' if E.in_check(b,turn) else '困毙'; break
        v=adj.repetition_verdict(positions,moves)
        if v:
            result='draw' if v['verdict']=='draw' else ('black_win' if v['verdict']=='red_loss' else 'red_win'); reason=v['reason']; break
        if adj.insufficient_material(b): result,reason='draw','子力不足'; break
        if len(moves)>=240: break
        if turn=='b':
            m,s=eng.best_move(b,'b',seen=set(positions),history=(list(positions),list(moves)))
            u=cengine.move_to_uci(m); st=eng.last_stats
            if st.get('black_book') or st.get('book'): book_hits+=1
            log.append(dict(ply=len(moves)+1,move=u,book=bool(st.get('black_book') or st.get('book')),
                            nodes=st.get('nodes'),depth=st.get('completed_depth')))
        else:
            u=_opp.elo_move(moves)
        if E.uci_to_move(u) not in E.legal_moves(b,turn):
            result='black_win' if turn=='r' else 'red_win'; reason=f'非法 {u}'; break
        moves.append(u); positions.append(E.to_fen(board_after(moves),OTHER[turn]))
    print(tag,opening,idx,result,len(moves),'book',book_hits,flush=True)
    return dict(opening=opening,idx=idx,tag=tag,result=result,reason=reason,moves=moves,book_hits=book_hits,log=log)

def main():
    mode,shard,total=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
    workers=int(sys.argv[4]) if len(sys.argv)>4 else 4
    out=REPO/f'out-{shard}'; out.mkdir(exist_ok=True); t0=time.time()
    if mode=='validate':
        mode='probe' if shard<8 else 'games'
        if mode=='games': shard-=8
    if mode in ('screen','screen2'):
        entries=json.load(open(R/('entries.json' if mode=='screen' else 'entries-rescue.json')))
        mine=entries[shard::total]
        res=[]
        with Pool(workers,initializer=init_screen) as p:
            for i,x in enumerate(p.imap_unordered(screen_one,mine)):
                res.append(x); print('done',i+1,'/',len(mine),x['verdict'],flush=True)
        json.dump(res,open(out/f'screen-{shard}.json','w'),ensure_ascii=False)
        print('screen',shard,len(res),round(time.time()-t0))
    elif mode=='probe':
        # shard 0..7: tag=old/new x 四首着, 每片200局
        tag='old' if shard<4 else 'new'; opening=OPENINGS[shard%4]
        book=dict(json.load(open(R/('black-book-v3.json' if tag=='new' else 'black-book-v2.json')))['moves'])
        with Pool(workers,initializer=init_probe,initargs=(book,)) as p:
            res=p.map(probe_one,[(opening,i,tag) for i in range(200)])
        json.dump(res,open(out/f'probe-{shard}.json','w'),ensure_ascii=False)
        print('probe',shard,tag,opening,round(time.time()-t0))
    elif mode=='games':
        # total片, 每片4局新库执黑; 局号定首着
        tasks=[(OPENINGS[(shard*4+i)%4],shard*4+i,'new') for i in range(4)]
        with Pool(workers,initializer=init_games) as p: res=p.map(play_one,tasks)
        json.dump(res,open(out/f'games-{shard}.json','w'),ensure_ascii=False)
        print('games',shard,round(time.time()-t0))
if __name__=='__main__': main()
