#!/usr/bin/env python3
"""合体(combo-net.bin+威胁旁路+将军排序) vs 原装r44(small-net2双关)配对快检。
管线原样照run_check_screen.py:100对开局8手回放红黑互换,每手固定2016597
节点,书两边关,裁判adjudication.py(长将/长捉判负、240半步)。ON=合体。
天梯已定分(+64.6),这场只验装机和方向,判据在paired-smoke/prereg.md定死:
200局看方向,贴线不加样本。开赛前双指纹硬查,对不上整片退出。"""
import json,os,sys,time
from multiprocessing import Pool
BASE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,BASE)
import cengine as ev
import adjudication as adj
from match_runner import classify

NODES=int(os.environ.get('CHECK_NODES','2016597')); PREFIX='gcombo44'
def kwargs(on):  # on=合体(天梯那套权重+开关),off=原装r44(锚点那套),其余逐项相同
    arm=dict(nnue_weights='combo-net.bin',nnue_threat=True,check_order=True) if on else \
        dict(nnue_weights='small-net2.bin',nnue_threat=False,check_order=False)
    return dict(depth=99,time_limit=None,tt_mode='flat',mate_scan=True,use_book=False,
        node_budget=NODES,tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,
        nnue=True,nnue_incremental=True,nnue_v2=True,
        node_bank=True,rep_split=2,bank_ext_fix=True,black_book=False,red_book=False,
        qcheck=1,qcheck_hang=1,qthreat=0,qcheck_qdmax=-1,qcheck_evmax=0,threat_ext=0,
        bank_debt_guard=True,rules=True,**arm)
FP_FENS=["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
         "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w"]
FP_OFF=[["b0c2",70,401408],["h0g2",612,192512]]  # 原装311b16c实测
FP_ON=[["h2h4",75,329728],["h0g2",634,401408]]   # 合体天梯冒烟实测(smoke-results.json)
def fingerprint(on):
    out=[]
    for fen in FP_FENS:
        kw=kwargs(on); kw.update(depth=7,node_budget=400000)
        e=ev.Engine(**kw); b,t=ev.parse_fen(fen); mv,sc=e.best_move(b,t,max_nodes=0)
        out.append([ev.move_to_uci(mv),sc,e.last_stats['nodes']])
    return out
if os.environ.get('MODE')=='fingerprint':
    print(json.dumps({'off':fingerprint(False),'on':fingerprint(True)})); sys.exit(0)
OFF,ON=fingerprint(False),fingerprint(True)
if OFF!=FP_OFF:
    print(f'ATTEST FAIL off {OFF} != pristine {FP_OFF}'); sys.exit(4)
if ON!=FP_ON:
    print(f'ATTEST FAIL combo {ON} != ladder smoke {FP_ON}'); sys.exit(4)
print('ATTESTED off',OFF,'on',ON,flush=True)
OPENINGS=json.load(open(os.path.join(BASE,'r42_bank_openings.json')))['openings']

def board_after(moves):
    board,_=ev.parse_fen(ev.START_FEN)
    for u in moves:
        f,t=ev.uci_to_move(u); board[t]=board[f]; board[f]=None
    return board
def material(board):
    vals={'R':900,'N':450,'C':450,'P':100,'A':200,'B':200,'K':0}
    return sum(vals[p.upper()]*(1 if p.isupper() else -1) for p in board if p)
def atomic_dump(obj,fn):
    tmp=fn+f'.tmp{os.getpid()}'; json.dump(obj,open(tmp,'w'),ensure_ascii=False); os.replace(tmp,fn)

def play_game(pair_id,on_color):
    opening=OPENINGS[pair_id]
    engines={'r':ev.Engine(**kwargs(on_color=='red')),'b':ev.Engine(**kwargs(on_color=='black'))}
    moves,log=[],[]; positions=[ev.to_fen(board_after([]),'r')]
    adjudication_info=None; result,reason='draw','步数上限'; t0=time.time()
    while True:
        if time.time()-t0>float(os.environ.get('GAME_TIME_LIMIT_SEC','7200')):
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
            eng=engines[turn]
            move,score=eng.best_move(board,turn,seen=set(positions),
                                     history=(list(positions),list(moves)),max_nodes=NODES)
            st=eng.last_stats
            tele={'arm':'ON' if (turn=='r')==(on_color=='red') else 'OFF',
                  'completed_depth':st.get('completed_depth'),'seconds':st.get('seconds'),
                  'nodes':st.get('nodes'),'score_stm':score,'bank_after':st.get('bank_after'),
                  'bank_extended':st.get('bank_extended'),'banned':st.get('banned') or {}}
            uci=ev.move_to_uci(move)
        move=ev.uci_to_move(uci)
        if move not in legal:
            result='black_win' if turn=='r' else 'red_win'; reason=f'非法着 {uci}'; break
        piece,cap=board[move[0]],board[move[1]]
        entry={'ply':len(moves)+1,'side':turn,'move':uci,'piece':piece,'capture':cap,
               'material_red_before':material(board),'in_check_before':ev.in_check(board,turn),
               'tags':classify(board,move,turn,len(moves))}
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
            'node_budget':NODES,'arms':{'ON':'combo-net.bin+nnue_threat+check_order','OFF':'small-net2.bin双关'},'pool':os.environ.get('POOL','?'),'seconds':round(time.time()-t0,1)}

def play_one(task):
    pid,color=task; g=play_game(pid,color)
    print(f"{PREFIX} pair{pid} ON-{color}: {g['result']} {g['reason']} {g['plies']}plies {g['seconds']}s",flush=True)
    return g
if __name__=='__main__':
    idxs=[int(x) for x in os.environ['PAIR_IDS'].split(',')]
    tasks=[(i,c) for i in idxs for c in ('red','black')]
    with Pool(int(os.environ.get('POOL_SIZE','2'))) as p: games=p.map(play_one,tasks)
    for i in idxs:
        atomic_dump([g for g in games if g['pair_id']==i],os.path.join(BASE,f'{PREFIX}-pair-{i}.json'))
    w=sum(g['on_score']==1.0 for g in games); d=sum(g['on_score']==0.5 for g in games)
    print(f"{PREFIX} {idxs}: {len(games)}局 ON {w}W {d}D {len(games)-w-d}L",flush=True)
