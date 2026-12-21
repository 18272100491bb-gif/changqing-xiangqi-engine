#!/usr/bin/env python3
"""SEE交错版(cs_see_set=3) vs 默认(0) 配对回归赛:每手固定2.0秒墙钟(等时间,
排序省的节点才能兑现成深度;天梯的6M节点银行会把收益抹掉,不用)。
管线照run_combo_smoke.py:开局表8手回放红黑互换,书两边关,裁判adjudication.py。
两边只差SEE开关,每手按走子方重声明(cs_reset不清g_see_mode)。
判据在 regression/prereg.md 定死:区间下沿>=42% 且非法/截断0 = 没塌。"""
import json,os,sys,time,ctypes,pathlib
from multiprocessing import Pool
R=pathlib.Path(__file__).resolve().parent
WT=next(x for x in (R/'engine',R.parent/'wave/engine',R.parent/'wt') if x.exists())
sys.path.insert(0,str(WT)); os.chdir(WT)
import cengine as ev
import adjudication as adj
lib=ev._load()
lib.cs_see_bad_move.restype=ctypes.c_int
MOVETIME=float(os.environ.get('MOVETIME','2.0')); PREFIX='gsee44'
CFG=json.load(open(R/'config-locked.json' if (R/'config-locked.json').exists() else R.parent/'config-locked.json'))
def kwargs():
    return dict(depth=99,time_limit=MOVETIME,tt_mode='flat',mate_scan=True,use_book=False,
        node_budget=0,tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,
        nnue=True,nnue_weights='join15-net.bin',nnue_incremental=True,nnue_v2=True,
        node_bank=True,rep_split=2,bank_ext_fix=True,black_book=False,red_book=False,
        qcheck=1,qcheck_hang=1,qthreat=0,qcheck_qdmax=-1,qcheck_evmax=0,threat_ext=0,
        bank_debt_guard=True,rules=True,nnue_threat=True,check_order=True,**CFG)
FP_FENS=["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
 "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w",
 "rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w",
 "r1b1ka1n1/4a3r/2n1bc3/p5p1p/2p1c4/2P1P4/P3N1P1P/1C4N2/9/R1BAKAB1R w"]
FP_OFF=[95767,52959,97959,10239]  # 天梯清单指纹(深度5,mate_scan关)
def fingerprint(mode):
    out=[]
    for fen in FP_FENS:
        kw=kwargs(); kw.update(depth=5,time_limit=None,mate_scan=False)
        e=ev.Engine(**kw); b,t=ev.parse_fen(fen)
        lib.cs_see_set(mode); mv,sc=e.best_move(b,t); lib.cs_see_set(0)
        out.append(e.last_stats['nodes'])
    return out
if os.environ.get('MODE')=='fingerprint':
    print(json.dumps({'off':fingerprint(0),'on':fingerprint(3)})); sys.exit(0)
OFF,ON=fingerprint(0),fingerprint(3)
if OFF!=FP_OFF:
    print(f'ATTEST FAIL off {OFF} != ladder {FP_OFF}'); sys.exit(4)
print('ATTESTED off',OFF,'see3',ON,flush=True)
_op=R/'r42_bank_openings.json'
OPENINGS=json.load(open(_op if _op.exists() else R.parent.parent/'paired-smoke/repo/r42_bank_openings.json'))['openings']
def board_after(moves):
    board,_=ev.parse_fen(ev.START_FEN)
    for u in moves:
        f,t=ev.uci_to_move(u); board[t]=board[f]; board[f]=None
    return board
def atomic_dump(obj,fn):
    tmp=str(fn)+f'.tmp{os.getpid()}'; json.dump(obj,open(tmp,'w'),ensure_ascii=False); os.replace(tmp,fn)
def bad_capture(board,move,turn):
    if board[move[1]] is None: return 0
    lib.bd_set(ev._encode(board))
    return int(lib.cs_see_bad_move(move[0],move[1],0 if turn=='r' else 1))
