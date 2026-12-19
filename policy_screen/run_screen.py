#!/usr/bin/env python3
"""r44 策略赢家(hangkeep,strat=4)筛选:WIN vs CTL 头对头,300局(150对开局红黑互换),
满预算 6,049,792 节点/搜索手,书开,裁定走 adjudication.py(长将长捉判负/240半步/无吃子不判和)。
主指标在赛后深度24标注里算(自然胶着大坏手率+平均亏分),胜负只附报;判据见 screen-prereg.md。
分片:plan.json 给本片局号,每局一个进程。开跑先验两臂指纹。"""
import json,os,sys,threading,time
from multiprocessing import Process
BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,BASE)
import cengine as ev, adjudication as adj
from match_runner import classify
MAN=json.load(open(os.path.join(HERE,'manifest.json')))
OPENINGS=json.load(open(os.path.join(HERE,'openings.json')))['openings']
FP=MAN['fingerprint']
def attest():
 out={}
 for arm,spec in MAN['arms'].items():
  ns=[]
  for fen in FP['positions']:
   b,t=ev.parse_fen(fen); kw=dict(spec['kwargs'])
   kw.update(depth=5,time_limit=None,mate_scan=False,use_book=False,black_book=False,black_book_path=None,red_book=False)
   e=ev.Engine(**kw); e.best_move(b,t); ns.append(e.last_stats['nodes'])
  assert ns==spec['fingerprint_nodes'],(arm,ns,spec['fingerprint_nodes'])
  out[arm]=ns; print('ATTESTED',arm,ns,flush=True)
 assert MAN['arms']['WIN']['kwargs']['strat']==4 and MAN['arms']['CTL']['kwargs']['strat']==0
 diff={k for k in MAN['arms']['WIN']['kwargs'] if MAN['arms']['WIN']['kwargs'][k]!=MAN['arms']['CTL']['kwargs'][k]}
 assert diff=={'strat'},diff
 return out
def board_after(moves):
 board,_=ev.parse_fen(ev.START_FEN)
 for u in moves:
  f,t=ev.uci_to_move(u); board[t]=board[f]; board[f]=None
 return board
def play(game_id,outdir):
 pair=game_id//2; win_color='red' if game_id%2==0 else 'black'
 opening=OPENINGS[pair]
 engines={'r':ev.Engine(**MAN['arms']['WIN' if win_color=='red' else 'CTL']['kwargs']),
          'b':ev.Engine(**MAN['arms']['CTL' if win_color=='red' else 'WIN']['kwargs'])}
 moves=[]; log=[]; positions=[ev.to_fen(board_after([]),'r')]
 result,reason='draw','步数上限'; adj_info=None; t0=time.time()
 while True:
  turn='r' if len(moves)%2==0 else 'b'; board=board_after(moves); legal=ev.legal_moves(board,turn)
  if not legal:
   result='black_win' if turn=='r' else 'red_win'; reason='绝杀' if ev.in_check(board,turn) else '困毙'; break
  v=adj.repetition_verdict(positions,moves) if moves else None
  if v:
   adj_info=v; result='draw' if v['verdict']=='draw' else 'black_win' if v['verdict']=='red_loss' else 'red_win'; reason=v['reason']; break
  if adj.insufficient_material(board): result,reason='draw','子力不足'; break
  if len(moves)>=240: break
  tele=None
  if len(moves)<len(opening['moves']): uci=opening['moves'][len(moves)]
  else:
   eng=engines[turn]
   move,score=eng.best_move(board,turn,seen=set(positions),history=(list(positions),list(moves)))
   st=eng.last_stats
   tele={'arm':'WIN' if (turn=='r')==(win_color=='red') else 'CTL',
    'completed_depth':st.get('completed_depth'),'seconds':st.get('seconds'),'nodes':st.get('nodes'),
    'book':bool(st.get('book')),'red_book':bool(st.get('red_book')),'black_book':bool(st.get('black_book')),
    'score':score,'bank_after':st.get('bank_after'),'bank_base_cap':st.get('bank_base_cap'),
    'bank_ext_cap':st.get('bank_ext_cap'),'bank_extended':st.get('bank_extended'),
    'bank_cum_ratio':st.get('bank_cum_ratio'),'strat_ctr':st.get('strat_ctr'),'banned':st.get('banned') or {}}
   uci=ev.move_to_uci(move)
  move=ev.uci_to_move(uci); assert move in legal,(game_id,uci)
  piece,cap=board[move[0]],board[move[1]]
  e={'ply':len(moves),'side':turn,'move':uci,'piece':piece,'capture':cap,
     'fen':positions[-1],'in_check_before':ev.in_check(board,turn)}
  if tele: e['telemetry']=tele
  log.append(e); moves.append(uci)
  nb=board_after(moves); positions.append(ev.to_fen(nb,'b' if turn=='r' else 'r'))
 g={'game_id':game_id,'pair_id':pair,'opening_id':opening['id'],'opening_first':opening['first'],
    'opening_moves':opening['moves'],'win_color':win_color,'result':result,'reason':reason,
    'adjudication':adj_info,'plies':len(moves),'moves':moves,'positions':positions,'log':log,
    'manifest_id':MAN['match_id'],'seconds':round(time.time()-t0,1)}
 fn=os.path.join(outdir,f"screen-game-{game_id}.json")
 json.dump(g,open(fn,'w'),ensure_ascii=False)
 print(f"game{game_id} pair{pair} WIN-{win_color} {result} {reason} {len(moves)}plies {g['seconds']}s",flush=True)
def main():
 shard=int(sys.argv[1]); outdir=os.environ.get('OUT_DIR',f'out-{shard}'); os.makedirs(outdir,exist_ok=True)
 fps=attest()
 plan=json.load(open(os.path.join(HERE,'plan.json')))
 with open(os.path.join(outdir,'attest.txt'),'w') as f: f.write(f"shard {shard}\nfingerprints {fps}\nmanifest {json.dumps(MAN,ensure_ascii=False)}\n")
 def hb():
  t0=time.time()
  while True: time.sleep(60); print(f"heartbeat shard{shard} {time.time()-t0:.0f}s",flush=True)
 threading.Thread(target=hb,daemon=True).start()
 ps=[Process(target=play,args=(g,outdir)) for g in plan['shards'][str(shard)]['games']]
 [p.start() for p in ps]; [p.join() for p in ps]
 bad=[p.exitcode for p in ps if p.exitcode]
 if bad: sys.exit(f"worker exit codes {bad}")
if __name__=='__main__': main()
