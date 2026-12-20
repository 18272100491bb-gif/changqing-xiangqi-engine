#!/usr/bin/env python3
"""单片采样:roots[idx::total] 交错切(长尾摊匀),one() 逐字用一键包 sample_roots。
CI 上的 roots 只带采样必需字段(root_id/split/ply/fen/seen+占位元数据),
局级元数据留本机,回收后按 root_id 回填——采样种子/预算/探针与元数据无关。"""
import json,gzip,os,sys,time
from multiprocessing import Pool
BASE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,BASE)
import sample_roots as S
def main():
    idx,total,procs=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3])
    roots=json.load(gzip.open(os.path.join(BASE,'roots.json.gz'),'rt'))[idx::total]
    print('shard',idx,'/',total,'roots',len(roots),'procs',procs,'harv',S.HARV,'K',S.K,flush=True)
    t0=time.time()
    with Pool(procs) as p:
        res=p.map(S.one,roots,chunksize=2)
    od=os.environ.get('OUT_DIR',BASE); os.makedirs(od,exist_ok=True)
    with gzip.open(os.path.join(od,f'sample-shard{idx}.json.gz'),'wt') as fh:
        json.dump(res,fh,ensure_ascii=False)
    meta=dict(shard=idx,total=total,procs=procs,roots=len(res),leaves=sum(r['leaf_n'] for r in res),
        root_ids=[r['root_id'] for r in res],sum_root_secs=round(sum(r['secs'] for r in res),1),
        nodes=sum(r['nodes'] for r in res),wall_secs=round(time.time()-t0,1),
        leaf_n_min=min(r['leaf_n'] for r in res),leaf_n_max=max(r['leaf_n'] for r in res))
    json.dump(meta,open(os.path.join(od,f'sample-meta{idx}.json'),'w'))
    print('SAMPLE_SHARD_DONE',json.dumps({k:v for k,v in meta.items() if k!='root_ids'}),flush=True)
if __name__=='__main__': main()
