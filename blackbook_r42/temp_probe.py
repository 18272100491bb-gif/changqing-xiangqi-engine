#!/usr/bin/env python3
"""确认赛对手（温度皮卡鱼 T=30/d12/MultiPV8）覆盖探针：带种子模拟红方，
黑只查书。量书命中手数、书外 ply、对手每手平均亏分（对 d12 候选账），
验 T=30 是不是 1800 量级、确认赛里库到底能接管多深。"""
import argparse, json, math, os, random, subprocess, sys
from multiprocessing import Pool
AP=argparse.ArgumentParser(); AP.add_argument('--book',required=True)
AP.add_argument('--repo',default='.'); AP.add_argument('--pika',default='Pikafish/src/pikafish')
AP.add_argument('--sims',type=int,default=300); AP.add_argument('--workers',type=int,default=4)
AP.add_argument('--temp',type=float,default=30.0); AP.add_argument('--out',required=True)
AP.add_argument('--openings',default='h2e2,b2e2,g3g4,c3c4'); A=AP.parse_args()
sys.path.insert(0,os.path.abspath(A.repo)); import engine_v516r as E
BOOK=json.load(open(A.book))['moves']
_p=None
class Pika:
    def __init__(s):
        s.p=subprocess.Popen([os.path.abspath(A.pika)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1,cwd=os.path.dirname(os.path.abspath(A.pika)))
        s.send('uci');s.wait('uciok')
        for o in ('Threads value 1','Hash value 128','MultiPV value 8'): s.send(f'setoption name {o}')
        s.send('isready');s.wait('readyok')
    def send(s,x): s.p.stdin.write(x+'\n');s.p.stdin.flush()
    def wait(s,t):
        L=[]
        while True:
            l=s.p.stdout.readline(); L.append(l.strip())
            if t in l: return L
    def cands(s,moves,depth=12):
        s.send('position startpos moves '+' '.join(moves)); s.send(f'go depth {depth}')
        out={}
        for l in s.wait('bestmove'):
            a=l.split()
            if len(a)>10 and a[0]=='info' and 'multipv' in a and 'pv' in a and 'score' in a:
                j=a.index('score')
                if a[j+1]!='cp': continue
                out[int(a[a.index('multipv')+1])]=(a[a.index('pv')+1],int(a[j+2]))
        return [out[k] for k in sorted(out)]
def init():
    global _p; _p=Pika()
def sim(task):
    op,idx=task; rng=random.Random(20261242+400000+16000+idx*7+['h2e2','b2e2','g3g4','c3c4'].index(op))
    _p.send('ucinewgame');_p.send('isready');_p.wait('readyok')
    b,_=E.parse_fen(E.START_FEN); moves=[]
    def ap(u):
        f,t=E.uci_to_move(u); b[t]=b[f]; b[f]=None; moves.append(u)
    ap(op); hits=0; losses=[]
    while True:
        u=BOOK.get(E.to_fen(b,'b'))
        if u is None or E.uci_to_move(u) not in E.legal_moves(b,'b'): break
        ap(u); hits+=1
        c=_p.cands(moves)
        if not c: break
        w=[math.exp(-max(0,c[0][1]-cp)/A.temp) for _,cp in c]
        red,cp=rng.choices(c,weights=w)[0]; losses.append(c[0][1]-cp); ap(red)
        if len(moves)>40: break
    return {'opening':op,'idx':idx,'book_moves':hits,'exit_ply':len(moves)+1,'moves':moves,'red_losses_cp':losses}
if __name__=='__main__':
    tasks=[(op,i) for op in A.openings.split(',') for i in range(A.sims)]
    with Pool(A.workers,initializer=init) as p: r=p.map(sim,tasks)
    json.dump({'sims':r,'temp':A.temp},open(A.out,'w'),ensure_ascii=False); print(len(r))
