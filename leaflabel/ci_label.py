#!/usr/bin/env python3
"""net-cheaptest 标注分片:协议逐字沿用 v1(单线程/Hash128/每局面清哈希),
每局面宽松时间帽防怪胎拖死整片,逐局面记耗时和到达深度。"""
import json,os,subprocess,sys,time
from multiprocessing import Pool
PF=os.environ['PIKAFISH_BIN']
CAP={16:60000,24:1800000}
def batch(tasks):
    p=subprocess.Popen([PF],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1,cwd=os.path.dirname(PF))
    def send(s): p.stdin.write(s+'\n'); p.stdin.flush()
    def wait(t):
        while True:
            l=p.stdout.readline()
            if not l: raise RuntimeError('pikafish exited')
            if t in l: return
    send('uci'); wait('uciok'); send('setoption name Threads value 1'); send('setoption name Hash value 128')
    send('isready'); wait('readyok'); out={}
    for t in tasks:
        t0=time.time()
        send('ucinewgame'); send('setoption name Clear Hash'); send('isready'); wait('readyok')
        send(f"position fen {t['fen']}"); send(f"go depth {t['depth']} movetime {CAP[t['depth']]}")
        cp=mate=None; ld=0; best=None; nodes=None
        while True:
            l=p.stdout.readline()
            if not l: raise RuntimeError('pikafish exited mid-search')
            if l.startswith('info') and ' score ' in l:
                a=l.split()
                try:
                    dd=int(a[a.index('depth')+1]); i=a.index('score'); k,v=a[i+1],int(a[i+2])
                except Exception: continue
                if dd>=ld:
                    ld=dd; cp,mate=(v,None) if k=='cp' else (None,v)
                    nodes=int(a[a.index('nodes')+1]) if 'nodes' in a else nodes
            if l.startswith('bestmove'):
                best=l.split()[1] if len(l.split())>1 else '(none)'; break
        out[t['id']]=dict(cp_stm=cp,mate_stm=mate,bestmove=best,depth=ld,nodes=nodes,secs=round(time.time()-t0,3))
    p.kill(); return out
def main():
    shard,total=int(sys.argv[1]),int(sys.argv[2])
    tasks=json.load(open(os.path.join(os.path.dirname(__file__),'tasks.json')))[shard::total]
    print('shard',shard,'n',len(tasks),flush=True); t0=time.time()
    nproc=int(os.environ.get('LABEL_PROCS','2'))
    with Pool(nproc) as p:
        out={}
        for part in p.imap_unordered(batch,[tasks[i::nproc] for i in range(nproc)]):
            out.update(part); print(len(out),f"{time.time()-t0:.0f}s",flush=True)
    od=os.environ.get('OUT_DIR',os.path.dirname(__file__)); os.makedirs(od,exist_ok=True)
    json.dump(out,open(os.path.join(od,f'labels-shard{shard}.json'),'w'))
    print('done',shard,len(out),f"{time.time()-t0:.0f}s",flush=True)
if __name__=='__main__': main()
