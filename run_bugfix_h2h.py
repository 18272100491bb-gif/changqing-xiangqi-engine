#!/usr/bin/env python3
"""头对头 NEW vs OLD:r45 bugfix 筛选。同一引擎代码、同一权重,两臂只差
清单 diff_keys 列出的修复开关(默认 NEW=开/OLD=关),其余 kwargs 逐字同锁定配置。
开局=openings-h2h.json 的12半步前缀回放(含重复历史),每开局红黑成对。
裁判照天梯:长将长捉判负/子力不足和/240半步,不裁定,时间保险丝只标truncated。
C侧权重是全局量,但 best_move 每步重声明本臂权重路径(cengine.py注释),
TT每步清空,两臂不污染——冒烟跨池逐字节一致就是验这个。
环境:OPENINGS=0,1(每开局两色都打) POOL=actions OUT_DIR=out-0 POOL_SIZE=4 MODE=play|attest
"""
import hashlib, importlib, json, os, sys, time
from multiprocessing import Pool
BASE=os.path.dirname(os.path.abspath(__file__))
MAN=json.load(open(os.path.join(BASE,os.environ.get('MANIFEST','match_manifest_h2h.json'))))
OUT_DIR=os.path.join(BASE,os.environ.get('OUT_DIR','.')); os.makedirs(OUT_DIR,exist_ok=True)
POOLNAME=os.environ.get('POOL','?'); MODE=os.environ.get('MODE','attest')
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for c in iter(lambda:f.read(1<<20),b''): h.update(c)
 return h.hexdigest()
ev=importlib.import_module(MAN['engine_module'])
def attest(name,spec):
 if sha(os.path.join(BASE,MAN['engine_module']+'.py'))!=MAN['engine_file_sha256']:
  print('ATTEST FAIL engine sha',flush=True); sys.exit(4)
 for rel,want in spec.get('extra_files_sha256',{}).items():
  got=sha(os.path.join(BASE,rel))
  if got!=want: print(f'ATTEST FAIL {name} {rel} {got}!={want}',flush=True); sys.exit(4)
 eng=ev.Engine(**spec['kwargs']); rb={k:getattr(eng,k,'<missing>') for k in spec['kwargs']}
 if rb!=spec['kwargs']: print(f'ATTEST FAIL {name} readback {rb}',flush=True); sys.exit(4)
 fp=spec['fingerprint']; nodes=[]
 for fen in fp['positions']:
  board,turn=ev.parse_fen(fen); k=dict(spec['kwargs'])
  k.update(depth=fp['depth'],time_limit=None,mate_scan=False,use_book=False,black_book=False,black_book_path=None,red_book=False)
  e=ev.Engine(**k); e.best_move(board,turn); nodes.append(e.last_stats['nodes'])
 if nodes!=fp['nodes']: print(f'ATTEST FAIL {name} fingerprint {nodes}!={fp["nodes"]}',flush=True); sys.exit(5)
 print(f'ATTESTED [{name}] weights={spec["kwargs"]["nnue_weights"]} fp={nodes}',flush=True)
 return {'arm':name,'kwargs':spec['kwargs'],'fingerprint_nodes':nodes,
         'weights_sha256':sha(os.path.join(BASE,spec['kwargs']['nnue_weights']))}
REPORTS={n:attest(n,MAN['arms'][n]) for n in ('NEW','OLD')}
DIFF=set(MAN.get('diff_keys',[]))
assert {k:v for k,v in MAN['arms']['NEW']['kwargs'].items() if k not in DIFF}=={k:v for k,v in MAN['arms']['OLD']['kwargs'].items() if k not in DIFF},'两臂除 diff_keys 外必须逐字一致'
assert all(MAN['arms']['NEW']['kwargs'].get(k)!=MAN['arms']['OLD']['kwargs'].get(k) for k in DIFF),'diff_keys 上两臂必须真不同'
if MODE=='attest': print('ATTEST-ONLY OK h2h'); sys.exit(0)
from match_runner import classify
import run_stage3_v514 as s3
import adjudication as adj
OPENINGS=json.load(open(os.path.join(BASE,MAN['openings']['file'])))['openings']
def atomic(obj,fn):
 tmp=fn+f'.tmp{os.getpid()}'; json.dump(obj,open(tmp,'w'),ensure_ascii=False); os.replace(tmp,fn)
