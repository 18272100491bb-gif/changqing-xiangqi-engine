#!/usr/bin/env python3
# 残局转化补跑: SAE 日志缺尾的 7 片 140 局, 同口径(f1ece84, 200万节点/手, 关书,
# history 禁着, adjudication 裁定)。28 片每片 5 局间隔切, 防 CircleCI 60 分钟硬超时。
import collections, json, os, sys, time
T0=time.time(); HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
SHARD=int(sys.argv[1]); NSHARDS=28; NODES=2000000
OUT=os.environ.get('OUT_DIR', f'out-{SHARD}'); os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, ROOT)
import cengine as ev, adjudication as adj
def make_engine():
    return ev.Engine(depth=99,time_limit=None,tt_mode='flat',mate_scan=True,use_book=False,
        node_budget=NODES,tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,
        nnue=True,nnue_weights='small-net2.bin',nnue_incremental=True,nnue_v2=True,
        node_bank=True,rep_split=False,bank_ext_fix=True,black_book=False,red_book=False,
        qcheck=1,qcheck_hang=1,qthreat=0,qcheck_qdmax=-1,qcheck_evmax=0,threat_ext=0,
        bank_debt_guard=True,rules=True)
tasks=[json.loads(l) for l in open(os.path.join(HERE,'tasks.jsonl'))]
mine=tasks[SHARD::NSHARDS]
print('PLAN', SHARD, len(mine), [t['id'] for t in mine], flush=True)
_fp=ev.Engine(); board,turn=ev.parse_fen(ev.START_FEN)
for u in 'h2e2 h9g7 h0g2 b9c7 i0h0 c6c5 g3g4 i9h9 b0c2 g6g5 c3c4 a9b9 a0b0 b7e7'.split():
    m=ev.uci_to_move(u); board[m[1]]=board[m[0]]; board[m[0]]=None; turn='b' if turn=='r' else 'r'
_mv,_sc=_fp.best_move(board,turn,max_nodes=200000)
fp={'move':ev.move_to_uci(_mv),'score':_sc,'nodes':_fp.last_stats.get('nodes')}
print('FINGERPRINT', fp, 'expect c4c5/176/122880', flush=True)
assert (fp['move'],fp['score'],fp['nodes'])==('c4c5',176,122880), fp
del _fp
def play(it):
    board,turn=ev.parse_fen(it['fen']); eng=make_engine()
    positions=[ev.to_fen(board,turn)]; moves=[]; nodes=0; banned_hits=0
    while True:
        v=adj.repetition_verdict(positions,moves) if moves else None
        if v:
            cat={'red_loss':'red_perpetual_loss','black_loss':'black_perpetual_loss','draw':'draw_repetition'}[v['verdict']]
            return cat,len(moves),nodes,banned_hits,v.get('reason')
        if len(moves)>=240: return 'draw_capped240',len(moves),nodes,banned_hits,'240'
        move,score=eng.best_move(board,turn,seen=set(positions),history=(list(positions),list(moves)),max_nodes=NODES)
        if eng.last_stats.get('banned'): banned_hits+=1
        if move is None: return ('black_mate' if turn=='r' else 'red_mate'),len(moves),nodes,banned_hits,'mate-or-stalemate'
        if move not in ev.legal_moves(board,turn): return 'ILLEGAL',len(moves),nodes,banned_hits,ev.move_to_uci(move)
        nodes+=eng.last_stats.get('nodes') or 0; moves.append(ev.move_to_uci(move))
        board[move[1]]=board[move[0]]; board[move[0]]=None; turn='b' if turn=='r' else 'r'
        positions.append(ev.to_fen(board,turn))
rows=[]
for it in mine:
    t=time.time(); cat,plies,nodes,bh,reason=play(it)
    rows.append({**it,'cat':cat,'plies':plies,'nodes':nodes,'banned':bh,'reason':str(reason)[:60],'secs':round(time.time()-t,1)})
    json.dump(rows, open(os.path.join(OUT,f'shard-{SHARD}.json'),'w'), ensure_ascii=False)
    print('GAME', it['id'], cat, plies, rows[-1]['secs'], flush=True)
print('SUMMARY', json.dumps({'shard':SHARD,'games':len(rows),'cats':dict(collections.Counter(r['cat'] for r in rows)),'seconds':round(time.time()-T0)}), flush=True)
print('SHARD_OK', SHARD, len(rows), flush=True)
