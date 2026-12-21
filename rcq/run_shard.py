import sys,os,json,time,multiprocessing as mp,pathlib
R=pathlib.Path(__file__).resolve().parent
def work(items):
    wt=R/'wt'; sys.path.insert(0,str(wt)); os.chdir(wt)
    import cengine as ev
    cfg=json.load(open(R/'config-locked.json'))
    base=dict(node_budget=0,time_limit=None,use_book=False,red_book=False,black_book=False,mate_scan=False,node_bank=False,**cfg)
    engs={}
    for a in (0,1,2):
        engs[f'd8_{a}']=ev.Engine(depth=8,rc_quiet=a,**base)
        engs[f'n_{a}']=ev.Engine(depth=99,rc_quiet=a,**base)
    out=[]
    for r in items:
        rec=dict(r)
        for k,e in engs.items():
            b,t=ev.parse_fen(r['fen']); t0=time.perf_counter()
            mv,sc=e.best_move(list(b),t,max_nodes=300000 if k.startswith('n_') else 0)
            rec[k]=dict(move=ev.move_to_uci(mv),score=sc,nodes=e.last_stats['nodes'],
                depth=e.last_stats.get('completed_depth'),sec=round(time.perf_counter()-t0,2),
                rcq=e.last_stats.get('rc_quiet_counters'),pc=e.last_stats.get('prune_counters'))
        out.append(rec); print(r['idx'],[rec[k]['nodes'] for k in ('d8_0','d8_1','d8_2')],[rec[k]['depth'] for k in ('n_0','n_1','n_2')],flush=True)
    return out
if __name__=='__main__':
    shard=int(sys.argv[1]); nsh=int(sys.argv[2])
    items=json.load(open(R/'items.json'))[shard::nsh]
    procs=4
    with mp.Pool(procs) as p: res=p.map(work,[items[i::procs] for i in range(procs)])
    flat=sorted([x for c in res for x in c],key=lambda x:x['idx'])
    (R/'out').mkdir(exist_ok=True); json.dump(flat,open(R/f'out/shard-{shard}.json','w'))
    print('wrote',len(flat))
