import sys,os,json,ctypes,time,multiprocessing as mp,pathlib
R=pathlib.Path(__file__).resolve().parent
WT=R/'wt' if (R/'wt').exists() else R/'engine'
SEEDS=[0,12345,987654321,555555555]
def work(items):
 sys.path.insert(0,str(WT)); os.chdir(WT)
 import cengine as ev
 cfg=json.load(open(R/'config-locked.json')) if (R/'config-locked.json').exists() else json.load(open(R.parent/'search-ablation/config-locked.json'))
 kw=dict(depth=9,node_budget=0,time_limit=None,use_book=False,red_book=False,black_book=False,mate_scan=False,**cfg)
 e=ev.Engine(**kw); ep=ev.Engine(placebo_tie=1,**kw)
 lib=ev._load()
 lib.cs_oc_set.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_uint]
 lib.cs_oc_stats.argtypes=[ctypes.POINTER(ctypes.c_longlong)]
 def stats():
  a=(ctypes.c_longlong*64)(); lib.cs_oc_stats(a); return list(a)
 def run(eng,r):
  b,t=ev.parse_fen(r['fen']); t0=time.perf_counter(); mv,sc=eng.best_move(list(b),t)
  return dict(nodes=eng.last_stats['nodes'],seconds=round(time.perf_counter()-t0,3),move=ev.move_to_uci(mv),score=sc)
 out=[]
 for r in items:
  rec=dict(r)
  lib.cs_oc_clear(); lib.cs_oc_set(1,0,0); rec['base']=run(e,r); rec['stats']=stats()
  lib.cs_oc_set(2,0,0); rec['oracle']=run(e,r); rec['oracle_hits']=stats()[61]; rec['oracle_entries']=rec['stats'][60]
  lib.cs_oc_set(3,0,0); rec['oracle_quiet']=run(e,r)
  lib.cs_oc_set(4,0,0); rec['oracle_cap']=run(e,r)
  if os.environ.get('QUICK'): out.append(rec); print(r['idx'],'quick',rec['base']['nodes'],rec['oracle_quiet']['nodes'],rec['oracle_cap']['nodes'],flush=True); continue
  lib.cs_oc_set(0,1,0); rec['nohist']=run(e,r)
  rec['placebo']=[]
  for sd in SEEDS:
   lib.cs_oc_set(0,0,sd); rec['placebo'].append(run(ep,r))
  lib.cs_oc_set(0,0,0)
  out.append(rec); print(r['idx'],r['group'],rec['base']['nodes'],rec['oracle']['nodes'],rec['nohist']['nodes'],flush=True)
 return out
if __name__=='__main__':
 lo,hi,out=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3]
 items=json.load(open(R/'exam.json'))[lo:hi]
 procs=int(os.environ.get('PROCS','4'))
 chunks=[items[i::procs] for i in range(procs) if items[i::procs]]
 with mp.Pool(len(chunks)) as p: res=p.map(work,chunks)
 flat=sorted([x for c in res for x in c],key=lambda x:x['idx'])
 pathlib.Path(out).parent.mkdir(parents=True,exist_ok=True)
 json.dump(flat,open(out,'w'))
 print('wrote',out,len(flat))
