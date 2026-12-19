#!/usr/bin/env python3
"""r44 魔搭200局标注分片（抄 r43 netv3 ci_label，协议不变）:任务表 (fen,depth),协议逐字沿用 v1(单线程/Hash128/每局面清哈希),带 PV。"""
import json,os,subprocess,sys,time
from multiprocessing import Pool
PF=os.environ['PIKAFISH_BIN']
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
        _t0=time.time()
        send('ucinewgame'); send('setoption name Clear Hash'); send('isready'); wait('readyok')
        send(f"position fen {t['fen']}"); send(f"go depth {t['depth']}")
        cp=mate=None; ld=0; best=None; pv=[]
        while True:
            l=p.stdout.readline()
            if l.startswith('info') and ' score ' in l:
                a=l.split()
                try:
                    dd=int(a[a.index('depth')+1]); i=a.index('score'); k,v=a[i+1],int(a[i+2])
                except Exception: continue
                if dd>=ld:
                    ld=dd; cp,mate=(v,None) if k=='cp' else (None,v)
                    pv=a[a.index('pv')+1:] if 'pv' in a else pv
            if l.startswith('bestmove'):
                best=l.split()[1] if len(l.split())>1 else '(none)'; break
        out[f"{t['depth']}|{t['fen']}"]=dict(cp_stm=cp,mate_stm=mate,bestmove=best,depth=ld,pv=pv[:16])
        print(len(out),'/',len(tasks),f"{time.time()-_t0:.1f}s",t['fen'][:40],flush=True)  # shard35教训:逐局面打印,别被无输出超时误杀
    p.kill(); return out
def main():
    shard,total=int(sys.argv[1]),int(sys.argv[2])
    tasks=json.load(open(os.path.join(os.path.dirname(__file__),'label-tasks.json')))[shard::total]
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