def play_game(pair_id,on_color):
    opening=OPENINGS[pair_id]
    engines={'r':ev.Engine(**kwargs()),'b':ev.Engine(**kwargs())}
    moves,log=[],[]; positions=[ev.to_fen(board_after([]),'r')]
    adjudication_info=None; result,reason='draw','步数上限'; t0=time.time()
    while True:
        if time.time()-t0>float(os.environ.get('GAME_TIME_LIMIT_SEC','2400')):
            result,reason='truncated','时间保险丝截断'; break
        turn='r' if len(moves)%2==0 else 'b'; board=board_after(moves)
        legal=ev.legal_moves(board,turn)
        if not legal:
            result='black_win' if turn=='r' else 'red_win'
            reason='绝杀' if ev.in_check(board,turn) else '困毙'; break
        v=adj.repetition_verdict(positions,moves) if moves else None
        if v:
            adjudication_info=v
            result=('draw' if v['verdict']=='draw' else 'black_win' if v['verdict']=='red_loss' else 'red_win')
            reason=v['reason']; break
        if adj.insufficient_material(board):
            result,reason='draw','子力不足'; break
        if len(moves)>=240: break
        tele=None
        if len(moves)<len(opening['moves']):
            uci=opening['moves'][len(moves)]
        else:
            eng=engines[turn]; on=(turn=='r')==(on_color=='red')
            lib.cs_see_clear(); lib.cs_see_set(3 if on else 0)
            move,score=eng.best_move(board,turn,seen=set(positions),
                                     history=(list(positions),list(moves)))
            lib.cs_see_set(0)
            st=eng.last_stats
            tele={'arm':'SEE' if on else 'DEF','completed_depth':st.get('completed_depth'),
                  'seconds':st.get('seconds'),'nodes':st.get('nodes'),'score_stm':score,
                  'see_bad_capture':bad_capture(board,move,turn) if move else 0}
            uci=ev.move_to_uci(move)
        move=ev.uci_to_move(uci)
        if move not in legal:
            result='black_win' if turn=='r' else 'red_win'; reason=f'非法着 {uci}'; break
        piece,cap=board[move[0]],board[move[1]]
        entry={'ply':len(moves)+1,'side':turn,'move':uci,'piece':piece,'capture':cap,
               'in_check_before':ev.in_check(board,turn)}
        if tele: entry['telemetry']=tele
        log.append(entry); moves.append(uci)
        nb=board_after(moves); opp='b' if turn=='r' else 'r'
        entry['gives_check']=ev.in_check(nb,opp)
        positions.append(ev.to_fen(nb,opp))
    on_score={'red_win':1.0,'draw':0.5,'black_win':0.0,'truncated':None}[result]
    if on_score is not None and on_color=='black': on_score=1.0-on_score
    return {'pair_id':pair_id,'opening_id':opening['id'],'opening_moves':opening['moves'],
            'on_color':on_color,'on_score':on_score,'result':result,'reason':reason,
            'adjudication':adjudication_info,'plies':len(moves),'moves':moves,'log':log,
            'movetime':MOVETIME,'arms':{'SEE':'cs_see_set=3','DEF':'cs_see_set=0'},
            'pool':os.environ.get('POOL','?'),'seconds':round(time.time()-t0,1)}
def play_one(task):
    pid,color=task; g=play_game(pid,color)
    print(f"{PREFIX} pair{pid} SEE-{color}: {g['result']} {g['reason']} {g['plies']}plies {g['seconds']}s",flush=True)
    return g
if __name__=='__main__':
    idxs=[int(x) for x in os.environ['PAIR_IDS'].split(',')]
    out=pathlib.Path(os.environ.get('OUT_DIR',str(R/'out'))); out.mkdir(parents=True,exist_ok=True)
    tasks=[(i,c) for i in idxs for c in ('red','black')]
    with Pool(int(os.environ.get('POOL_SIZE','4'))) as p: games=p.map(play_one,tasks)
    for i in idxs:
        atomic_dump([g for g in games if g['pair_id']==i],out/f'{PREFIX}-pair-{i}.json')
    w=sum(g['on_score']==1.0 for g in games); d=sum(g['on_score']==0.5 for g in games)
    print(f"{PREFIX} {idxs}: {len(games)}局 SEE {w}W {d}D {len(games)-w-d}L",flush=True)
