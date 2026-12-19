#!/usr/bin/env python3
# 验收集基线 r44(0e54b4b,关书库):首着505去重局面满预算+八分之一,转化501局自对弈2M节点/手
import json,os,sys,time
SHARD=int(sys.argv[1]); N=20; T0=time.time()
sys.path.insert(0,'.')
import cengine as ev
FULL=6049792; SMALL=FULL//8; GAME=2000000; MAX_PLIES=240
def make(nodes):
    return ev.Engine(depth=99,time_limit=None,tt_mode='flat',mate_scan=True,use_book=False,
      node_budget=nodes,tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,
      nnue=True,nnue_weights='small-net2.bin',nnue_incremental=True,nnue_v2=True,
      node_bank=True,rep_split=False,bank_ext_fix=True,black_book=False,red_book=False,
      qcheck=1,qcheck_hang=1,qthreat=0,qcheck_qdmax=-1,qcheck_evmax=0,threat_ext=0,
      bank_debt_guard=True)
items=[json.loads(l) for l in open('validation/validation-v1.jsonl')]
first=[i for i in items if i['task']=='first-move']; conv=[i for i in items if i['task']!='first-move']
prio={'shafa-mate':0,'endgame-mate':1,'jianghu':2}; best={}; members={}
for i in first:
    members.setdefault(i['fen'],[]).append(i['id'])
    if i['fen'] not in best or prio[i['suite']]<prio[best[i['fen']]['suite']]: best[i['fen']]=i
uniq=sorted(best.values(), key=lambda i:(prio[i['suite']],i['id']))
assert len(uniq)==505 and len(conv)==501, (len(uniq),len(conv))
my=uniq[SHARD::N]; myc=conv[SHARD::N]
out=open(f'out-{SHARD}/shard{SHARD}.jsonl','w') if os.path.isdir(f'out-{SHARD}') else None
os.makedirs(f'out-{SHARD}',exist_ok=True); out=open(f'out-{SHARD}/shard{SHARD}.jsonl','w')
def emit(tag,obj):
    obj=dict(tag=tag,shard=SHARD,**obj); out.write(json.dumps(obj,ensure_ascii=False)+'\n'); out.flush()
    print(tag,obj.get('id',''),obj.get('move') or obj.get('result_provisional',''),round(time.time()-T0,1),flush=True)
# fingerprint
eng=ev.Engine(); board,turn=ev.parse_fen(ev.START_FEN)
for u in 'h2e2 h9g7 h0g2 b9c7 i0h0 c6c5 g3g4 i9h9 b0c2 g6g5 c3c4 a9b9 a0b0 b7e7'.split():
    m=ev.uci_to_move(u); board[m[1]]=board[m[0]]; board[m[0]]=None; turn='b' if turn=='r' else 'r'
mv,sc=eng.best_move(board,turn,max_nodes=200000)
emit('FINGERPRINT',{'move':ev.move_to_uci(mv),'score':sc,'nodes':eng.last_stats.get('nodes'),'expect':'c4c5/176/122880','commit':'0e54b4b','mine':len(my),'mine_conv':len(myc)})
for label,budget in (('full',FULL),('eighth',SMALL)):
    for it in my:
        board,turn=ev.parse_fen(it['fen']); e=make(budget); t=time.time()
        move,score=e.best_move(board,turn,seen=set()); dt=time.time()-t
        uci=ev.move_to_uci(move) if move else None
        emit('VAL',{'budget':label,'id':it['id'],'suite':it['suite'],'tier':it['tier'],'fen':it['fen'],
          'member_ids':members[it['fen']],'move':uci,'legal':bool(move in ev.legal_moves(board,turn)),
          'hit_known':uci in (it['acceptable_moves'] or []),'complete':it['acceptable_is_complete'],
          'reference':it['reference_move'],'class':((it.get('move_classes') or {}).get(uci) or {}).get('class'),
          'score':score,'nodes':e.last_stats.get('nodes'),'depth':e.last_stats.get('completed_depth'),'seconds':round(dt,2)})
def play(it):
    board,turn=ev.parse_fen(it['fen']); e=make(GAME)
    seen={ev.to_fen(board,turn)}; count={ev.to_fen(board,turn):1}; checks={'r':[],'b':[]}; moves=[]; nodes=0
    result,reason='capped-plies','240'; t=time.time()
    while len(moves)<MAX_PLIES:
        move,score=e.best_move(board,turn,seen=seen,max_nodes=GAME)
        if move is None:
            result='black-wins' if turn=='r' else 'red-wins'; reason='mate-or-stalemate'; break
        nodes+=e.last_stats.get('nodes') or 0; moves.append(ev.move_to_uci(move))
        board[move[1]]=board[move[0]]; board[move[0]]=None; nxt='b' if turn=='r' else 'r'
        try: checks[turn].append(bool(ev.in_check(board,nxt)))
        except Exception: checks[turn].append(None)
        turn=nxt; fen=ev.to_fen(board,turn); seen.add(fen); count[fen]=count.get(fen,0)+1
        if count[fen]>=3:
            lc={c:bool(v[-6:]) and all(v[-6:]) for c,v in checks.items()}
            return 'draw-repetition','threefold',moves,nodes,lc,time.time()-t,checks
    lc={c:bool(v[-6:]) and all(v[-6:]) for c,v in checks.items()}
    return result,reason,moves,nodes,lc,time.time()-t,checks
for it in myc:
    r,reason,moves,nodes,lc,dt,checks=play(it)
    emit('GAME',{'id':it['id'],'fen':it['fen'],'claimed':it.get('claimed'),'init_mate16':it.get('init_mate16'),
      'init_cp16':it.get('init_cp16'),'level':it.get('level'),'result_provisional':r,'reason':reason,
      'long_check_tail':lc,'checks':checks,'plies':len(moves),'nodes':nodes,'seconds':round(dt,1),'moves':moves})
emit('SHARD_OK',{'commit':'0e54b4b','val':2*len(my),'games':len(myc),'total_seconds':round(time.time()-T0,1)})
