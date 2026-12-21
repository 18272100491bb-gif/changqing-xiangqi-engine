# 叶面(qsearch)SEE天花板+试点,2026-12-21。判据跑前写死:
#  剪枝臂(naive/undef):中盘几何节点省>=3% 且同深着法一致率>=88.3%
#   (上轮中盘安慰剂参照) 且 |分数差| 九成位<=80咱分,才值得单独上线谈;
#  低风险臂(undef/order):省>=1% 且一致率/分数差同上,值得搭车进默认;
#  危险面:亏本非将军吃子抬alpha+截断率与它们占的节点比一起看,
#   有支援那堆若常抬alpha,二进制标记剪不动,差额=真交换推演的价值上限。
# 统计布局见 csearch.c qsearch 段;cat 0好非将1好将2亏非将无援3亏非将有援
#  4亏将无援5亏将有援;union kinds 80+{0亏非将1其失败2亏全3亏将4亏非将无援
#  5亏非将有援6全吃子7亏非将有援失败8安静将军9亏非将无援失败}
#  损失桶 100/140(无援/有援)+{0试10抬20截30节点}+桶{100,250,350,450,700,800}
import sys,os,json,ctypes,time,multiprocessing as mp,pathlib
R=pathlib.Path(__file__).resolve().parent
WT=R/'qwt' if (R/'qwt').exists() else R/'engine'
ARMS=[(x.split(':')[0],int(x.split(':')[1])) for x in os.environ.get('ARMS','diag:1,order:2,undef:3,naive:4').split(',')]
def work(items):
 sys.path.insert(0,str(WT)); os.chdir(WT)
 import cengine as ev
 cfg=json.load(open(R/'config-locked.json'))
 kw=dict(depth=9,node_budget=0,time_limit=None,use_book=False,red_book=False,black_book=False,mate_scan=False,**cfg)
 e=ev.Engine(**kw); lib=ev._load()
 lib.cs_q_stats.argtypes=[ctypes.POINTER(ctypes.c_longlong)]
 def run(r,mode):
  lib.cs_oc_set(0,0,0); lib.cs_see_set(0); lib.cs_q_clear(); lib.cs_q_set(mode)
  b,t=ev.parse_fen(r['fen']); t0=time.perf_counter(); mv,sc=e.best_move(list(b),t)
  a=(ctypes.c_longlong*256)(); lib.cs_q_stats(a)
  d=dict(nodes=e.last_stats['nodes'],seconds=round(time.perf_counter()-t0,3),move=ev.move_to_uci(mv),score=sc,q=list(a))
  lib.cs_q_set(0); return d
 out=[]
 for r in items:
  rec=dict(r)
  for k,m in ARMS: rec[k]=run(r,m)
  out.append(rec); print(r['idx'],r['group'],[rec[k]['nodes'] for k,_ in ARMS],
    flush=True)
 return out
if __name__=='__main__':
 lo,hi,out=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3]
 step=int(os.environ.get('STEP','1')); off=int(os.environ.get('OFF','0'))
 items=json.load(open(R/'exam.json'))[lo:hi]
 if step>1: items=[r for r in items if r['idx']%step==off]
 procs=int(os.environ.get('PROCS','3'))
 chunks=[items[i::procs] for i in range(procs) if items[i::procs]]
 with mp.Pool(len(chunks)) as p: res=p.map(work,chunks)
 flat=sorted([x for c in res for x in c],key=lambda x:x['idx'])
 pathlib.Path(out).parent.mkdir(parents=True,exist_ok=True)
 json.dump(flat,open(out,'w')); print('wrote',out,len(flat))
