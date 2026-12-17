#!/usr/bin/env python3
import json,os,subprocess,sys,time
from multiprocessing import Pool
START="rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w"
PF=os.path.join(os.getcwd(),'Pikafish','src','pikafish')
def parse_fen(fen):
 p=fen.split(); b=[None]*90
 for y,row in enumerate(p[0].split('/')):
  x=0
  for ch in row:
   if ch.isdigit(): x+=int(ch)
   else: b[y*9+x]=ch; x+=1
 return b,('r' if len(p)<2 or p[1]=='w' else 'b')
def to_fen(b,t):
 rows=[]
 for y in range(10):
  row=''; e=0
  for x in range(9):
   p=b[y*9+x]
   if p is None: e+=1
   else:
    if e: row+=str(e); e=0
    row+=p
  if e: row+=str(e)
  rows.append(row)
 return '/'.join(rows)+(' w' if t=='r' else ' b')
def sq(s): return (9-int(s[1]))*9+(ord(s[0])-97)
class PFish:
 def __init__(self):
  self.p=subprocess.Popen([PF],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1,cwd=os.path.dirname(PF))
  self.send('uci'); self.wait('uciok'); self.send('setoption name Threads value 1'); self.send('setoption name Hash value 128'); self.send('isready'); self.wait('readyok')
 def send(self,s): self.p.stdin.write(s+'\n'); self.p.stdin.flush()
 def wait(self,t):
  while True:
   l=self.p.stdout.readline()
   if not l: raise RuntimeError('pf exited')
   if t in l: return l
 def eval(self,fen):
  self.send('ucinewgame'); self.send('setoption name Clear Hash'); self.send('isready'); self.wait('readyok')
  self.send(f'position fen {fen}'); self.send('go depth 16')
  cp=mate=None; best=None; pv=[]; ld=0
  while True:
   l=self.p.stdout.readline()
   if not l: raise RuntimeError('pf mid')
   if l.startswith('info') and ' score ' in l:
    a=l.split()
    try:
     d=int(a[a.index('depth')+1]); i=a.index('score'); k=a[i+1]; v=int(a[i+2])
    except Exception: continue
    if d>=ld:
     ld=d; cp,mate=(v,None) if k=='cp' else (None,v)
     pv=a[a.index('pv')+1:][:8] if 'pv' in a else []
   if l.startswith('bestmove'):
    best=l.split()[1] if len(l.split())>1 else '(none)'; break
  side=fen.split()[1]
  if mate is not None: v=(100000-abs(mate)*100)*(1 if mate>0 else -1) if mate else -100000
  else: v=cp or 0
  return {'fen':fen,'red_cp':v if side=='w' else -v,'mate_stm':mate,'bestmove':best,'pv':pv}
def work(g):
 pf=PFish(); b,_=parse_fen(START); turn='r'; traj=[]
 moves=g['moves']
 for i in range(len(moves)+1):
  r=pf.eval(to_fen(b,turn)); r['ply']=i+1; traj.append(r)
  if i<len(moves):
   m=moves[i]; fr,to=sq(m[:2]),sq(m[2:4]); b[to]=b[fr]; b[fr]=None; turn='b' if turn=='r' else 'r'
 pf.send('quit'); g=dict(g); g['traj']=traj; return g
if __name__=='__main__':
 shard=int(os.environ['SHARD']); total=int(os.environ.get('SHARDS','20'))
 games=json.load(open('stage5-games.json'))
 mine=[g for i,g in enumerate(games) if i%total==shard]
 t0=time.time(); out=[]
 with Pool(4) as p:
  for n,g in enumerate(p.imap_unordered(work,mine),1):
   out.append(g); print(n,'/',len(mine),round(time.time()-t0),'s',flush=True)
 json.dump(out,open(f'scan-shard{shard}.json','w'),separators=(',',':'))
