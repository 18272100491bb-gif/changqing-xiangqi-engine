import sys,os,json,ctypes,time,multiprocessing as mp,pathlib
R=pathlib.Path(__file__).resolve().parent
WT=R/'wt' if (R/'wt').exists() else R/'engine'
SEEDS=[0,12345,987654321,555555555]
def work(items):
 sys.path.insert(0,str(WT)); os.chdir(WT)
 import cengine as ev
 cfg=json.load(open(R/'config-locked.json'))
 kw=dict(depth=9,node_budget=0,time_limit=None,use_book=False,red_book=False,black_book=False,mate_scan=False,**cfg)
 e=ev.Engine(**kw); ep=ev.Engine(placebo_tie=1,**kw)
 lib=ev._load()
 lib.cs_oc_set.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_uint]
 lib.cs_see_stats.argtypes=[ctypes.POINTER(ctypes.c_longlong)]
 def stats():
  a=(ctypes.c_longlong*32)(); lib.cs_see_stats(a); return list(a)
 def run(eng,r,mode,seed=None):
  lib.cs_oc_set(0,0,seed or 0); lib.cs_see_clear(); lib.cs_see_set(mode)
  b,t=ev.parse_fen(r['fen']); t0=time.perf_counter(); mv,sc=eng.best_move(list(b),t)
  d=dict(nodes=eng.last_stats['nodes'],seconds=round(time.perf_counter()-t0,3),move=ev.move_to_uci(mv),score=sc,see=stats())
  lib.cs_see_set(0); return d
 out=[]
 for r in items:
  rec=dict(r)
  rec['diag']=run(e,r,1)                 # base + ceiling/qshare
  rec['std0']=run(e,r,2); rec['inter0']=run(e,r,3)
  rec['std']=[run(ep,r,2,sd) for sd in SEEDS]
  rec['inter']=[run(ep,r,3,sd) for sd in SEEDS]
  out.append(rec); print(r['idx'],r['group'],rec['diag']['nodes'],rec['std0']['nodes'],rec['inter0']['nodes'],flush=True)
 return out
if __name__=='__main__':
 lo,hi,out=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3]
 items=json.load(open(R/'exam.json'))[lo:hi]
 procs=int(os.environ.get('PROCS','4'))
 chunks=[items[i::procs] for i in range(procs) if items[i::procs]]
 with mp.Pool(len(chunks)) as p: res=p.map(work,chunks)
 flat=sorted([x for c in res for x in c],key=lambda x:x['idx'])
 pathlib.Path(out).parent.mkdir(parents=True,exist_ok=True)
 json.dump(flat,open(out,'w')); print('wrote',out,len(flat))