def play_one(task):
 oi,new_color=task  # new_color 'r'/'b'
 fn=os.path.join(OUT_DIR,f'h2h-{POOLNAME}-op{oi}-new{new_color}.json')
 if os.path.exists(fn): return json.load(open(fn))
 prefix=list(OPENINGS[oi]['moves'])
 engines={n:ev.Engine(**MAN['arms'][n]['kwargs']) for n in ('NEW','OLD')}
 moves,log,no_cap=[],[],0
 positions=[ev.to_fen(s3.board_after([]),'r')]; check_counts={'r':0,'b':0}
 def apply(uci,tele,arm):
  nonlocal no_cap,check_counts
  turn='r' if len(moves)%2==0 else 'b'; board=s3.board_after(moves); move=ev.uci_to_move(uci)
  assert move in ev.legal_moves(board,turn),f'非法着 {uci} op{oi} ply{len(moves)+1} arm{arm}'
  entry={'ply':len(moves)+1,'side':turn,'move':uci,'arm':arm,'piece':board[move[0]],'capture':board[move[1]],
         'in_check_before':ev.in_check(board,turn)}
  if tele is not None: entry['telemetry']=tele
  log.append(entry); moves.append(uci)
  nb=s3.board_after(moves); opp='b' if turn=='r' else 'r'
  no_cap,check_counts=adj.natural_limit_step(no_cap,check_counts,turn,bool(entry['capture']),ev.in_check(nb,opp))
  positions.append(ev.to_fen(nb,opp))
 for u in prefix: apply(u,None,'prefix')
 result,reason,info='draw','步数上限',None; t0=time.time()
 fuse=float(os.environ.get('GAME_TIME_LIMIT_SEC','14400'))
 while True:
  if time.time()-t0>fuse: result,reason='truncated','时间保险丝截断'; break
  turn='r' if len(moves)%2==0 else 'b'; board=s3.board_after(moves); legal=ev.legal_moves(board,turn)
  if not legal:
   result='black_win' if turn=='r' else 'red_win'; reason='绝杀' if ev.in_check(board,turn) else '困毙'; break
  v=adj.repetition_verdict(positions,moves) if moves else None
  if v:
   info=v; result=('draw' if v['verdict']=='draw' else 'black_win' if v['verdict']=='red_loss' else 'red_win'); reason=v['reason']; break
  if adj.insufficient_material(board): result,reason='draw','子力不足'; break
  if len(moves)>=240: break
  arm='NEW' if turn==new_color else 'OLD'; eng=engines[arm]
  move,score=eng.best_move(board,turn,seen=set(positions),history=(list(positions),list(moves)),max_nodes=int(MAN['arms'][arm]['max_nodes']))
  st=eng.last_stats
  tele={k:st.get(k) for k in ('completed_depth','seconds','nodes','bank_after','bank_base_cap','bank_extended','bank_ext_cap','bank_cum_ratio')}
  tele.update(score=score,black_book=bool(st.get('black_book')),red_book=bool(st.get('red_book')),book=bool(st.get('book')),banned=st.get('banned') or {})
  apply(ev.move_to_uci(move),tele,arm)
 new_score=None if result=='truncated' else (0.5 if result=='draw' else 1.0 if (result=='red_win')==(new_color=='r') else 0.0)
 g={'opening_index':oi,'opening':OPENINGS[oi],'new_color':new_color,'manifest_id':MAN['match_id'],
    'arm_reports':REPORTS,'result':result,'reason':reason,'new_score':new_score,'plies':len(moves),
    'moves':moves,'adjudication':info,'pool':POOLNAME,'log':log,'seconds':round(time.time()-t0,1)}
 atomic(g,fn)
 print(f"h2h {POOLNAME} op{oi} NEW={new_color}: {result} {reason} {len(moves)}plies {g['seconds']}s new_score={new_score}",flush=True)
 return g
if __name__=='__main__':
 ois=[int(x) for x in os.environ['OPENINGS'].split(',') if x!='']
 tasks=[(oi,c) for oi in ois for c in ('r','b')]
 with Pool(int(os.environ.get('POOL_SIZE','4'))) as p: games=p.map(play_one,tasks)
 games.sort(key=lambda g:(g['opening_index'],g['new_color']))
 atomic(games,os.path.join(OUT_DIR,f'results-h2h-{POOLNAME}.json'))
 print(f"H2H {POOLNAME} {len(games)}局 NEW得分 {sum(g['new_score'] or 0 for g in games)}/{len(games)} truncated={sum(g['result']=='truncated' for g in games)}",flush=True)
