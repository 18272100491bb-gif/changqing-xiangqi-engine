#!/usr/bin/env python3
"""同输入探针:强迫回放基线棋谱,只在皮卡鱼的手上问它,三臂各一个新进程/局。
随机数只进挑着公式、不进搜索,所以钉节点臂的 info(着法/分数/节点)两池应逐字一致;
movetime 臂的尾巴深度看机器,置换表喂给下一手后第5层就会分叉。"""
import json,os,re,subprocess,sys
BASE=os.path.dirname(os.path.abspath(__file__))
BIN=os.path.join(BASE,'pika-elo/pikafish')
SHARD=int(sys.argv[1]); POOL=sys.argv[2]
games=json.load(open(os.path.join(BASE,'fixed_nodes_probe_games.json')))[SHARD*4:SHARD*4+4]
ARMS={'movetime1000':'go movetime 1000','nodes120000':'go nodes 120000','depth5':'go depth 5'}
class E:
 def __init__(s):
  s.p=subprocess.Popen([BIN],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1,cwd=os.path.dirname(BIN))
  s.send('uci');s.wait('uciok')
  for k,v in [('Threads',1),('Hash',128),('UCI_LimitStrength','true'),('UCI_Elo',1800),('MultiPV',4)]:
   s.send(f'setoption name {k} value {v}')
  s.send('isready');s.wait('readyok')
 def send(s,x): s.p.stdin.write(x+'\n');s.p.stdin.flush()
 def wait(s,t):
  while True:
   l=s.p.stdout.readline()
   if t in l: return l
 def go(s,moves,cmd):
  s.send('position startpos'+(' moves '+' '.join(moves) if moves else '')); s.send(cmd)
  info={}
  while True:
   l=s.p.stdout.readline()
   if not l: raise RuntimeError('pikafish exited')
   if l.startswith('info depth'):
    d=dict(re.findall(r'\b(depth|multipv|nodes|time|hashfull) (\d+)',l))
    m=re.search(r'score (cp|mate) (-?\d+)',l); pv=re.search(r' pv (\S+)',l)
    if m and pv: info[f"{d['depth']}.{d.get('multipv','1')}"]={'nodes':int(d['nodes']),'time':int(d.get('time',0)),'hashfull':int(d.get('hashfull',0)),'score':m.group(1)+m.group(2),'move':pv.group(1)}
   if l.startswith('bestmove'): return info,l.split()[1]
 def close(s): s.send('quit');s.p.wait(timeout=5)
out={'pool':POOL,'shard':SHARD,'games':[]}
for g in games:
 rec={'color':g['color'],'idx':g['idx'],'arms':{}}
 pika_plies=[i for i in range(len(g['moves'])) if i>0 and (i%2==1 if g['color']=='red' else i%2==0)]
 for arm,cmd in ARMS.items():
  e=E(); e.send('ucinewgame'); e.send('isready'); e.wait('readyok'); rows=[]
  for i in pika_plies:
   info,bm=e.go(g['moves'][:i],cmd)
   depths=[int(k.split('.')[0]) for k in info]
   rows.append({'ply':i,'played':g['moves'][i],'bestmove':bm,'max_depth':max(depths) if depths else 0,
     'final_nodes':max((v['nodes'] for v in info.values()),default=0),
     'final_time':max((v['time'] for v in info.values()),default=0),
     'hashfull':max((v['hashfull'] for v in info.values()),default=0),
     'd5':{k:{x:v[x] for x in ('nodes','score','move')} for k,v in sorted(info.items()) if k.startswith('5.')}})
  e.close(); rec['arms'][arm]=rows
  print(POOL,SHARD,g['color'],g['idx'],arm,len(rows),'plies',flush=True)
 out['games'].append(rec)
os.makedirs(os.path.join(BASE,f'out-{16+SHARD}'),exist_ok=True)
json.dump(out,open(os.path.join(BASE,f'out-{16+SHARD}/probe-{POOL}-{SHARD}.json'),'w'))
print('PROBE DONE',POOL,SHARD)
